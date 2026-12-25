"""Page that shows YouTube inside the app, so the user can pick the video for a song that failed."""

import os
from typing import Optional
from urllib.parse import urlencode

from PySide6.QtCore import QTimer, QUrl, QUrlQuery, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from downloader.ytdlp_command import is_video_id
from gui.widgets import icon_button
from gui.workers.download_queue import QueueItem

SCRIPT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources", "video_picker.js")
SEARCH_URL = "https://www.youtube.com/results?"
YOUTUBE_HOST = "www.youtube.com"
PICK_PATH = "/harmoni-use"
# YouTube itself, plus Google's cookie notice. Ads and other links lead elsewhere and are not opened.
ALLOWED_HOSTS = {YOUTUBE_HOST, "youtube.com", "m.youtube.com", "consent.youtube.com", "consent.google.com"}


def search_url(item: QueueItem) -> QUrl:
    """Return the YouTube search page for a song.

    @param item: Queue item to search for.
    """
    return QUrl(SEARCH_URL + urlencode({"search_query": f"{item.artist} - {item.track}"}))


def picked_video_id(url: QUrl) -> Optional[str]:
    """Return the video id when url is a click on one of our buttons, or None.

    @param url: Address the page is trying to open.
    """
    if url.scheme() != "https" or url.host() != YOUTUBE_HOST or url.path() != PICK_PATH:
        return None
    video_id = QUrlQuery(url).queryItemValue("v")
    return video_id if is_video_id(video_id) else None


def is_allowed(url: QUrl) -> bool:
    """Return whether the picker may open an address.

    @param url: Address the page is trying to open.
    """
    if url.toString() == "about:blank":
        return True
    return url.scheme() == "https" and url.host() in ALLOWED_HOSTS and url.path() != PICK_PATH


def song_length(item: QueueItem) -> str:
    """Return the song's length as m:ss, or an empty string when it isn't known.

    @param item: Queue item with duration_ms in its track data.
    """
    try:
        seconds = round(float(item.track_data.get("duration_ms")) / 1000)
    except (TypeError, ValueError, OverflowError):
        return ""
    return f"{seconds // 60}:{seconds % 60:02d}" if seconds > 0 else ""


class VideoPickerView(QWidget):
    """YouTube search for one song, with a button on every result to download that video."""

    video_chosen = Signal(str, str)  # item_id, video_id
    remove_requested = Signal(str)  # item_id
    closed = Signal()

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.config = config
        self.item_id: Optional[str] = None
        self.browser = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(16, 12, 16, 12)
        header.setSpacing(16)
        back_btn = icon_button("Downloads", "back", "secondary")
        back_btn.clicked.connect(self.closed)
        header.addWidget(back_btn)
        self.song_label = QLabel()
        self.song_label.setWordWrap(True)
        header.addWidget(self.song_label, 1)
        self.auto_next_check = QCheckBox("Go to next automatically")
        self.auto_next_check.setToolTip("After you pick a video or remove a song, open the next failed song.")
        self.auto_next_check.toggled.connect(self._on_auto_next_toggled)
        header.addWidget(self.auto_next_check)
        self.remove_btn = icon_button("Remove Song", "trash", "danger")
        self.remove_btn.setToolTip("Take this song out of the download queue.")
        self.remove_btn.clicked.connect(self._on_remove_clicked)
        header.addWidget(self.remove_btn)
        layout.addLayout(header)

    def open_for(self, item: QueueItem):
        """Search YouTube for a song and let the user pick its video.

        @param item: Queue item that needs a video.
        """
        self.item_id = item.id
        self.auto_next_check.blockSignals(True)
        self.auto_next_check.setChecked(bool(self.config.get("video_picker_auto_next", False)))
        self.auto_next_check.blockSignals(False)
        length = song_length(item)
        self.song_label.setText(
            f"Choose a video for {item.artist} - {item.track}" + (f"  (song length {length})" if length else "")
        )
        if self.browser is None:
            self.browser = self._create_browser()
            self.layout().addWidget(self.browser, 1)
        self.browser.load(search_url(item))

    def _create_browser(self) -> QWidget:
        """Return a browser that runs our script on YouTube and reports picked videos.

        Built on first use, since the browser engine is slow to load and most sessions never need it.
        """
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
        from PySide6.QtWebEngineWidgets import QWebEngineView

        view = self

        class PickerPage(QWebEnginePage):
            """Catches clicks on our buttons and keeps the browser on YouTube."""

            def acceptNavigationRequest(self, url, nav_type, is_main_frame):
                if not is_main_frame:
                    return True
                video_id = picked_video_id(url)
                if video_id:
                    # Leaving the page unloads it, which must wait until this call is over
                    QTimer.singleShot(0, lambda: view._on_picked(video_id))
                return is_allowed(url)

        browser = QWebEngineView(self)
        # A profile with no name keeps cookies in memory only, so nothing is stored on disk.
        profile = QWebEngineProfile()
        page = PickerPage(profile, browser)
        profile.setParent(page)  # the profile has to outlive the page
        with open(SCRIPT_PATH, encoding="utf-8") as f:
            source = f.read()
        script = QWebEngineScript()
        script.setName("harmoni-video-picker")
        script.setSourceCode(f"if (location.host === '{YOUTUBE_HOST}') {{\n{source}\n}}")
        script.setInjectionPoint(QWebEngineScript.DocumentReady)
        script.setWorldId(QWebEngineScript.ApplicationWorld)
        page.scripts().insert(script)
        browser.setPage(page)
        return browser

    def _on_picked(self, video_id: str):
        """Report the chosen video once.

        @param video_id: YouTube video id.
        """
        item_id, self.item_id = self.item_id, None
        if item_id:
            self.video_chosen.emit(item_id, video_id)

    def _on_remove_clicked(self):
        """Ask for the song to be removed, once."""
        item_id, self.item_id = self.item_id, None
        if item_id:
            self.remove_requested.emit(item_id)

    def _on_auto_next_toggled(self, checked: bool):
        """Remember whether to open the next failed song after this one.

        @param checked: Checkbox state.
        """
        self.config["video_picker_auto_next"] = bool(checked)
        try:
            from config import save_config
            save_config(self.config)
        except Exception:
            pass

    def hideEvent(self, event):
        """Unload the page when the user leaves it, so a playing video stops. Minimizing the window keeps it.

        @param event: The Qt hide event.
        """
        if self.browser is not None and not event.spontaneous():
            self.browser.setUrl(QUrl("about:blank"))
        super().hideEvent(event)
