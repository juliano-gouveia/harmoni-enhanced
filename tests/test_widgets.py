"""Tests for the painted widgets, icons and theme."""

import os
import re
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QTableWidgetItem

from gui import widgets
from gui.resources import glyphs
from gui.styles import get_stylesheet


def _png(color: str) -> bytes:
    """Return a small one-color picture.

    @param color: Fill color.
    """
    image = QImage(20, 20, QImage.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QBuffer.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _wait(self, done):
        """Run the event loop until done() is true, for at most five seconds."""
        deadline = time.monotonic() + 5
        while not done() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)


class TestCovers(WidgetTest):
    def test_cover_loads_once_and_is_kept(self):
        loader = widgets.CoverLoader()
        with mock.patch.object(widgets, "read_cover", return_value=_png("#ff0000")) as read:
            self.assertIsNone(loader.get("a.mp3"))
            self._wait(lambda: loader.get("a.mp3") is not None)
            self.assertEqual(loader.get("a.mp3").toImage().pixelColor(5, 5), QColor("#ff0000"))
        read.assert_called_once()

    def test_song_without_a_cover_is_not_read_again(self):
        loader = widgets.CoverLoader()
        with mock.patch.object(widgets, "read_cover", return_value=None) as read:
            loader.get("a.mp3")
            self._wait(lambda: "a.mp3" in loader._covers)
            self.assertIsNone(loader.get("a.mp3"))
        read.assert_called_once()

    def test_unreadable_file_has_no_cover(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "broken.mp3")
            with open(path, "wb") as f:
                f.write(b"not audio")
            self.assertIsNone(widgets.read_cover(path))
        self.assertIsNone(widgets.read_cover(path))

    def test_song_row_shows_the_cover(self):
        table = widgets.HintTable("music", "Empty")
        table.resize(400, 200)
        table.setColumnCount(2)
        table.setRowCount(1)
        table.verticalHeader().setDefaultSectionSize(60)
        table.setItem(0, 0, QTableWidgetItem("Artist"))
        song = QTableWidgetItem("Song")
        song.setData(widgets.FILE_ROLE, "a.mp3")
        table.setItem(0, 1, song)
        table.setColumnHidden(0, True)
        table.setColumnWidth(1, 300)
        loader = widgets.CoverLoader()
        table.setItemDelegateForColumn(1, widgets.SongDelegate(loader, table))
        with mock.patch.object(widgets, "read_cover", return_value=_png("#ff0000")):
            table.viewport().grab()
            self._wait(lambda: loader.get("a.mp3") is not None)
            shot = table.viewport().grab().toImage()
        self.assertEqual(shot.pixelColor(12 + widgets.COVER_SIZE // 2, 30), QColor("#ff0000"))


class TestLook(WidgetTest):
    def test_wave_fills_from_the_left(self):
        wave = widgets.WaveProgress()
        wave.resize(300, 48)
        empty = wave.grab().toImage()
        wave.setValue(50)
        half = wave.grab().toImage()
        self.assertNotEqual(empty.pixelColor(1, 24), half.pixelColor(1, 24))
        self.assertEqual(empty.pixelColor(295, 24), half.pixelColor(295, 24))

    def test_every_icon_draws_something(self):
        for name in glyphs._ICONS:
            with self.subTest(icon=name):
                image = glyphs.glyph_pixmap(name, "#ffffff").toImage()
                self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(image.width())
                                    for y in range(image.height())))

    def test_stylesheet_images_exist(self):
        paths = re.findall(r'url\("([^"]+)"\)', get_stylesheet())
        self.assertGreaterEqual(len(paths), 3)
        for path in paths:
            self.assertTrue(os.path.isfile(path), path)


if __name__ == "__main__":
    unittest.main()
