"""Download worker thread for GUI."""

import os
import re
import shutil
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Iterable, Optional

from PySide6.QtCore import QThread, Signal

from downloader.ytdlp_command import BAD_ARGS_PREFIX, run_download
from gui.workers.download_queue import DownloadQueue, DownloadStatus, QueueItem
from utils import log_error, log_info, log_warning
from utils.memory import MemoryGuard
from utils.track_checker import find_existing_track, track_key

DEFAULT_PARALLEL_DOWNLOADS = 4
DEFAULT_MEMORY_LIMIT_GB = 2
STARTING_SECONDS = 4
_PERCENT = re.compile(r"\[download\]\s+(\d+)(?:\.\d+)?%")
# The rest of the bar is left for converting and tagging
DOWNLOAD_SHARE = 0.9
MAX_PARALLEL_DOWNLOADS = 100
UNLIMITED_DOWNLOADS = 1000  # what no limit means in practice, since memory runs out long before

_UNSAFE_FOLDER_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_source_folder(name: Optional[str]) -> Optional[str]:
    """Return a filesystem-safe folder name for a download source, or None if none.

    @param name: Playlist or other source label from the queue.
    """
    cleaned = _UNSAFE_FOLDER_CHARS.sub("-", (name or "").strip()).strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        return None
    stem = cleaned.split(".")[0].upper()
    if stem in _WINDOWS_RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned[:120].rstrip(" .")


def item_output_dir(base_dir: str, item: QueueItem, save_by_source: bool) -> str:
    """Return the folder a queue item should download into.

    When save_by_source is on and the item has a source (playlist) name, files
    go in a subfolder of that name under base_dir. Otherwise they go in base_dir.

    @param base_dir: Configured music output directory.
    @param item: Queue item being downloaded.
    @param save_by_source: Whether to split files by source folder.
    """
    if not save_by_source:
        return base_dir
    folder = sanitize_source_folder(item.playlist)
    if not folder:
        return base_dir
    return os.path.join(base_dir, folder)


def parallel_downloads(config: dict) -> int:
    """Return how many songs to download at once. 0 in the config means no limit.

    @param config: App config, read for parallel_downloads.
    """
    try:
        count = int(config.get("parallel_downloads", DEFAULT_PARALLEL_DOWNLOADS))
    except (TypeError, ValueError):
        count = DEFAULT_PARALLEL_DOWNLOADS
    return max(1, min(count, MAX_PARALLEL_DOWNLOADS)) if count else UNLIMITED_DOWNLOADS


def has_title_tag(path: str) -> bool:
    """Return whether an audio file has a title tag. A file that can't be read counts as tagged, so it is left alone.

    @param path: Audio file to check.
    """
    from mutagen import File, MutagenError

    try:
        audio = File(path, easy=True)
        return audio is None or bool((audio.tags or {}).get("title"))
    except (MutagenError, OSError, KeyError, ValueError):
        return True


def is_cut_off(path: str) -> bool:
    """Return whether a file was left behind by a conversion that never finished.

    yt-dlp deletes the video's own audio file once the conversion is done, so finding one means it was not.

    @param path: Audio file found for a song.
    """
    stem, ext = os.path.splitext(path)
    if ext.lower() == ".webm":
        return True
    sources = (s for s in (".webm", ".m4a", ".opus") if s != ext.lower())
    return any(os.path.exists(stem + s) for s in sources) and not has_title_tag(path)


class DownloadWorker(QThread):
    """
    Worker thread that processes downloads from the queue, several at a time.

    Signals:
        track_started: Emitted when a track download begins (artist, track)
        track_progress: Emitted during download (item_id, progress 0-100)
        track_completed: Emitted when a track finishes (item_id, success, file_path)
        track_failed: Emitted when a track fails (item_id, error_message)
        all_completed: Emitted when all downloads finish (success_count, fail_count)
    """

    track_started = Signal(str, str)  # artist, track
    track_progress = Signal(str, int)  # item_id, progress
    track_completed = Signal(str, bool, str)  # item_id, success, file_path
    track_failed = Signal(str, str)  # item_id, error_message
    all_completed = Signal(int, int)  # success_count, fail_count
    held_changed = Signal(str)  # why new downloads wait for memory, or empty when they don't

    def __init__(self, queue: DownloadQueue, config: dict, parent=None):
        super().__init__(parent)
        self.queue = queue
        self.config = config
        self._cancelled = False
        self._paused = False
        self.stop_reason: Optional[str] = None  # why the queue stopped early, set when a setting breaks every song
        self._processes = {}  # item_id -> running yt-dlp Popen
        self._memory = MemoryGuard()
        self._held = ""

    def run(self):
        """Process all pending downloads in the queue."""
        from utils.ffmpeg import configure_ffmpeg_path

        # Configure FFmpeg path
        try:
            configure_ffmpeg_path()
        except FileNotFoundError as e:
            # FFmpeg not found - fail all downloads
            pending = self.queue.get_pending_items()
            for item in pending:
                self.queue.update_item_status(
                    item.id,
                    DownloadStatus.FAILED,
                    error_message=str(e)
                )
                self.track_failed.emit(item.id, str(e))
            self.all_completed.emit(0, len(pending))
            return

        success_count = 0
        fail_count = 0

        self.queue.set_running(True)

        # Pool threads only download. Queue changes and signals all stay on this thread.
        active: dict[Future, QueueItem] = {}
        started: dict[Future, float] = {}
        with ThreadPoolExecutor(max_workers=UNLIMITED_DOWNLOADS) as pool:
            while True:
                if not self._cancelled and not self._paused and not self.stop_reason:
                    while len(active) < parallel_downloads(self.config) and self._has_memory(started.values()):
                        item = self._next_item(active.values())
                        if not item:
                            break
                        self.queue.update_item_status(item.id, DownloadStatus.DOWNLOADING, progress=0)
                        self.track_started.emit(item.artist, item.track)
                        future = pool.submit(self._download_single, item)
                        active[future] = item
                        started[future] = time.monotonic()

                if not active:
                    if self._cancelled or self.stop_reason or not self._paused:
                        break
                    self.msleep(100)
                    continue

                done, _ = wait(active, timeout=0.1, return_when=FIRST_COMPLETED)
                for future in done:
                    del started[future]
                    outcome = self._finish_item(active.pop(future), future)
                    success_count += outcome == DownloadStatus.COMPLETED
                    fail_count += outcome == DownloadStatus.FAILED

        self.queue.set_running(False)
        self.queue.mark_queue_completed()
        self.all_completed.emit(success_count, fail_count)

    def _has_memory(self, started: Iterable[float]) -> bool:
        """Return whether there is memory for one more download, and report when that changes.

        One download is always allowed, since otherwise the queue could wait forever.

        @param started: Start times of the running downloads.
        """
        reason = ""
        started = list(started)
        if started:
            starting = sum(time.monotonic() - t < STARTING_SECONDS for t in started)
            reason = self._memory.hold_reason(self.config.get("memory_limit_gb", DEFAULT_MEMORY_LIMIT_GB), starting) or ""
        if reason != self._held:
            self._held = reason
            self.held_changed.emit(reason)
        return not reason

    def _next_item(self, active: Iterable[QueueItem]) -> Optional[QueueItem]:
        """Return the next pending item, passing over songs that are already downloading from another source.

        Two downloads of one song could write the same file at once.

        @param active: Items downloading now.
        """
        busy = {track_key(self._track_data(item)) for item in active}
        for item in self.queue.get_pending_items():
            if track_key(self._track_data(item)) not in busy:
                return item
        return None

    def _finish_item(self, item: QueueItem, future: Future) -> DownloadStatus:
        """Record a finished download on the queue and return its final status.

        @param item: Queue item that was downloading.
        @param future: Finished future of _download_single.
        """
        try:
            success, file_path, error = future.result()
        except Exception as e:
            success, file_path, error = False, None, str(e)

        if success:
            self.queue.update_item_status(item.id, DownloadStatus.COMPLETED, progress=100, file_path=file_path)
            self.track_completed.emit(item.id, True, file_path or "")
            return DownloadStatus.COMPLETED
        if self._cancelled:
            self.queue.update_item_status(item.id, DownloadStatus.CANCELLED, error_message="Cancelled by user")
            return DownloadStatus.CANCELLED
        if error and error.startswith(BAD_ARGS_PREFIX):
            # The song is fine, so it waits for the setting to be corrected
            self.stop_reason = error
            self.queue.update_item_status(item.id, DownloadStatus.PENDING, progress=0)
            return DownloadStatus.PENDING
        self.queue.update_item_status(item.id, DownloadStatus.FAILED, error_message=error)
        self.track_failed.emit(item.id, error or "Unknown error")
        return DownloadStatus.FAILED

    def _download_single(self, item: QueueItem) -> tuple[bool, Optional[str], Optional[str]]:
        """
        Download a single track.

        Returns:
            Tuple of (success, file_path, error_message)
        """
        output_dir = self.config.get("output_dir", "music")
        audio_format = self.config.get("audio_format", "mp3")

        # Handle relative paths - make absolute from project root
        if not os.path.isabs(output_dir):
            # Get the project root (where gui_main.py is)
            import sys
            if getattr(sys, 'frozen', False):
                # Running as compiled executable
                base_dir = os.path.dirname(sys.executable)
            else:
                # Running as script
                base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            output_dir = os.path.join(base_dir, output_dir)

        output_dir = item_output_dir(
            output_dir,
            item,
            bool(self.config.get("save_by_source_folder", False)),
        )
        os.makedirs(output_dir, exist_ok=True)

        track_data = self._track_data(item)

        # Skip tracks that are already on disk
        existing = find_existing_track(output_dir, track_data)
        if existing and is_cut_off(existing):
            log_info(f"Finishing a song that was cut off: {item.artist} - {item.track}")
            if not existing.lower().endswith(".webm"):
                os.remove(existing)
            existing = None
        if existing:
            log_info(f"Already downloaded, skipping: {item.artist} - {item.track}")
            # Closing the app between the download and the tagging leaves a file with no details.
            if not has_title_tag(existing):
                self._embed_metadata(existing, item)
            return True, existing, None

        if self._copy_from_other_playlist(item, output_dir, audio_format):
            return True, find_existing_track(output_dir, track_data), None

        try:
            result = run_download(
                track_data,
                output_dir,
                audio_format,
                self.config,
                popen_hook=lambda process: self._processes.__setitem__(item.id, process),
                cancel_check=lambda: self._cancelled,
                output_hook=self._progress_hook(item),
            )
        except Exception as e:
            return False, None, str(e)
        finally:
            self._processes.pop(item.id, None)

        if result.success and result.path:
            self._embed_metadata(result.path, item)
        return result.success, result.path, result.error

    def _copy_from_other_playlist(self, item: QueueItem, output_dir: str, audio_format: str) -> bool:
        """Copy a song another playlist already downloaded, and return whether that worked.

        @param item: Queue item to fill.
        @param output_dir: Folder the song belongs in.
        @param audio_format: Wanted audio format. A copy in another format is not used.
        """
        source = self.queue.finished_copy(item)
        if not source or os.path.splitext(source)[1].lower() != f".{audio_format}" or not os.path.isfile(source):
            return False
        target = os.path.join(output_dir, os.path.basename(source))
        partial = target + ".tmp"
        try:
            shutil.copyfile(source, partial)
            os.replace(partial, target)
        except OSError as e:
            log_warning(f"Couldn't copy {source}, downloading instead: {e}")
            if os.path.exists(partial):
                os.remove(partial)
            return False
        log_info(f"Copied from another playlist: {item.artist} - {item.track}")
        return True

    def _progress_hook(self, item: QueueItem):
        """Return a yt-dlp output hook that reports a song's progress in steps of 5%.

        @param item: Queue item being downloaded.
        """
        last = 0

        def hook(line: str):
            nonlocal last
            match = _PERCENT.match(line)
            if match:
                progress = int(int(match.group(1)) * DOWNLOAD_SHARE)
                if progress >= last + 5:
                    last = progress
                    self.track_progress.emit(item.id, progress)

        return hook

    @staticmethod
    def _track_data(item: QueueItem) -> dict:
        """Return the item's source track dict with its artist and track names applied.

        @param item: Queue item being downloaded.
        """
        track_data = dict(item.track_data or {})
        track_data["artist"] = item.artist
        track_data["track"] = item.track
        return track_data

    def _embed_metadata(self, file_path: str, item: QueueItem):
        """Embed metadata from the item's full track dict into the downloaded file.

        @param file_path: Path of the downloaded audio file.
        @param item: Queue item whose track_data supplies the tags.
        """
        if not self.config.get("enable_metadata_embedding", True):
            return

        try:
            from downloader.metadata import embed_track_metadata

            template = self.config.get("metadata_template", "basic")
            enable_musicbrainz = self.config.get("enable_musicbrainz_lookup", True)

            embed_track_metadata(
                file_path,
                self._track_data(item),
                template=template,
                allow_musicbrainz=enable_musicbrainz,
                config=self.config,
            )
        except ImportError:
            log_warning("Metadata embedding module not available, skipping metadata embedding")
        except Exception as e:
            log_error(f"Metadata embedding failed for {file_path}: {e}")

    def cancel(self):
        """Cancel the download process and terminate every running yt-dlp."""
        self._cancelled = True
        for process in list(self._processes.values()):
            if process.poll() is None:
                try:
                    process.terminate()
                except OSError:
                    pass

    def pause(self):
        """Stop starting new songs. Songs already downloading finish."""
        self._paused = True
        self.queue.set_paused(True)

    def resume(self):
        """Resume the download process."""
        self._paused = False
        self.queue.set_paused(False)

    @property
    def is_paused(self) -> bool:
        """Check if downloads are paused."""
        return self._paused
