"""Columns that the user resizes by dragging, as in a spreadsheet."""

from typing import Optional

from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtWidgets import QHeaderView, QTableWidget

MIN_WIDTH = 60
SAVE_DELAY_MS = 500


class ResizableColumns(QObject):
    """Lets the user drag every column border. One column takes up the change when the window is resized."""

    changed = Signal(list)  # table width followed by the column widths, for a later start

    def __init__(self, table: QTableWidget, widths: dict[int, int], flexible: int, saved: Optional[list] = None):
        """Make the columns resizable.

        @param table: The table.
        @param widths: Starting width of each visible column.
        @param flexible: Column that grows and shrinks with the window.
        @param saved: Widths from an earlier changed signal.
        """
        super().__init__(table)
        self._table = table
        self._columns = list(widths)
        self._flexible = flexible
        self._setting = False
        values = list(widths.values())
        self._table_width = sum(values)
        if self._is_valid(saved):
            self._table_width, values = saved[0], saved[1:]
        self._flexible_width = values[self._columns.index(flexible)]

        header = table.horizontalHeader()
        header.setMinimumSectionSize(MIN_WIDTH)
        header.setStretchLastSection(False)
        self._setting = True
        for column, width in zip(self._columns, values):
            header.setSectionResizeMode(column, QHeaderView.Interactive)
            table.setColumnWidth(column, width)
        self._setting = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DELAY_MS)
        self._save_timer.timeout.connect(lambda: self.changed.emit(self.widths()))
        header.sectionResized.connect(self._on_section_resized)
        table.viewport().installEventFilter(self)

    def _is_valid(self, saved) -> bool:
        """Return whether saved widths fit this table.

        @param saved: Value read from the config.
        """
        return (isinstance(saved, list) and len(saved) == len(self._columns) + 1
                and all(type(w) is int and MIN_WIDTH <= w <= 10000 for w in saved))

    def widths(self) -> list[int]:
        """Return the table width followed by the column widths."""
        return [self._table_width, *(self._flexible_width if c == self._flexible else self._table.columnWidth(c)
                                     for c in self._columns)]

    def _on_section_resized(self, column: int, _old: int, new: int):
        """Remember a width the user dragged.

        @param column: The resized column.
        @param _old: Width before.
        @param new: Width now.
        """
        if self._setting:
            return
        if column == self._flexible:
            self._flexible_width = new
        self._save_timer.start()

    def eventFilter(self, watched, event):
        """Give a change of the table's width to the flexible column.

        @param watched: The table's viewport.
        @param event: The Qt event.
        """
        if event.type() == QEvent.Resize and event.size().width() != self._table_width:
            self._flexible_width += event.size().width() - self._table_width
            self._table_width = event.size().width()
            self._setting = True
            self._table.setColumnWidth(self._flexible, max(MIN_WIDTH * 3, self._flexible_width))
            self._setting = False
        return False
