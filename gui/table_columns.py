"""Columns that the user resizes by dragging, and that always fill the table."""

from typing import Optional

from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtWidgets import QHeaderView, QTableWidget

MIN_WIDTH = 60
SAVE_DELAY_MS = 500


class ResizableColumns(QObject):
    """Lets the user drag the borders between columns. The columns to the right of a border make room for it.

    One column takes up the change when the window is resized.
    """

    changed = Signal(list)  # total width followed by the column widths, for a later start

    def __init__(self, table: QTableWidget, widths: dict[int, int], flexible: int, saved: Optional[list] = None):
        """Make the columns resizable.

        @param table: The table.
        @param widths: Starting width of each resizable column, in order. Visible columns left out keep their width.
        @param flexible: Column that grows and shrinks with the window.
        @param saved: Widths from an earlier changed signal.
        """
        super().__init__(table)
        self._table = table
        self._viewport = table.viewport()
        self._columns = list(widths)
        self._flexible = self._columns.index(flexible)
        self._chosen = saved[1:len(widths) + 1] if self._is_valid(saved) else list(widths.values())  # as the user left them
        self._drag_start = None  # widths when the mouse button went down
        self._setting = False

        header = table.horizontalHeader()
        header.setMinimumSectionSize(MIN_WIDTH)
        header.setStretchLastSection(False)
        for column in self._columns:
            header.setSectionResizeMode(column, QHeaderView.Interactive)
        # Nothing to the right of the last one can make room, so its border stays put
        header.setSectionResizeMode(self._columns[-1], QHeaderView.Fixed)
        self._apply(self._chosen)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DELAY_MS)
        self._save_timer.timeout.connect(lambda: self.changed.emit([sum(self._chosen), *self._chosen]))
        header.sectionResized.connect(self._on_section_resized)
        header.viewport().installEventFilter(self)
        self._viewport.installEventFilter(self)

    def _is_valid(self, saved) -> bool:
        """Return whether saved widths fit this table.

        @param saved: Value read from the config.
        """
        return (isinstance(saved, list) and len(saved) > len(self._columns)
                and all(type(w) is int and MIN_WIDTH <= w <= 10000 for w in saved))

    def _apply(self, widths: list[int]):
        """Set the column widths.

        @param widths: Width of each column.
        """
        self._setting = True
        for column, width in zip(self._columns, widths):
            self._table.setColumnWidth(column, width)
        self._setting = False

    def _fill(self):
        """Fit the widths the user chose to the current table width."""
        widths = list(self._chosen)
        others = sum(self._table.columnWidth(c) for c in range(self._table.columnCount())
                     if c not in self._columns and not self._table.isColumnHidden(c))
        spare = self._viewport.width() - others - sum(widths)
        # The flexible column goes first, and the others only shrink once it is at its smallest
        for index in [self._flexible, *(i for i in reversed(range(len(widths))) if i != self._flexible)]:
            width = max(MIN_WIDTH, widths[index] + spare)
            spare -= width - widths[index]
            widths[index] = width
            if spare >= 0:
                break
        self._apply(widths)

    def _on_section_resized(self, column: int, old: int, new: int):
        """Take the room for a dragged column from the columns to its right, the nearest one first.

        @param column: The resized column.
        @param old: Width before.
        @param new: Width now.
        """
        if self._setting:
            return
        index = self._columns.index(column)
        if self._drag_start is None:  # a double click on the border
            start = [self._table.columnWidth(c) for c in self._columns]
            start[index] = old
        else:
            start = self._drag_start
        widths = list(start)
        room = sum(w - MIN_WIDTH for w in widths[index + 1:])
        grow = min(new - widths[index], max(0, room))
        widths[index] += grow
        for right in range(index + 1, len(widths)):
            taken = min(grow, widths[right] - MIN_WIDTH)
            widths[right] -= taken
            grow -= taken
        self._chosen = widths
        self._apply(widths)
        self._save_timer.start()

    def eventFilter(self, watched, event):
        """Fit the columns to a new table width, and note the widths a drag starts from.

        @param watched: The viewport of the table or of its header.
        @param event: The Qt event.
        """
        if watched is self._viewport:
            if event.type() == QEvent.Resize:
                self._fill()
        elif event.type() == QEvent.MouseButtonPress:
            self._drag_start = [self._table.columnWidth(c) for c in self._columns]
        elif event.type() in (QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick):
            self._drag_start = None
        return False
