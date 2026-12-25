"""Tests for picking a YouTube video by hand for a song that failed. The browser itself is never started."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QWidget

from config import DEFAULT_CONFIG
from downloader import ytdlp_command
from downloader.ytdlp_command import NO_RESULTS_MESSAGE, DownloadResult, build_search_command, run_download
from gui.views import video_picker_view as picker
from gui.workers.download_queue import DownloadQueue, DownloadStatus, QueueItem

APP = QApplication.instance() or QApplication([])
VIDEO = "dQw4w9WgXcQ"
TRACK = {"artist": "A", "track": "B (Live)", "duration_ms": 200000, "video_id": VIDEO}


class TestChosenVideoDownload(unittest.TestCase):
    def test_command_uses_the_video_without_search_or_length_filter(self):
        cmd = build_search_command(TRACK, "out", "mp3", {})
        self.assertIn(f"https://www.youtube.com/watch?v={VIDEO}", cmd)
        self.assertNotIn("--match-filter", cmd)
        self.assertFalse([a for a in cmd if a.startswith("ytsearch")])

    def test_bad_video_id_falls_back_to_search(self):
        for bad in ("--exec=calc", "", None, 5):
            cmd = build_search_command(dict(TRACK, video_id=bad), "out", "mp3", {})
            self.assertTrue([a for a in cmd if a.startswith("ytsearch5:")], bad)

    def test_failure_never_searches_for_something_else(self):
        failed = DownloadResult(False, None, NO_RESULTS_MESSAGE)
        with mock.patch.object(ytdlp_command, "_run_once", return_value=failed) as run:
            self.assertFalse(run_download(TRACK, "out", "mp3", {}).success)
        for call in run.call_args_list:
            self.assertIn(f"https://www.youtube.com/watch?v={VIDEO}", call.args[0])


class TestPickerUrls(unittest.TestCase):
    def test_only_our_button_address_picks_a_video(self):
        pick = lambda url: picker.picked_video_id(QUrl(url))
        self.assertEqual(pick(f"https://www.youtube.com/harmoni-use?v={VIDEO}"), VIDEO)
        for url in (f"https://www.youtube.com/watch?v={VIDEO}", f"https://evil.com/harmoni-use?v={VIDEO}",
                    "https://www.youtube.com/harmoni-use?v=--exec", "https://www.youtube.com/harmoni-use"):
            self.assertIsNone(pick(url), url)

    def test_browser_stays_on_youtube(self):
        allowed = lambda url: picker.is_allowed(QUrl(url))
        for url in ("https://www.youtube.com/results?search_query=x", "https://consent.youtube.com/m", "about:blank"):
            self.assertTrue(allowed(url), url)
        for url in ("https://ads.example.com/", "http://www.youtube.com/", "file:///C:/x", "https://youtube.com.evil.com/",
                    f"https://www.youtube.com/harmoni-use?v={VIDEO}"):
            self.assertFalse(allowed(url), url)

    def test_search_and_length(self):
        item = QueueItem(id="1", artist="Beyoncé & Co", track="Halo?", track_data={"duration_ms": "201000"})
        self.assertEqual(picker.search_url(item).toString(QUrl.FullyEncoded),
                         "https://www.youtube.com/results?search_query=Beyonc%C3%A9+%26+Co+-+Halo%3F")
        self.assertEqual(picker.song_length(item), "3:21")
        for bad in (None, "", "x", "inf", 0):
            item.track_data["duration_ms"] = bad
            self.assertEqual(picker.song_length(item), "")


class FakeBrowser(QWidget):
    """Stands in for the web view and records what it was asked to open."""

    def __init__(self):
        super().__init__()
        self.opened = []

    def load(self, url):
        self.opened.append(url.toString())

    setUrl = load


class TestPickerFlow(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch("gui.main_window.AppUpdateCheckWorker.start"), \
             mock.patch("gui.views.spotify_view.SpotifyPKCEAuth.load_cached_token", return_value=None):
            self.window = MainWindow(dict(DEFAULT_CONFIG, output_dir=tmp.name))
        self.addCleanup(self.window.deleteLater)
        self.window.show()
        self.addCleanup(self.window.hide)
        self.browser = FakeBrowser()
        self.window.video_picker_view._create_browser = lambda: self.browser
        self.queue = self.window.download_queue
        self.view = self.window.downloads_view
        self.item = self.queue.add_track("A", "B")
        self.queue.update_item_status(self.item.id, DownloadStatus.FAILED, error_message="boom")

    def _open(self):
        self.view.table.cellWidget(0, 5).click()
        self.assertIs(self.window.view_stack.currentWidget(), self.window.video_picker_view)

    def test_only_failed_songs_have_the_button(self):
        self.queue.add_track("C", "D")
        self.assertIsNotNone(self.view.table.cellWidget(0, 5))
        self.assertIsNone(self.view.table.cellWidget(1, 5))
        self.view._retry_failed()
        self.assertIsNone(self.view.table.cellWidget(0, 5))

    def test_button_is_tall_enough_to_read(self):
        from gui.styles import get_stylesheet

        self.window.setStyleSheet(get_stylesheet())
        self.window._navigate_to_view("downloads")
        APP.processEvents()
        self.assertGreaterEqual(self.view.table.cellWidget(0, 5).height(), 20)

    def test_picking_downloads_that_video_and_returns(self):
        self._open()
        self.assertIn("search_query=A", self.browser.opened[0])
        with mock.patch.object(self.view, "_start_downloads") as start:
            self.window.video_picker_view._on_picked(VIDEO)
            self.window.video_picker_view._on_picked("a" * 11)
        start.assert_called_once()
        self.assertEqual(self.item.track_data["video_id"], VIDEO)
        self.assertEqual(self.item.status, DownloadStatus.PENDING)
        self.assertIs(self.window.view_stack.currentWidget(), self.view)
        self.assertEqual(self.browser.opened[-1], "about:blank")

    def test_picking_does_not_start_songs_the_user_left_waiting(self):
        self.queue.add_track("C", "D")
        self._open()
        with mock.patch.object(self.view, "_start_downloads") as start:
            self.window.video_picker_view._on_picked(VIDEO)
        start.assert_not_called()

    def _three_failed(self):
        """Return three failed items, the first being self.item, with a pending one between them."""
        second = self.queue.add_track("C", "D")
        self.queue.add_track("Waiting", "Song")
        third = self.queue.add_track("E", "F")
        for item in (second, third):
            self.queue.update_item_status(item.id, DownloadStatus.FAILED, error_message="boom")
        return self.item, second, third

    def test_auto_next_walks_the_failed_songs_then_returns(self):
        first, second, third = self._three_failed()
        picker_view = self.window.video_picker_view
        with mock.patch("config.save_config") as save, mock.patch.object(self.view, "_start_downloads"):
            self.view.table.cellWidget(1, 5).click()
            picker_view.auto_next_check.setChecked(True)
            save.assert_called_once()
            picker_view._on_picked(VIDEO)
            self.assertEqual(picker_view.item_id, third.id)
            self.assertIs(self.window.view_stack.currentWidget(), picker_view)
            picker_view.remove_btn.click()
            self.assertEqual(picker_view.item_id, first.id)
            self.assertNotIn("about:blank", self.browser.opened)
            picker_view._on_picked(VIDEO)
        self.assertIs(self.window.view_stack.currentWidget(), self.view)
        self.assertIsNone(self.queue.get_item(third.id))
        self.assertEqual([i.status.value for i in self.queue.items], ["pending"] * 3)

    def test_remove_without_auto_next_returns_to_the_list(self):
        _, second, _ = self._three_failed()
        self._open()
        self.window.video_picker_view.remove_btn.click()
        self.assertIs(self.window.view_stack.currentWidget(), self.view)
        self.assertIsNone(self.queue.get_item(self.item.id))
        self.assertEqual(self.view.table.rowCount(), 3)
        self.assertEqual(self.view.table.item(0, 0).data(256), second.id)

    def test_every_way_back_works(self):
        sidebar = self.window.sidebar
        for leave in (self.window.video_picker_view.closed.emit,
                      lambda: sidebar.itemClicked.emit(sidebar.item(3)),
                      lambda: self.window._navigate_to_view("downloads")):
            self._open()
            leave()
            self.assertIs(self.window.view_stack.currentWidget(), self.view)
        self.assertEqual(self.item.status, DownloadStatus.FAILED)

    def test_song_removed_or_retried_meanwhile_is_ignored(self):
        self.assertIsNone(self.queue.use_video("gone", VIDEO))
        self.queue.retry_failed()
        self.assertIsNone(self.queue.use_video(self.item.id, VIDEO))
        self.assertNotIn("video_id", self.item.track_data)


if __name__ == "__main__":
    unittest.main()
