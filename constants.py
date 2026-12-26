import os
import sys


INSTALLED_MARKER = "installed"  # file that the installer and the .deb package put next to the exe


def is_installed() -> bool:
    """Return whether this is an installed copy, which may not write next to its exe."""
    return getattr(sys, "frozen", False) and os.path.exists(
        os.path.join(os.path.dirname(sys.executable), INSTALLED_MARKER))


def _app_dir() -> str:
    """Return where the config, the queue and other data go.

    That is the user's data folder for an installed copy, the exe folder for a portable one,
    and otherwise the folder holding this file.
    """
    if is_installed():
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/AppData/Local")
        else:
            base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        return os.path.normpath(os.path.join(base, "HARMONI Enhanced"))
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = _app_dir()

PYTHON_DEPENDENCIES = [
    "psutil",
    "colorama",
    "mutagen",
    "schedule",
    "questionary",
]

SYSTEM_DEPENDENCIES = [
    "ffmpeg",
]

# Audio Related

VALID_AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"}

AUDIO_BITRATE_OPTIONS = {
    "64k": "Very low quality (speech/podcasts)",
    "96k": "Low quality (voice focus)",
    "128k": "Medium quality (most music)",
    "192k": "Good quality (balanced size)",
    "256k": "High quality",
    "320k": "Best quality (larger file size)"
}


# Files

FAILED_FILE = os.path.join(APP_DIR, "data", "failed_downloads.json")
PROGRESS_FILE = os.path.join(APP_DIR, "data", "download_progress.json")
QUEUE_FILE = os.path.join(APP_DIR, "data", "download_queue.json")
LOG_FILE = os.path.join(APP_DIR, "app.log")
