"""Tests for the GUI download queue, worker and downloads view.

run_download, ffmpeg discovery and message boxes are mocked, so no yt-dlp process,
network access or modal dialog is involved.
"""
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)
    sys.path.insert(0, os.path.dirname(THIS_DIR))

from PySide6.QtWidgets import QApplication, QMessageBox

from downloader.ytdlp_command import BAD_ARGS_PREFIX, DownloadResult
from gui.views.downloads_view import DownloadsView
from gui.workers.download_queue import DownloadQueue, DownloadStatus, QueueItem
from gui.workers.download_worker import DownloadWorker, item_output_dir, sanitize_source_folder

APP = QApplication.instance() or QApplication([])

RUN_DOWNLOAD = "gui.workers.download_worker.run_download"
CONFIGURE_FFMPEG = "utils.ffmpeg.configure_ffmpeg_path"
VIEW_MESSAGEBOX = "gui.views.downloads_view.QMessageBox"

SOURCE_TRACK = {
    "artist": "Artist A",
    "track": "Song One",
    "album": "Album X",
    "duration_ms": 201000,
    "album_art_url": "https://example.com/art.jpg",
    "uri": "spotify:track:abc",
}


def _wait_until(condition, timeout=5.0):
    """Process Qt events until condition() is true or the timeout passes.

    @param condition: Callable returning True when the wait is over.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        APP.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    APP.processEvents()
    return condition()


SUCCESS = DownloadResult(True, "C:/music/song.mp3", None)


def _blocking_run(proc, release):
    """Return a run_download fake that hands proc to popen_hook and runs until cancelled and released.

    @param proc: Fake process passed to popen_hook.
    @param release: Event that lets the fake return once cancellation was seen.
    """
    def fake(track, output_dir, audio_format, config, *, popen_hook=None, cancel_check=None, output_hook=None):
        if popen_hook:
            popen_hook(proc)
        deadline = time.monotonic() + 5
        while not cancel_check() and time.monotonic() < deadline:
            time.sleep(0.01)
        release.wait(5)
        return DownloadResult(False, None, "Cancelled")
    return fake


def _fake_process():
    """Return a mock Popen that looks like it is still running."""
    proc = mock.MagicMock()
    proc.poll.return_value = None
    return proc


class TestDownloadQueue(unittest.TestCase):
    def test_add_tracks_keeps_full_track_dict(self):
        [item] = DownloadQueue().add_tracks([SOURCE_TRACK], playlist="Mix")
        self.assertEqual(item.track_data, SOURCE_TRACK)

    def test_add_item_keeps_album(self):
        queue = DownloadQueue()
        item = queue.add_item("Artist A", "Song One", album="Album X")
        self.assertEqual(item.track_data.get("album"), "Album X")

    def test_add_tracks_emits_queue_updated_once_per_batch(self):
        queue = DownloadQueue()
        updates = []
        queue.queue_updated.connect(updates.append)
        tracks = [{"artist": f"Artist {i}", "track": f"Song {i}"} for i in range(2000)]
        items = queue.add_tracks(tracks)
        self.assertEqual(len(items), 2000)
        self.assertLessEqual(len(updates), 2)
        self.assertEqual(updates[-1], 2000)

    def test_cancelled_items_are_retryable(self):
        queue = DownloadQueue()
        cancelled = queue.add_track("Artist A", "Song One")
        failed = queue.add_track("Artist B", "Song Two")
        queue.update_item_status(cancelled.id, DownloadStatus.CANCELLED, error_message="Cancelled by user")
        queue.update_item_status(failed.id, DownloadStatus.FAILED, error_message="boom")
        self.assertFalse(queue.has_pending())

        queue.retry_failed()

        self.assertEqual(cancelled.status, DownloadStatus.PENDING)
        self.assertIsNone(cancelled.error_message)
        self.assertEqual(failed.status, DownloadStatus.PENDING)
        self.assertTrue(queue.has_pending())
        self.assertEqual(queue.pending_count, 2)


class TestSourceFolders(unittest.TestCase):
    def test_sanitize_replaces_reserved_characters(self):
        self.assertEqual(sanitize_source_folder("Rap / Hip-Hop"), "Rap - Hip-Hop")
        self.assertEqual(sanitize_source_folder("Pop:Hits"), "Pop-Hits")
        self.assertIsNone(sanitize_source_folder("   "))
        self.assertIsNone(sanitize_source_folder("..."))
        self.assertEqual(sanitize_source_folder("CON"), "_CON")
        self.assertEqual(sanitize_source_folder("a" * 119 + " bcd"), "a" * 119)

    def test_item_output_dir_splits_by_playlist_when_enabled(self):
        rap = QueueItem(id="1", artist="A", track="T", playlist="Rap")
        pop = QueueItem(id="2", artist="B", track="U", playlist="Pop")
        none = QueueItem(id="3", artist="C", track="V", playlist=None)
        base = os.path.join("music")
        self.assertEqual(item_output_dir(base, rap, True), os.path.join("music", "Rap"))
        self.assertEqual(item_output_dir(base, pop, True), os.path.join("music", "Pop"))
        self.assertEqual(item_output_dir(base, none, True), "music")
        self.assertEqual(item_output_dir(base, rap, False), "music")


class TestDownloadWorker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = {"output_dir": self.tmp.name, "audio_format": "mp3", "enable_metadata_embedding": False}
        patcher = mock.patch(CONFIGURE_FFMPEG, return_value="ffmpeg")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cancel_during_download_terminates_yt_dlp_and_marks_cancelled(self):
        queue = DownloadQueue()
        item = queue.add_track("Artist A", "Song One")
        worker = DownloadWorker(queue, self.config)
        proc = _fake_process()
        release = threading.Event()
        release.set()
        with mock.patch(RUN_DOWNLOAD, side_effect=_blocking_run(proc, release)):
            worker.start()
            self.assertTrue(_wait_until(lambda: worker._processes))
            worker.cancel()
            self.assertTrue(worker.wait(5000))
        proc.terminate.assert_called()
        self.assertEqual(item.status, DownloadStatus.CANCELLED)

    def test_track_finished_before_cancel_stays_completed(self):
        queue = DownloadQueue()
        item = queue.add_track("Artist A", "Song One")
        worker = DownloadWorker(queue, self.config)

        def finish_then_cancel(*args, **kwargs):
            worker._cancelled = True
            return SUCCESS

        with mock.patch(RUN_DOWNLOAD, side_effect=finish_then_cancel):
            worker.run()
        self.assertEqual(item.status, DownloadStatus.COMPLETED)
        self.assertEqual(item.file_path, SUCCESS.path)

    def test_full_track_data_reaches_run_download_and_metadata(self):
        queue = DownloadQueue()
        queue.add_tracks([SOURCE_TRACK])
        config = dict(self.config, enable_metadata_embedding=True)
        worker = DownloadWorker(queue, config)
        audio_path = os.path.join(self.tmp.name, "Artist A - Song One.mp3")

        with mock.patch(RUN_DOWNLOAD, return_value=DownloadResult(True, audio_path, None)) as run, \
             mock.patch("downloader.metadata.embed_track_metadata", return_value=True) as embed:
            worker.run()

        self.assertEqual(run.call_args[0][0], SOURCE_TRACK)
        self.assertEqual(run.call_args[0][3], config)
        embed.assert_called_once()
        self.assertEqual(embed.call_args[0][0], audio_path)
        self.assertEqual(embed.call_args[0][1], SOURCE_TRACK)
        self.assertIs(embed.call_args.kwargs["config"], config)

    def test_real_embed_track_metadata_accepts_the_worker_call(self):
        import inspect
        from downloader.metadata import embed_track_metadata

        inspect.signature(embed_track_metadata).bind(
            "x.mp3", {}, template="basic", allow_musicbrainz=True, config=self.config,
        )

    def test_metadata_failure_is_logged(self):
        queue = DownloadQueue()
        queue.add_track("Artist A", "Song One")
        worker = DownloadWorker(queue, dict(self.config, enable_metadata_embedding=True))

        with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS), \
             mock.patch("downloader.metadata.embed_track_metadata", side_effect=RuntimeError("tag write failed")), \
             mock.patch("gui.workers.download_worker.log_error") as log_error:
            worker.run()

        log_error.assert_called_once()
        self.assertIn("tag write failed", log_error.call_args[0][0])

    def test_ffmpeg_missing_emits_all_completed(self):
        queue = DownloadQueue()
        item = queue.add_track("Artist A", "Song One")
        worker = DownloadWorker(queue, self.config)
        received = []
        worker.all_completed.connect(lambda s, f: received.append((s, f)))

        with mock.patch(CONFIGURE_FFMPEG, side_effect=FileNotFoundError("FFmpeg not found")):
            worker.run()

        self.assertEqual(received, [(0, 1)])
        self.assertEqual(item.status, DownloadStatus.FAILED)

    def test_save_by_source_folder_passes_playlist_subdir_to_yt_dlp(self):
        self.config["save_by_source_folder"] = True
        queue = DownloadQueue()
        rap = queue.add_track("Artist A", "Song One", playlist="Rap")
        pop = queue.add_track("Artist B", "Song Two", playlist="Pop")
        worker = DownloadWorker(queue, self.config)
        dirs = []

        def fake_run(track, output_dir, audio_format, config, **kwargs):
            dirs.append((track["track"], output_dir))
            return SUCCESS

        with mock.patch(RUN_DOWNLOAD, side_effect=fake_run):
            worker.run()

        self.assertEqual(rap.status, DownloadStatus.COMPLETED)
        self.assertEqual(pop.status, DownloadStatus.COMPLETED)
        self.assertEqual(sorted(dirs), [
            ("Song One", os.path.join(self.tmp.name, "Rap")),
            ("Song Two", os.path.join(self.tmp.name, "Pop")),
        ])
        self.assertTrue(os.path.isdir(os.path.join(self.tmp.name, "Rap")))
        self.assertTrue(os.path.isdir(os.path.join(self.tmp.name, "Pop")))


class TestParallelDownloads(unittest.TestCase):
    setUp = TestDownloadWorker.setUp

    def _run_tracking_overlap(self, queue, **config):
        """Run the queue with a slow fake download and return the most songs that overlapped, and per-song overlap.

        @param queue: Queue to run.
        """
        lock, running, peak, clashes = threading.Lock(), [], [0], []

        def slow(track, *args, **kwargs):
            with lock:
                if track["track"] in running:
                    clashes.append(track["track"])
                running.append(track["track"])
                peak[0] = max(peak[0], len(running))
            time.sleep(0.1)
            with lock:
                running.remove(track["track"])
            return SUCCESS

        worker = DownloadWorker(queue, dict(self.config, **config))
        with mock.patch(RUN_DOWNLOAD, side_effect=slow):
            worker.run()
        return peak[0], clashes

    def test_no_limit_starts_every_song_at_once(self):
        queue = DownloadQueue()
        for n in range(20):
            queue.add_track("A", str(n))
        with mock.patch("gui.workers.download_worker.MemoryGuard.hold_reason", return_value=None):
            peak, _ = self._run_tracking_overlap(queue, parallel_downloads=0)
        self.assertGreater(peak, 8)

    def test_downloads_up_to_the_limit_at_once(self):
        for limit in (1, 3):
            queue = DownloadQueue()
            for i in range(8):
                queue.add_track("Artist", f"Song {i}")
            peak, _ = self._run_tracking_overlap(queue, parallel_downloads=limit)
            self.assertEqual(peak, limit)
            self.assertEqual(queue.completed_count, 8)

    def test_same_song_from_two_sources_never_overlaps(self):
        queue = DownloadQueue()
        for source in ("Rap", "Pop", "Mix"):
            queue.add_track("Artist", "Same", playlist=source)
        queue.add_track("Artist", "Other")
        peak, clashes = self._run_tracking_overlap(queue, parallel_downloads=4)
        self.assertEqual(clashes, [])
        self.assertEqual(peak, 2)
        self.assertEqual(queue.completed_count, 4)

    def test_cancel_stops_every_running_download(self):
        queue = DownloadQueue()
        items = [queue.add_track("Artist", f"Song {i}") for i in range(5)]
        worker = DownloadWorker(queue, dict(self.config, parallel_downloads=3))
        proc = _fake_process()
        release = threading.Event()
        release.set()
        with mock.patch(RUN_DOWNLOAD, side_effect=_blocking_run(proc, release)):
            worker.start()
            self.assertTrue(_wait_until(lambda: len(worker._processes) == 3))
            worker.cancel()
            self.assertTrue(worker.wait(5000))
        self.assertEqual(proc.terminate.call_count, 3)
        self.assertEqual([i.status for i in items],
                         [DownloadStatus.CANCELLED] * 3 + [DownloadStatus.PENDING] * 2)

    def test_one_crashing_download_does_not_stop_the_rest(self):
        queue = DownloadQueue()
        bad = queue.add_track("Artist", "Bad")
        good = queue.add_track("Artist", "Good")
        worker = DownloadWorker(queue, self.config)
        with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS), \
             mock.patch("gui.workers.download_worker.find_existing_track",
                        side_effect=lambda d, t: 1 / 0 if t["track"] == "Bad" else None):
            worker.run()
        self.assertEqual(bad.status, DownloadStatus.FAILED)
        self.assertEqual(good.status, DownloadStatus.COMPLETED)

    def test_pause_starts_nothing_new_until_resumed(self):
        queue = DownloadQueue()
        for i in range(3):
            queue.add_track("Artist", f"Song {i}")
        worker = DownloadWorker(queue, self.config)
        worker.pause()
        with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS) as run:
            worker.start()
            time.sleep(0.3)
            run.assert_not_called()
            worker.resume()
            self.assertTrue(worker.wait(5000))
        self.assertEqual(queue.completed_count, 3)


class TestCopyAndProgress(unittest.TestCase):
    setUp = TestDownloadWorker.setUp

    def _two_playlists(self, **second):
        """Queue one song for Rap and Pop, with the Rap file on disk, and return the Pop item and the worker."""
        self.config["save_by_source_folder"] = True
        os.makedirs(os.path.join(self.tmp.name, "Rap"))
        path = os.path.join(self.tmp.name, "Rap", "A - B.mp3")
        with open(path, "wb") as f:
            f.write(b"song")
        queue = DownloadQueue()
        track = {"artist": "A", "track": "B", "uri": "spotify:track:1"}
        [rap], [pop] = queue.add_tracks([track], "Rap"), queue.add_tracks([dict(track, **second)], "Pop")
        queue.update_item_status(rap.id, DownloadStatus.COMPLETED, file_path=path)
        return pop, DownloadWorker(queue, self.config)

    def test_song_from_another_playlist_is_copied(self):
        pop, worker = self._two_playlists()
        with mock.patch(RUN_DOWNLOAD) as run, mock.patch("gui.workers.download_worker.is_cut_off", return_value=False):
            worker.run()
        run.assert_not_called()
        self.assertEqual(pop.file_path, os.path.join(self.tmp.name, "Pop", "A - B.mp3"))
        with open(pop.file_path, "rb") as f:
            self.assertEqual(f.read(), b"song")
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "Pop")), ["A - B.mp3"])

    def test_different_song_picked_video_or_format_is_downloaded(self):
        for second, fmt in (({"uri": "spotify:track:2"}, "mp3"), ({"video_id": "a" * 11}, "mp3"), ({}, "flac")):
            with self.subTest(second=second, fmt=fmt), tempfile.TemporaryDirectory() as folder:
                self.tmp, self.config["output_dir"] = mock.Mock(), folder
                self.tmp.name, self.config["audio_format"] = folder, fmt
                _, worker = self._two_playlists(**second)
                with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS) as run:
                    worker.run()
                run.assert_called_once()

    def test_memory_limit_downloads_one_song_at_a_time(self):
        queue = DownloadQueue()
        for n in range(4):
            queue.add_track("A", str(n))
        worker = DownloadWorker(queue, dict(self.config, parallel_downloads=4, memory_limit_gb=1))
        held, running, most = [], [], []
        worker.held_changed.connect(held.append)

        def download(*args, **kwargs):
            running.append(1)
            most.append(len(running))
            time.sleep(0.15)
            running.pop()
            return DownloadResult(False, None, "no")

        with mock.patch(RUN_DOWNLOAD, side_effect=download), \
                mock.patch("utils.memory.app_memory_mb", return_value=5000):
            worker.run()
        self.assertEqual(len(most), 4)
        self.assertEqual(max(most), 1)
        self.assertIn("1 GB memory limit", held[0])

    def test_a_bad_setting_stops_the_queue_and_keeps_the_songs(self):
        queue = DownloadQueue()
        items = [queue.add_track("A", str(n)) for n in range(20)]
        worker = DownloadWorker(queue, self.config)
        error = BAD_ARGS_PREFIX + "no such option"
        with mock.patch(RUN_DOWNLOAD, return_value=mock.Mock(success=False, path=None, error=error)) as run:
            worker.run()
        self.assertLessEqual(run.call_count, 8)
        self.assertEqual({i.status for i in items}, {DownloadStatus.PENDING})
        self.assertEqual(worker.stop_reason, error)

    def test_progress_comes_from_yt_dlp_output(self):
        item = QueueItem(id="1", artist="A", track="B")
        worker = DownloadWorker(DownloadQueue(), self.config)
        seen = []
        worker.track_progress.connect(lambda item_id, progress: seen.append((item_id, progress)))
        hook = worker._progress_hook(item)
        for line in ("[youtube] x: Downloading", "[download]   0.1% of 3MiB", "[download]  50.0% of 3MiB",
                     "[download]  51.0% of 3MiB", "[download] 100% of 3MiB in 00:01", "[download] Destination: 9%"):
            hook(line)
        self.assertEqual(seen, [("1", 45), ("1", 90)])


class TestDownloadsView(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = {"output_dir": self.tmp.name, "audio_format": "mp3", "enable_metadata_embedding": False}
        self.queue = DownloadQueue()
        self.view = DownloadsView(self.config, self.queue)
        self.addCleanup(self.view.deleteLater)

        ffmpeg = mock.patch(CONFIGURE_FFMPEG, return_value="ffmpeg")
        self.configure_ffmpeg = ffmpeg.start()
        self.addCleanup(ffmpeg.stop)

        box = mock.patch(VIEW_MESSAGEBOX)
        self.messagebox = box.start()
        self.addCleanup(box.stop)
        self.messagebox.Yes = QMessageBox.Yes
        self.messagebox.No = QMessageBox.No
        self.messagebox.question.return_value = QMessageBox.Yes

    def _finish_worker(self):
        """Wait until the view has handled its worker's finished signal."""
        self.assertTrue(_wait_until(lambda: self.view.worker is None))

    def test_start_stays_disabled_until_worker_finished(self):
        self.queue.add_track("Artist A", "Song One")
        proc = _fake_process()
        release = threading.Event()

        with mock.patch(RUN_DOWNLOAD, side_effect=_blocking_run(proc, release)), \
             mock.patch("gui.views.downloads_view.DownloadWorker", side_effect=DownloadWorker) as ctor:
            self.view._start_downloads()
            worker = self.view.worker
            self.assertTrue(_wait_until(lambda: worker._processes))

            self.view._cancel_downloads()
            proc.terminate.assert_called()
            self.assertFalse(self.view.start_btn.isEnabled())

            self.queue.add_track("Artist B", "Song Two")
            self.view._start_downloads()
            self.assertIs(self.view.worker, worker)
            self.assertEqual(ctor.call_count, 1)
            self.assertIs(worker.parent(), self.view)

            release.set()
            self._finish_worker()

        self.assertTrue(self.view.start_btn.isEnabled())
        self.assertFalse(self.view.cancel_btn.isEnabled())

    def test_worker_finished_is_handled_on_the_gui_thread(self):
        from PySide6.QtCore import QThread

        threads = []
        original = DownloadsView._on_worker_finished

        def record(view, worker):
            threads.append(QThread.currentThread())
            original(view, worker)

        self.queue.add_track("Artist A", "Song One")
        with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS), \
             mock.patch.object(DownloadsView, "_on_worker_finished", record):
            self.view._start_downloads()
            self._finish_worker()

        self.assertEqual(threads, [APP.thread()])

    def test_one_completion_message_with_counts_for_this_run(self):
        self.queue.add_track("Artist A", "Song One")
        with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS), \
             mock.patch("gui.views.downloads_view.notify") as notice:
            self.view._start_downloads()
            self._finish_worker()
            self.assertEqual(notice.call_count, 1)

            self.queue.add_track("Artist B", "Song Two")
            self.view._start_downloads()
            self._finish_worker()

        self.assertEqual(notice.call_count, 2)
        self.assertIn("Downloaded 1 tracks", notice.call_args[0][0])

    def test_ffmpeg_missing_reenables_start(self):
        self.queue.add_track("Artist A", "Song One")
        self.configure_ffmpeg.side_effect = FileNotFoundError("FFmpeg not found")
        with mock.patch(RUN_DOWNLOAD) as run:
            self.view._start_downloads()
            self._finish_worker()
        run.assert_not_called()
        self.assertTrue(self.view.start_btn.isEnabled())
        self.assertFalse(self.view.pause_btn.isEnabled())
        self.assertFalse(self.view.cancel_btn.isEnabled())

    def test_failed_item_error_is_status_tooltip(self):
        self.queue.add_track("Artist A", "Song One")
        failure = DownloadResult(False, None, "No YouTube results for this track.")
        with mock.patch(RUN_DOWNLOAD, return_value=failure):
            self.view._start_downloads()
            self._finish_worker()
        self.assertEqual(self.view.table.item(0, 3).toolTip(), "No YouTube results for this track.")

        self.queue.retry_failed()
        self.assertEqual(self.view.table.item(0, 3).toolTip(), "")

    def test_batched_add_fills_table_and_stats(self):
        tracks = [{"artist": f"Artist {i}", "track": f"Song {i}"} for i in range(5)]
        self.queue.add_tracks(tracks, playlist="Mix")
        self.queue.add_track("Solo", "Single")
        self.assertEqual(self.view.table.rowCount(), 6)
        self.assertEqual(self.view.table.item(0, 1).text(), "Song 0")
        self.assertEqual(self.view.table.item(0, 2).text(), "Mix")
        self.assertEqual(self.view.table.item(5, 0).text(), "Solo")
        self.assertEqual(self.view.pending_card.value_label.text(), "6")

    def test_clear_all_while_running_waits_with_timeout(self):
        self.queue.add_track("Artist A", "Song One")
        proc = _fake_process()
        release = threading.Event()
        release.set()
        with mock.patch(RUN_DOWNLOAD, side_effect=_blocking_run(proc, release)):
            self.view._start_downloads()
            worker = self.view.worker
            self.assertTrue(_wait_until(lambda: worker._processes))
            with mock.patch.object(worker, "wait", wraps=worker.wait) as wait:
                self.view._clear_all()
            self._finish_worker()

        proc.terminate.assert_called()
        wait.assert_called_once()
        self.assertTrue(wait.call_args.args, "Clear All must wait with a timeout")
        self.assertEqual(self.queue.items, [])
        self.assertEqual(self.view.table.rowCount(), 0)
        self.assertTrue(self.view.start_btn.isEnabled())

    def test_songs_at_once_is_saved_and_follows_config(self):
        with mock.patch("config.save_config") as save:
            self.view.parallel_spin.setValue(6)
        self.assertEqual(self.config["parallel_downloads"], 6)
        save.assert_called_once()
        self.config["parallel_downloads"] = 2
        self.view.show()
        self.addCleanup(self.view.hide)
        self.assertEqual(self.view.parallel_spin.value(), 2)

    def _shown(self):
        """Return the track names of the visible rows."""
        table = self.view.table
        return [table.item(r, 1).text() for r in range(table.rowCount()) if not table.isRowHidden(r)]

    def test_saved_settings_reach_running_downloads(self):
        self.view.worker = mock.Mock(config=self.config)
        self.view.use_config({"ytdlp_extra_args": ""})
        self.assertIs(self.view.worker.config, self.view.config)
        self.view.worker = None

    def test_only_downloading_rows_have_a_progress_bar(self):
        item = self.queue.add_track("A", "B")
        self.assertIsNone(self.view.table.cellWidget(0, 4))
        self.queue.update_item_status(item.id, DownloadStatus.DOWNLOADING, progress=0)
        self.view._on_track_progress(item.id, 45)
        self.assertEqual(self.view.table.cellWidget(0, 4).value(), 45)
        self.queue.update_item_status(item.id, DownloadStatus.COMPLETED, progress=100)
        self.view._on_track_progress(item.id, 90)
        self.assertIsNone(self.view.table.cellWidget(0, 4))

    def test_clear_done_keeps_the_rest_in_place(self):
        items = [self.queue.add_track("A", t) for t in ("One", "Two", "Three")]
        self.queue.update_item_status(items[0].id, DownloadStatus.COMPLETED)
        self.view._clear_completed()
        self.queue.update_item_status(items[2].id, DownloadStatus.FAILED, error_message="boom")
        self.assertEqual(self._shown(), ["Two", "Three"])
        self.assertEqual(self.view.table.item(1, 3).text(), "Failed")

    def test_failed_only_filter_follows_status_changes(self):
        a, b, c = (self.queue.add_track("Artist", t) for t in ("One", "Two", "Three"))
        self.queue.update_item_status(a.id, DownloadStatus.FAILED, error_message="boom")
        self.view.status_filter.setCurrentText("Failed only")
        self.assertEqual(self._shown(), ["One"])

        self.queue.update_item_status(c.id, DownloadStatus.FAILED, error_message="boom")
        self.queue.add_track("Artist", "Four")
        self.assertEqual(self._shown(), ["One", "Three"])

        self.queue.retry_failed()
        self.assertEqual(self._shown(), [])
        self.view.status_filter.setCurrentText("All songs")
        self.assertEqual(self._shown(), ["One", "Two", "Three", "Four"])

    def test_text_filter_matches_artist_track_or_source(self):
        self.queue.add_track("Beyoncé", "Halo", playlist="Pop")
        self.queue.add_track("Usher", "Yeah", playlist="RnB")
        self.queue.add_track("Halogen", "Song")
        for text, shown in (("HALO", ["Halo", "Song"]), ("rnb", ["Yeah"]), ("ush", ["Yeah"]), ("zzz", []),
                            ("", ["Halo", "Yeah", "Song"])):
            self.view.text_filter.setText(text)
            self.assertEqual(self._shown(), shown, text)

    def test_filtering_does_not_change_what_downloads(self):
        self.queue.add_track("Artist", "One")
        self.view.status_filter.setCurrentText("Failed only")
        with mock.patch(RUN_DOWNLOAD, return_value=SUCCESS):
            self.view._start_downloads()
            self._finish_worker()
        self.assertEqual(self.queue.completed_count, 1)

    def test_quitting_stops_running_downloads(self):
        self.queue.add_track("Artist A", "Song One")
        release = threading.Event()
        release.set()
        with mock.patch(RUN_DOWNLOAD, side_effect=_blocking_run(_fake_process(), release)):
            self.view._start_downloads()
            worker = self.view.worker
            self.assertTrue(_wait_until(lambda: worker._processes))
            self.view._stop_for_quit()
            self.assertTrue(worker.isFinished())
            self._finish_worker()

    def test_save_by_source_checkbox_follows_config_when_shown(self):
        with mock.patch("config.save_config"):
            self.view.save_by_source_check.setChecked(True)
        self.config["save_by_source_folder"] = False
        self.view.show()
        self.addCleanup(self.view.hide)
        self.assertFalse(self.view.save_by_source_check.isChecked())

    def test_save_by_source_checkbox_updates_config(self):
        self.assertFalse(self.view.save_by_source_check.isChecked())
        with mock.patch("config.save_config"):
            self.view.save_by_source_check.setChecked(True)
        self.assertTrue(self.config["save_by_source_folder"])
        with mock.patch("config.save_config"):
            self.view.save_by_source_check.setChecked(False)
        self.assertFalse(self.config["save_by_source_folder"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
