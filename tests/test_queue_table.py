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
from gui.views.downloads_view import FILE_MANAGER, DownloadsView
from gui.workers.download_queue import DownloadQueue, DownloadStatus
from utils.system import show_in_folder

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


class TestSongMenu(QueueTableCase):
    def _song(self, status: DownloadStatus, **fields):
        """Add a song with a status and return it."""
        item = self.queue.add_track("Artist", f"Song {status.value}", "Rap")
        self.queue.update_item_status(item.id, status, **fields)
        return item

    def _actions(self, item) -> dict:
        """Return the menu entries of a song by text."""
        self.menu = self.view._song_menu(item)
        return {a.text(): a for a in self.menu.actions() if a.text()}

    def test_entries_fit_the_status(self):
        always = ["Copy Artist and Title", "Remove from Queue"]
        for status, first in ((DownloadStatus.COMPLETED, ["Play", FILE_MANAGER]), (DownloadStatus.PENDING, []),
                              (DownloadStatus.FAILED, ["Retry", "Choose Video"]), (DownloadStatus.CANCELLED, ["Retry"])):
            self.assertEqual(list(self._actions(self._song(status))), first + always)
        self.assertEqual(list(self._actions(self._song(DownloadStatus.DOWNLOADING))), always[:1])

    def test_show_in_explorer_gets_the_file_or_says_it_is_gone(self):
        with mock.patch("gui.views.downloads_view.show_in_folder") as show, \
                mock.patch("gui.views.downloads_view.notify") as notify:
            self._actions(self._song(DownloadStatus.COMPLETED, file_path=__file__))[FILE_MANAGER].trigger()
            show.assert_called_once_with(__file__)
            self._actions(self._song(DownloadStatus.COMPLETED, file_path="gone.mp3"))[FILE_MANAGER].trigger()
            show.assert_called_once()
        self.assertIn("moved or deleted", notify.call_args[0][0])

    def test_retry_and_remove(self):
        failed, other = self._song(DownloadStatus.FAILED), self._song(DownloadStatus.PENDING)
        self._actions(failed)["Retry"].trigger()
        self.assertEqual(failed.status, DownloadStatus.PENDING)
        remove = self._actions(other)["Remove from Queue"]
        other.status = DownloadStatus.DOWNLOADING
        remove.trigger()
        self.assertIn(other, self.queue.items)
        other.status = DownloadStatus.PENDING
        remove.trigger()
        self.assertEqual(self.queue.items, [failed])

    def test_right_click_opens_the_menu_of_that_row(self):
        self._song(DownloadStatus.PENDING)
        item = self._song(DownloadStatus.COMPLETED)
        table = self.view.table
        spot = table.visualItemRect(table.item(1, 2)).center()
        with mock.patch.object(self.view, "_song_menu") as menu:
            table.customContextMenuRequested.emit(spot)
            menu.assert_called_once_with(item)
            table.customContextMenuRequested.emit(QPoint(5, 600))
            menu.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "Explorer")
    def test_explorer_command_quotes_only_the_path(self):
        with mock.patch("utils.system.subprocess.Popen") as popen:
            show_in_folder("C:\\My Music\\A, B - C & D.mp3")
        self.assertEqual(popen.call_args[0][0], 'explorer /select,"C:\\My Music\\A, B - C & D.mp3"')


class TestResizableColumns(QueueTableCase):
    def _drag(self, column: int, by: int):
        """Drag the right border of a column with the mouse."""
        header = self.view.table.horizontalHeader()
        x = header.sectionViewportPosition(column) + header.sectionSize(column) - 1
        y = header.height() // 2
        _mouse(header.viewport(), QPoint(x, y), QPoint(x + by, y))

    def _widths(self) -> list[int]:
        return [self.view.table.columnWidth(c) for c in range(1, 6)]

    def _assert_full(self):
        """Check that the columns use exactly the width of the table."""
        self.assertEqual(sum(self._widths()), self.view.table.viewport().width())

    def test_columns_fill_the_table_at_first(self):
        self._assert_full()

    def test_dragging_trades_width_with_the_column_to_the_right(self):
        for column in range(1, 4):
            before = self._widths()
            self._drag(column, -30)
            before[column - 1] -= 30
            before[column] += 30
            self.assertEqual(self._widths(), before)

    def test_dragging_far_stops_when_the_columns_to_the_right_are_small(self):
        self._drag(1, 5000)
        self.assertEqual(self._widths()[1:], [60, 60, 60, 132])
        self._assert_full()
        self._drag(1, 5 - self._widths()[0])
        self.assertEqual(self._widths()[0], 60)
        self._assert_full()

    def test_moving_back_during_a_drag_restores_the_other_columns(self):
        header = self.view.table.horizontalHeader()
        before = self._widths()
        y, x = header.height() // 2, header.sectionViewportPosition(1) + before[0] - 1
        for kind, at, held in ((QEvent.MouseMove, x, Qt.NoButton), (QEvent.MouseButtonPress, x, Qt.LeftButton),
                               (QEvent.MouseMove, x + 250, Qt.LeftButton), (QEvent.MouseMove, x, Qt.LeftButton)):
            button = Qt.LeftButton if kind == QEvent.MouseButtonPress else Qt.NoButton
            QApplication.sendEvent(header.viewport(), QMouseEvent(
                kind, QPointF(at, y), QPointF(header.viewport().mapToGlobal(QPoint(at, y))), button, held,
                Qt.NoModifier))
        self.assertEqual(self._widths(), before)

    def test_columns_follow_the_window(self):
        self._drag(1, -100)
        before = self._widths()
        for width in (1400, 700, 1900, 1000):
            self.view.resize(width, 700)
            app.processEvents()
            self._assert_full()
        self.assertEqual(self._widths(), before)

    def test_widths_saved_with_a_gap_fill_the_table(self):
        self.view = self._view({"queue_column_widths": [2259, 219, 546, 120, 95, 60]})
        self._assert_full()
        self.assertEqual(self._widths()[4], 132)

    def test_the_resize_arrows_do_not_stay_on_inside_the_window(self):
        from config import DEFAULT_CONFIG
        from gui import main_window
        with mock.patch.object(main_window.AppUpdateCheckWorker, "start"):
            window = main_window.MainWindow(dict(DEFAULT_CONFIG))
        window.setCursor(Qt.SizeHorCursor)  # what moving over the border does
        for inside in (window.downloads_view, window.sidebar, window.title_bar, window.statusBar()):
            self.assertEqual(inside.cursor().shape(), Qt.ArrowCursor)

    def test_widths_are_saved_and_restored(self):
        self._drag(1, -50)
        self._drag(3, 30)
        self._assert_full()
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
