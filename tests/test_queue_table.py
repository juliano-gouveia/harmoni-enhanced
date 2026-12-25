"""Tests for the source dropdown and the resizable columns of the download queue."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from gui.source_filter import NO_SOURCE
from gui.views.downloads_view import DownloadsView
from gui.workers.download_queue import DownloadQueue

app = QApplication.instance() or QApplication(sys.argv)


def _mouse(widget, start: QPoint, end: QPoint):
    """Press the left button at start, move to end and let go.

    @param widget: Widget that gets the events.
    @param start: Where the button goes down.
    @param end: Where it comes up.
    """
    for kind, point, button, held in (
        (QEvent.MouseMove, start, Qt.NoButton, Qt.NoButton),
        (QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton),
        (QEvent.MouseMove, end, Qt.NoButton, Qt.LeftButton),
        (QEvent.MouseButtonRelease, end, Qt.LeftButton, Qt.NoButton),
    ):
        place = QPointF(point)
        QApplication.sendEvent(
            widget, QMouseEvent(kind, place, QPointF(widget.mapToGlobal(point)), button, held, Qt.NoModifier))


class QueueTableCase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("config.save_config")
        self.save_config = patcher.start()
        self.addCleanup(patcher.stop)
        self.queue = DownloadQueue()
        self.view = self._view({})

    def _view(self, config: dict) -> DownloadsView:
        """Return a shown Downloads page."""
        view = DownloadsView(config, self.queue)
        view.resize(1000, 700)
        view.show()
        app.processEvents()
        self.addCleanup(view.close)
        return view

    def _visible(self) -> list[str]:
        """Return the titles of the rows that are not hidden."""
        table = self.view.table
        return [table.item(r, 1).text() for r in range(table.rowCount()) if not table.isRowHidden(r)]


class TestSourceFilter(QueueTableCase):
    def setUp(self):
        super().setUp()
        for track, source in (("1", "Rap"), ("2", "Pop"), ("3", "Rap"), ("4", None)):
            self.queue.add_track("A", track, source)
        self.filter = self.view.source_filter

    def _rows(self) -> dict:
        """Open the dropdown and return its rows by source name."""
        self.filter.click()
        rows = [self.filter.list.item(r) for r in range(self.filter.list.count())]
        return {row.text(): row for row in rows}

    def test_lists_every_source_with_its_number_of_songs(self):
        counts = {name: row.data(Qt.UserRole + 1) for name, row in self._rows().items()}
        self.assertEqual(counts, {"Rap": 2, "Pop": 1, NO_SOURCE: 1})
        self.assertEqual(self.filter.text(), "All sources")

    def test_a_click_hides_and_shows_a_source(self):
        row = self._rows()["Rap"]
        spot = self.filter.list.visualItemRect(row)
        for point, visible in ((spot.center(), ["2", "4"]), (QPoint(16, spot.center().y()), ["1", "2", "3", "4"])):
            _mouse(self.filter.list.viewport(), point, point)
            self.assertEqual(self._visible(), visible)

    def test_hide_all_then_pick_one(self):
        rows = self._rows()
        self.filter.hide_all_btn.click()
        self.assertEqual(self._visible(), [])
        self.filter.list.itemClicked.emit(rows["Pop"])
        self.assertEqual(self._visible(), ["2"])
        self.assertEqual(self.filter.text(), "1 of 3 sources")
        self.filter.show_all_btn.click()
        self.assertEqual(len(self._visible()), 4)

    def test_works_together_with_the_search(self):
        self.filter.list.itemClicked.emit(self._rows()["Pop"])
        self.view.text_filter.setText("3")
        self.assertEqual(self._visible(), ["3"])

    def test_new_and_removed_songs_update_the_sources(self):
        self.filter.list.itemClicked.emit(self._rows()["Rap"])
        self.queue.add_track("A", "5", "Rap")
        self.queue.add_track("A", "6", "Jazz")
        self.assertEqual(self._visible(), ["2", "4", "6"])
        self.assertEqual(self.filter.text(), "3 of 4 sources")
        with mock.patch("gui.views.downloads_view.QMessageBox.question",
                        return_value=QMessageBox.Yes):
            self.view._clear_all()
        self.assertFalse(self.filter.isEnabled())
        self.queue.add_track("A", "7", "Rap")
        self.assertEqual(self._visible(), ["7"])


class TestResizableColumns(QueueTableCase):
    def _drag(self, column: int, by: int):
        """Drag the right border of a column with the mouse."""
        header = self.view.table.horizontalHeader()
        x = header.sectionViewportPosition(column) + header.sectionSize(column) - 1
        y = header.height() // 2
        _mouse(header.viewport(), QPoint(x, y), QPoint(x + by, y))

    def _widths(self) -> list[int]:
        return [self.view.table.columnWidth(c) for c in range(1, 6)]

    def test_columns_fill_the_table_at_first(self):
        self.assertEqual(sum(self._widths()), self.view.table.viewport().width())

    def test_dragging_changes_only_that_column(self):
        before = self._widths()
        for index, column in enumerate(range(1, 5)):
            self._drag(column, 20)
            before[index] += 20
            self.assertEqual(self._widths(), before)

    def test_the_song_column_takes_a_window_resize(self):
        self._drag(2, 40)
        before, table = self._widths(), self.view.table.viewport().width()
        self.view.resize(1400, 700)
        app.processEvents()
        grown = self.view.table.viewport().width() - table
        self.assertGreater(grown, 0)
        self.assertEqual(self._widths(), [before[0] + grown, *before[1:]])
        self.view.resize(1000, 700)
        app.processEvents()
        self.assertEqual(self._widths(), before)

    def test_widths_are_saved_and_restored(self):
        self._drag(1, -50)
        self._drag(3, 30)
        widths = self._widths()
        self.view.columns._save_timer.timeout.emit()
        config = self.save_config.call_args[0][0]
        from config import CONFIG_SCHEMA
        self.assertIn("queue_column_widths", CONFIG_SCHEMA)
        self.view = self._view(dict(config))
        self.assertEqual(self._widths(), widths)

    def test_bad_saved_widths_are_ignored(self):
        expected = self._widths()
        for bad in ([1, 2], ["a"] * 6, [0] * 6, None, [True] * 6):
            self.view = self._view({"queue_column_widths": bad})
            self.assertEqual(self._widths(), expected)


if __name__ == "__main__":
    unittest.main()
