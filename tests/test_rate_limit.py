"""Tests for the songs at once box, its warnings and the matching settings."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from config import DEFAULT_CONFIG, validate_config
from gui import styles
from downloader.rate_limit import rate_warning
from gui.views.downloads_view import DownloadsView
from gui.views.settings_view import SettingsView
from gui.workers.download_queue import DownloadQueue
from gui.workers.download_worker import UNLIMITED_DOWNLOADS, parallel_downloads

app = QApplication.instance() or QApplication(sys.argv)
SIGNED_IN = {"ytdlp_extra_args": "--cookies-from-browser firefox"}


class TestRateWarning(unittest.TestCase):
    def test_ranges_when_signed_in(self):
        for count, severe in ((1, None), (9, None), (10, False), (12, False), (13, True), (UNLIMITED_DOWNLOADS, True)):
            warning = rate_warning(count, 5000, SIGNED_IN)
            self.assertEqual(warning and warning[0], severe, count)

    def test_guests_get_less(self):
        self.assertIsNone(rate_warning(1, 5000, {}))
        severe, text = rate_warning(2, 5000, {})
        self.assertTrue(severe)
        self.assertIn("300 songs an hour without signing in, which is around 1 at once", text)

    def test_a_short_queue_is_fine_at_any_speed(self):
        self.assertIsNone(rate_warning(50, 200, {}))
        self.assertIsNone(rate_warning(50, 0, {}))


class TestSongsAtOnce(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("config.save_config")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = dict(DEFAULT_CONFIG, **SIGNED_IN)
        self.view = DownloadsView(self.config, DownloadQueue())
        self.view.show()
        self.addCleanup(self.view.close)

    def test_going_past_the_highest_number_is_no_limit(self):
        spin = self.view.parallel_spin
        spin.setValue(100)
        self.assertEqual((spin.text(), parallel_downloads(self.config)), ("100", 100))
        spin.stepUp()
        self.assertEqual((spin.text(), self.config["parallel_downloads"]), ("∞", 0))
        self.assertEqual(parallel_downloads(self.config), UNLIMITED_DOWNLOADS)
        self.assertTrue(validate_config(self.config)[0])
        self.view.hide()
        self.view.show()
        self.assertEqual(spin.text(), "∞")
        spin.stepDown()
        self.assertEqual(self.config["parallel_downloads"], 100)

    def test_warning_follows_the_number_and_the_sign_in(self):
        label = self.view.rate_label
        self.view.parallel_spin.setValue(20)
        self.assertFalse(label.isVisible(), "an empty queue needs no warning")
        self.view.queue.add_tracks([{"artist": "A", "track": str(n)} for n in range(3000)])
        self.assertIn("very likely", label.text())
        self.assertTrue(label.isVisible())
        self.view.parallel_spin.setValue(8)
        self.assertFalse(label.isVisible())
        self.view.use_config(dict(self.config, ytdlp_extra_args=""))
        self.assertTrue(label.isVisible())


class TestThemes(unittest.TestCase):
    def test_themes_have_the_same_parts_and_change_the_stylesheet(self):
        self.addCleanup(styles.apply_theme, app)
        self.assertEqual(set(styles.THEMES["spotify"]), set(styles.THEMES["harmoni"]))
        styles.apply_theme(app, "spotify")
        self.assertIn("#1ed760", app.styleSheet())
        self.assertEqual(styles.COLORS["on_accent"], "#000000")
        for theme in ("harmoni", None, "unknown"):
            styles.apply_theme(app, theme)
            self.assertNotIn("#1ed760", app.styleSheet())


class TestMatchingSettings(unittest.TestCase):
    def test_profile_is_saved_and_loose_shows_its_seconds(self):
        saved = {}
        with mock.patch("gui.views.settings_view.save_config", side_effect=saved.update), \
                mock.patch("gui.views.settings_view.load_config", side_effect=lambda: dict(saved)), \
                mock.patch("gui.views.settings_view.os.makedirs"):
            view = SettingsView(dict(DEFAULT_CONFIG))
            self.addCleanup(view.deleteLater)
            self.assertEqual(view.match_combo.currentText(), "Normal")
            self.assertIn("20 seconds", view.match_hint.text())
            self.assertTrue(view.loose_spin.isHidden())
            view.match_combo.setCurrentText("Loose")
            self.assertFalse(view.loose_spin.isHidden())
            view.loose_spin.setValue(90)
            view.theme_combo.setCurrentText("Spotify")
            view._save_settings()
        self.assertEqual((saved["match_profile"], saved["loose_match_seconds"]), ("loose", 90))
        self.assertEqual(view.match_combo.currentText(), "Loose")
        self.assertEqual((saved["theme"], view.theme_combo.currentText()), ("spotify", "Spotify"))


if __name__ == "__main__":
    unittest.main()
