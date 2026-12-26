"""Builds and runs the yt-dlp search download for a single track."""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from downloader.video_match import EXACT, LOOSE, NORMAL, PROFILES, allowed_seconds, rank_matches
from utils.logger import log_warning
from utils.system import hidden_subprocess_kwargs
from utils.ytdlp_args import build_extra_ytdlp_args

DEFAULT_DURATION_TOLERANCE = 15
MAX_DOWNLOADS_REACHED = 101
FORBIDDEN_RETRY_DELAY = 2
SEARCH_RESULTS = 15
ISRC_RESULTS = 5
ISRC_SECONDS = 5  # the ISRC names one recording, so its length has to be about the same
MAX_VIDEOS_TRIED = 3
DEFAULT_LOOSE_SECONDS = 60


_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def is_video_id(value) -> bool:
    """Return whether value looks like a YouTube video id.

    @param value: Value to check.
    """
    return isinstance(value, str) and bool(_VIDEO_ID.fullmatch(value))


@dataclass
class DownloadResult:
    """Outcome of one track download."""

    success: bool
    path: Optional[str] = None
    error: Optional[str] = None


def get_base_filename(artist: str, track: str) -> str:
    """Return the "Artist - Track" file stem yt-dlp writes, with slashes and a leading drive letter made safe.

    @param artist: Artist name.
    @param track: Track title.
    """
    name = f"{artist} - {track}".replace("/", "-").replace("\\", "-")
    return re.sub(r"^(\w):", r"\1-", name)  # Windows takes "D:Ream" for a file on the D: drive


def _track_names(track: dict) -> tuple[str, str]:
    """Return the stripped artist and track title from a track dict.

    @param track: Track dict with "artist" and "track" keys.
    """
    return (track.get("artist") or "").strip(), (track.get("track") or "").strip()


def _duration_seconds(track: dict) -> Optional[float]:
    """Return the track length in seconds from duration_ms, or None when missing or invalid.

    @param track: Track dict that may carry duration_ms as an int or a string.
    """
    try:
        ms = float(track.get("duration_ms"))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(ms) or ms <= 0:
        return None
    return ms / 1000.0


def _duration_tolerance(config: dict) -> float:
    """Return the allowed difference in seconds between the track and the video length.

    @param config: App config, read for match_duration_tolerance.
    """
    try:
        return max(0.0, float(config.get("match_duration_tolerance", DEFAULT_DURATION_TOLERANCE)))
    except (TypeError, ValueError):
        return float(DEFAULT_DURATION_TOLERANCE)


def match_profile(config: dict) -> str:
    """Return the chosen matching profile, or the normal one when the config has none.

    @param config: App config, read for match_profile.
    """
    profile = config.get("match_profile")
    return profile if profile in PROFILES else NORMAL


def _allowed_seconds(config: dict) -> float:
    """Return how many seconds a video may differ from the song in the chosen profile.

    @param config: App config, read for the matching settings.
    """
    try:
        loose = max(0.0, float(config.get("loose_match_seconds", DEFAULT_LOOSE_SECONDS)))
    except (TypeError, ValueError):
        loose = float(DEFAULT_LOOSE_SECONDS)
    return allowed_seconds(match_profile(config), _duration_tolerance(config), loose)


def _ffmpeg_location() -> Optional[str]:
    """Return the ffmpeg path to hand to yt-dlp, or None when ffmpeg cannot be found."""
    from utils.ffmpeg import get_ffmpeg_path

    try:
        return get_ffmpeg_path()
    except FileNotFoundError:
        return None


COOKIE_FLAGS = ("--cookies", "--cookies-from-browser")
RETRY_PLAYER_CLIENTS = "youtube:player_client=tv,web_safari,android"
MIN_NODE_MAJOR = 20


def uses_cookies(args: list[str]) -> bool:
    """Return whether the extra yt-dlp args sign in with cookies.

    @param args: Extra yt-dlp arguments.
    """
    return any(a in COOKIE_FLAGS or a.startswith(tuple(f + "=" for f in COOKIE_FLAGS)) for a in args)


def _without_cookies(args: list[str]) -> list[str]:
    """Return the extra args with every cookie flag and its value removed.

    @param args: Extra yt-dlp arguments.
    """
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a in COOKIE_FLAGS:
            skip = True
        elif not a.startswith(tuple(f + "=" for f in COOKIE_FLAGS)):
            out.append(a)
    return out


def _node_is_supported(path: str) -> bool:
    """Return whether the Node.js at path is new enough for yt-dlp's YouTube challenge solver.

    @param path: Path to the node executable.
    """
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10, **hidden_subprocess_kwargs())
        return int(out.stdout.strip().lstrip("v").split(".")[0]) >= MIN_NODE_MAJOR
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def find_js_runtime() -> Optional[tuple[str, str]]:
    """Return (name, path) of a JavaScript runtime yt-dlp can use for signed-in YouTube downloads, or None."""
    exe = ".exe" if os.name == "nt" else ""
    home = os.path.expanduser("~")
    places = {
        "deno": [shutil.which("deno"), os.path.join(home, ".deno", "bin", "deno" + exe)],
        "node": [
            shutil.which("node"),
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "nodejs", "node.exe"),
            "/opt/homebrew/bin/node",
            "/usr/local/bin/node",
        ],
    }
    for name, candidates in places.items():
        for path in candidates:
            if path and os.path.isfile(path) and (name == "deno" or _node_is_supported(path)):
                return name, path
    return None


def resolve_extra_args(config: dict) -> list[str]:
    """Return the user's extra yt-dlp args, adding a JS runtime when cookies are used.

    Signed-in YouTube requests need a JavaScript runtime. Without one every download fails, so cookies are
    dropped when no runtime is installed.

    @param config: App config, read for ytdlp_extra_args and ffmpeg_extra_args.
    """
    args = build_extra_ytdlp_args(config)
    if not uses_cookies(args) or "--js-runtimes" in args:
        return args
    runtime = find_js_runtime()
    if runtime is None:
        log_warning(f"yt-dlp cookies ignored: {NO_JS_RUNTIME_MESSAGE}")
        return _without_cookies(args)
    name, path = runtime
    return args + ["--js-runtimes", f"{name}:{path}"]


def _simplified_title(title: str) -> str:
    """Return the title without bracketed qualifiers or a " - Remastered" style suffix, for a looser retry search.

    @param title: Track title from Spotify.
    """
    core = title.split(" - ", 1)[0]
    core = re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", " ", core)
    return re.sub(r"\s+", " ", core).strip()


def build_search_command(
    track: dict,
    output_dir: str,
    audio_format: str,
    config: Optional[dict],
    *,
    title: Optional[str] = None,
    extra_args: Optional[list[str]] = None,
) -> list[str]:
    """Return the yt-dlp argv that saves a track as audio, from its video_id or else the first search result.

    @param track: Track dict with artist, track and optionally video_id.
    @param output_dir: Folder the audio file is written to.
    @param audio_format: Target audio format such as mp3 or flac.
    @param config: App config, read for ytdlp_path and extra args.
    @param title: Title to search for instead of the track's own, for a retry with a simpler query.
    @param extra_args: Extra yt-dlp args to use instead of reading them from config.
    """
    config = config or {}
    artist, track_title = _track_names(track)
    query = f"{artist} - {title or track_title}"
    output = os.path.join(output_dir, f"{get_base_filename(artist, track_title)}.%(ext)s")

    cmd = [(config.get("ytdlp_path") or "").strip() or "yt-dlp"]

    if is_video_id(track.get("video_id")):
        cmd.append(f"https://www.youtube.com/watch?v={track['video_id']}")
    else:
        cmd.append(f"ytsearch1:{query}")

    cmd += ["--no-playlist", "-x", "--audio-format", audio_format, "-o", output]

    ffmpeg = _ffmpeg_location()
    if ffmpeg:
        cmd += ["--ffmpeg-location", ffmpeg]

    cmd.extend(build_extra_ytdlp_args(config) if extra_args is None else extra_args)
    return cmd


NO_JS_RUNTIME_MESSAGE = "Signed-in YouTube downloads need Node.js 20+ or Deno installed."
SIGN_IN_HINT = (
    "Add --cookies-from-browser firefox to Extra yt-dlp arguments in Settings, with Firefox signed in to YouTube. "
    "Chrome and Edge usually keep their cookies locked on Windows. "
    "This needs Node.js 20+ or Deno installed."
)
NO_RESULTS_MESSAGE = (
    "YouTube returned no search results. Explicit or age-restricted tracks only show up when signed in. " + SIGN_IN_HINT
)

NO_MATCH_MESSAGES = {
    EXACT: "No exact match on YouTube. Choose the video yourself, or use the Normal profile in Settings.",
    NORMAL: "No search result matched the title and length. Choose the video yourself, or use the Loose profile in Settings.",
    LOOSE: "Nothing similar found on YouTube. Choose the video yourself.",
}
UNKNOWN_LENGTH_MESSAGE = "This song's length isn't known, and the Exact profile needs it."

_ERROR_PATTERNS = (
    (("http error 429", "too many requests"), "YouTube is rate limiting requests (HTTP 429). Wait a while and retry."),
    (("confirm your age",), "This track is age-restricted on YouTube and needs sign-in. " + SIGN_IN_HINT),
    (("sign in to confirm",), "YouTube asked to sign in to confirm you are not a bot. " + SIGN_IN_HINT),
    (("ffmpeg not found", "ffprobe and ffmpeg not found", "ffmpeg is not installed"), "FFmpeg not found. Install FFmpeg or set its path in settings."),
    (("no supported javascript runtime",), "YouTube needs a JavaScript runtime for this download. " + NO_JS_RUNTIME_MESSAGE),
    (("requested format is not available", "only images are available"), "YouTube offered no audio for this video. Retry later, or update yt-dlp."),
    (("no video results", "no results"), "No YouTube results for this track."),
)


# Starts every error that comes from the user's own yt-dlp arguments, which would fail every other song as well
BAD_ARGS_PREFIX = "Check Extra yt-dlp arguments in Settings: "
_COOKIE_ERRORS = ("cookie database", "cookies database", "failed to load cookies", "failed to decrypt with dpapi",
                  "unsupported browser")


def _bad_args_error(lines: list[str]) -> Optional[str]:
    """Return a message when yt-dlp refused its arguments or could not read the cookies, otherwise None.

    @param lines: Output lines from yt-dlp.
    """
    for line in lines:
        _, refused, reason = line.partition("yt-dlp: error: ")
        if not refused:
            _, refused, reason = line.partition("yt-dlp.exe: error: ")
        if refused:
            return BAD_ARGS_PREFIX + reason.strip()
        if line.startswith("ERROR:") and any(text in line.lower() for text in _COOKIE_ERRORS):
            return (BAD_ARGS_PREFIX + "yt-dlp could not read the browser's cookies. Chrome and Edge usually keep them "
                    "locked on Windows, Firefox works.")
    return None


def describe_ytdlp_error(lines: list[str], fallback: str) -> str:
    """Turn yt-dlp output into a short error message.

    @param lines: Output lines from yt-dlp, stdout and stderr merged.
    @param fallback: Message returned when no line explains the failure.
    """
    text = "\n".join(lines).lower()
    for needles, message in _ERROR_PATTERNS:
        if any(n in text for n in needles):
            return message
    for line in reversed(lines):
        if line.strip().startswith("ERROR:"):
            return line.strip()
    return fallback


def _drain(stream, lines: list[str], output_hook: Optional[Callable[[str], None]]) -> None:
    """Read a text stream line by line into lines until it closes.

    @param stream: The process stdout.
    @param lines: List that receives each line without its newline.
    @param output_hook: Optional callback for each line.
    """
    try:
        for raw in stream:
            line = raw.rstrip("\r\n")
            lines.append(line)
            if output_hook:
                # A failing hook must not stop the drain, or yt-dlp blocks on a full pipe.
                try:
                    output_hook(line)
                except Exception:
                    pass
    except (OSError, ValueError):
        pass


def _stop_process(process) -> None:
    """Terminate a process, killing it when it does not exit within five seconds.

    @param process: The running Popen.
    """
    try:
        process.terminate()
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    except OSError:
        pass


FINAL_ERRORS = (
    "Cancelled",
    "yt-dlp not found",
    "Could not start yt-dlp",
    "FFmpeg not found",
    "YouTube is rate limiting",
    BAD_ARGS_PREFIX,
)


def _run_ytdlp(
    cmd: list[str],
    popen_hook: Optional[Callable],
    cancel_check: Optional[Callable[[], bool]],
    output_hook: Optional[Callable[[str], None]],
) -> tuple[list[str], Optional[DownloadResult]]:
    """Run one yt-dlp command and return its output lines, and a failed result when it did not work.

    @param cmd: The yt-dlp argv.
    @param popen_hook: Called with the Popen right after it starts, so a caller can kill it.
    @param cancel_check: Polled while yt-dlp runs, a true result terminates the process.
    @param output_hook: Called with each output line as it arrives.
    """
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **hidden_subprocess_kwargs(background=True),
        )
    except FileNotFoundError:
        return [], DownloadResult(False, None, "yt-dlp not found. Please install yt-dlp.")
    except OSError as e:
        return [], DownloadResult(False, None, f"Could not start yt-dlp: {e}")

    if sys.platform != "win32":
        try:
            os.setpriority(os.PRIO_PROCESS, process.pid, 10)
        except (OSError, TypeError):
            pass  # it already ended, or the system does not allow it

    if popen_hook:
        popen_hook(process)

    lines: list[str] = []
    reader = threading.Thread(target=_drain, args=(process.stdout, lines, output_hook), daemon=True)
    reader.start()

    cancelled = False
    while process.poll() is None:
        if cancel_check and cancel_check():
            cancelled = True
            _stop_process(process)
            break
        time.sleep(0.1)

    returncode = process.wait()
    reader.join(timeout=5)

    if cancelled:
        return lines, DownloadResult(False, None, "Cancelled")

    if returncode not in (0, MAX_DOWNLOADS_REACHED):
        bad_args = _bad_args_error(lines)
        if bad_args:
            return lines, DownloadResult(False, None, bad_args)
        return lines, DownloadResult(
            False, None, describe_ytdlp_error(lines, f"yt-dlp exited with code {returncode}")
        )
    return lines, None


def _search(
    query: str,
    config: dict,
    extra_args: list[str],
    popen_hook: Optional[Callable],
    cancel_check: Optional[Callable[[], bool]],
) -> tuple[list[dict], Optional[DownloadResult]]:
    """Search YouTube and return the videos it lists, and a failed result when the search did not work.

    @param query: yt-dlp search such as "ytsearch15:Artist - Title".
    @param config: App config, read for ytdlp_path.
    @param extra_args: Extra yt-dlp args.
    @param popen_hook: Called with the Popen right after it starts, so a caller can kill it.
    @param cancel_check: Polled while yt-dlp runs, a true result terminates the process.
    """
    cmd = [
        (config.get("ytdlp_path") or "").strip() or "yt-dlp",
        query,
        *extra_args,
        "--flat-playlist", "--print", "%(.{id,title,channel,uploader,duration,view_count})j",
    ]
    lines, failed = _run_ytdlp(cmd, popen_hook, cancel_check, None)
    videos = []
    for line in lines:
        try:
            video = json.loads(line)
        except ValueError:
            continue  # a warning
        if isinstance(video, dict) and is_video_id(video.get("id")):
            videos.append(video)
    return videos, None if videos else failed


def _find_by_isrc(
    track: dict,
    config: dict,
    extra_args: list[str],
    popen_hook: Optional[Callable],
    cancel_check: Optional[Callable[[], bool]],
) -> tuple[list[str], Optional[DownloadResult]]:
    """Return the ids of the videos YouTube has for the song's ISRC, and a failed result when the search did not work.

    The ISRC is the code of one recording, and labels give it to YouTube with the song. That makes it find songs whose
    name YouTube takes for something else, so the title only has to be close and the artist is not compared.

    @param track: Track dict with isrc, track and duration_ms.
    @param config: App config, read for ytdlp_path and the matching profile.
    @param extra_args: Extra yt-dlp args.
    @param popen_hook: Called with the Popen right after it starts, so a caller can kill it.
    @param cancel_check: Polled while yt-dlp runs, a true result terminates the process.
    """
    isrc = re.sub(r"[\s-]", "", str(track.get("isrc") or "")).upper()
    seconds = _duration_seconds(track)
    if seconds is None or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{3}\d{7}", isrc):
        return [], None
    videos, failed = _search(f"ytsearch{ISRC_RESULTS}:{isrc}", config, extra_args, popen_hook, cancel_check)
    title = _track_names(track)[1]
    allowed = min(ISRC_SECONDS, _allowed_seconds(config))
    for wanted in (title, _simplified_title(title)):
        found = rank_matches(track, wanted, videos, seconds, allowed, LOOSE)
        if found:
            return found[:MAX_VIDEOS_TRIED], None
    return [], failed


def _find_videos(
    track: dict,
    config: dict,
    extra_args: list[str],
    popen_hook: Optional[Callable],
    cancel_check: Optional[Callable[[], bool]],
) -> tuple[list[str], Optional[DownloadResult]]:
    """Search by name and return the ids of the videos that match, the best one first, or a failed result.

    @param track: Track dict with artist, track and duration_ms.
    @param config: App config, read for ytdlp_path and the matching settings.
    @param extra_args: Extra yt-dlp args.
    @param popen_hook: Called with the Popen right after it starts, so a caller can kill it.
    @param cancel_check: Polled while yt-dlp runs, a true result terminates the process.
    """
    artist, title = _track_names(track)
    profile, seconds, allowed = match_profile(config), _duration_seconds(track), _allowed_seconds(config)
    if seconds is None:
        return [], DownloadResult(False, None, UNKNOWN_LENGTH_MESSAGE)
    simple = _simplified_title(title)
    titles = [title] + ([simple] if simple and simple != title and profile != EXACT else [])

    any_video, first_failure = False, None
    queries = [f"{artist} - {name}" for name in titles]
    # Quotes find songs whose name YouTube takes for something else, such as Shepherd - I'M SAVED.
    queries.append('"{}" "{}"'.format(artist.replace('"', ""), (simple or title).replace('"', "")))
    # YouTube hides every result for some short searches it finds suggestive, and a longer query brings them back.
    longer = f"{artist} - {simple or title} official audio"
    for query in [*queries, longer]:
        if any_video and query == longer:
            break
        videos, failed = _search(
            f"ytsearch{SEARCH_RESULTS}:{query}", config, extra_args, popen_hook, cancel_check)
        if failed:
            if failed.error.startswith(FINAL_ERRORS):
                return [], failed
            first_failure = first_failure or failed
        any_video = any_video or bool(videos)
        for wanted in titles:
            found = rank_matches(track, wanted, videos, seconds, allowed, profile)
            if found:
                return found[:MAX_VIDEOS_TRIED], None
    if any_video:
        return [], DownloadResult(False, None, NO_MATCH_MESSAGES[profile])
    return [], first_failure or DownloadResult(False, None, NO_RESULTS_MESSAGE)


def _run_once(
    cmd: list[str],
    output_dir: str,
    base_filename: str,
    popen_hook: Optional[Callable],
    cancel_check: Optional[Callable[[], bool]],
    output_hook: Optional[Callable[[str], None]],
) -> DownloadResult:
    """Run one yt-dlp command and report where the audio file landed.

    @param cmd: The yt-dlp argv.
    @param output_dir: Folder the audio file is written to.
    @param base_filename: "Artist - Track" file stem to look for afterwards.
    @param popen_hook: Called with the Popen right after it starts, so a caller can kill it.
    @param cancel_check: Polled while yt-dlp runs, a true result terminates the process.
    @param output_hook: Called with each output line as it arrives.
    """
    from downloader.metadata import find_downloaded_audio_path

    lines, failed = _run_ytdlp(cmd, popen_hook, cancel_check, output_hook)
    if failed:
        return failed

    path = find_downloaded_audio_path(output_dir, base_filename)
    if path:
        return DownloadResult(True, path, None)

    explained = describe_ytdlp_error(lines, "")
    if explained:
        return DownloadResult(False, None, explained)
    if not any(line.startswith("[youtube] ") and "Extracting URL" not in line for line in lines):
        return DownloadResult(False, None, NO_RESULTS_MESSAGE)
    return DownloadResult(False, None, "yt-dlp finished but no audio file was found.")


def run_download(
    track: dict,
    output_dir: str,
    audio_format: str,
    config: Optional[dict],
    *,
    popen_hook: Optional[Callable] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    output_hook: Optional[Callable[[str], None]] = None,
) -> DownloadResult:
    """Find one track on YouTube with the chosen matching profile and download it.

    A track with a video_id uses that video. One of unknown length uses the first search result.

    @param track: Track dict with artist, track and optionally duration_ms.
    @param output_dir: Folder the audio file is written to.
    @param audio_format: Target audio format such as mp3 or flac.
    @param config: App config passed to build_search_command.
    @param popen_hook: Called with the Popen right after it starts, so a caller can kill it.
    @param cancel_check: Polled while yt-dlp runs, a true result terminates the process.
    @param output_hook: Called with each output line as it arrives.
    """
    config = config or {}
    artist, title = _track_names(track)
    base_filename = get_base_filename(artist, title)
    extra = resolve_extra_args(config)
    attempts = [extra]
    if "--extractor-args" not in extra:
        attempts.append(extra + ["--extractor-args", RETRY_PLAYER_CLIENTS])

    def download(video: dict, args: list[str], search_title: Optional[str] = None) -> DownloadResult:
        cmd = build_search_command(video, output_dir, audio_format, config, title=search_title, extra_args=args)
        result = _run_once(cmd, output_dir, base_filename, popen_hook, cancel_check, output_hook)
        # YouTube rejects some download links at random, and running again gets a fresh link.
        if "HTTP Error 403" in (result.error or "") and not (cancel_check and cancel_check()):
            time.sleep(FORBIDDEN_RETRY_DELAY)
            result = _run_once(cmd, output_dir, base_filename, popen_hook, cancel_check, output_hook)
        return result

    def download_first(videos: list[dict], search_titles: list[Optional[str]]) -> DownloadResult:
        first_error = None
        for video in videos:
            for search_title in search_titles:
                # The last title is only for searches that YouTube hides
                if len(search_titles) > 1 and search_title is search_titles[-1] and first_error != NO_RESULTS_MESSAGE:
                    break
                for args in attempts:
                    result = download(video, args, search_title)
                    if result.success or result.error.startswith(FINAL_ERRORS):
                        return result
                    first_error = first_error or result.error
        return DownloadResult(False, None, first_error)

    if is_video_id(track.get("video_id")):
        return download_first([track], [None])
    if _duration_seconds(track) is None and match_profile(config) != EXACT:
        simple = _simplified_title(title)
        others = [simple] if simple and simple != title else []
        return download_first([track], [None, *others, f"{simple or title} official audio"])

    result, tried = None, []
    for find in (_find_by_isrc, _find_videos):
        found, failed = find(track, config, extra, popen_hook, cancel_check)
        if failed and (failed.error.startswith(FINAL_ERRORS) or find is _find_videos):
            return result or failed
        found = [video_id for video_id in found if video_id not in tried]
        tried += found
        if found:
            latest = download_first([{**track, "video_id": video_id} for video_id in found], [None])
            if latest.success or latest.error.startswith(FINAL_ERRORS):
                return latest
            result = result or latest
    return result
