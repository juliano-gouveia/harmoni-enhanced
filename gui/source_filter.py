"""Dropdown for choosing which sources the download queue shows."""

from collections import Counter
from typing import Iterable, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem, QVBoxLayout
)

from gui.styles import CHEVRON_ICON, COLORS

NO_SOURCE = "No source"
POPUP_WIDTH = 380
ROW_HEIGHT = 34
MAX_VISIBLE_ROWS = 12
_COUNT_ROLE = Qt.UserRole + 1


class _SourceDelegate(QStyledItemDelegate):
    """Draws a source as its checkbox, its name and, on the right, how many songs it has."""

    def sizeHint(self, option, index):
        """Return the row size.

        @param option: Style option of the row.
        @param index: Model index of the row.
        """
        return QSize(0, ROW_HEIGHT)

    def paint(self, painter, option, index):
        """Draw one source.

        @param painter: Painter to draw with.
        @param option: Style option of the row.
        @param index: Model index of the row.
        """
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        name, option.text = option.text, ""
        style = option.widget.style() if option.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)
        left = style.subElementRect(QStyle.SE_ItemViewItemCheckIndicator, option, option.widget).right() + 10
        count = f"{index.data(_COUNT_ROLE):,}"
        metrics = option.fontMetrics
        right = option.rect.right() - 12
        name_width = right - metrics.horizontalAdvance(count) - 14 - left
        rect = QRect(left, option.rect.top(), right - left, option.rect.height())
        painter.save()
        painter.setFont(option.font)
        painter.setPen(QColor(COLORS["text"]))
        painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, metrics.elidedText(name, Qt.ElideRight, name_width))
        painter.setPen(QColor(COLORS["text_muted"]))
        painter.drawText(rect, Qt.AlignRight | Qt.AlignVCenter, count)
        painter.restore()


class SourceFilter(QPushButton):
    """Button that opens a checklist of sources. A source that is new to the queue starts out visible."""

    changed = Signal()

    def __init__(self, parent=None):
        """Create the dropdown.

        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setObjectName("dropdown")
        self._chevron = QIcon(CHEVRON_ICON)
        self._counts = Counter()
        self._hidden = set()

        self.popup = QFrame(self, Qt.Popup | Qt.FramelessWindowHint)
        self.popup.setObjectName("dropdownPopup")
        # Otherwise the click that closes the list also opens it again
        self.popup.setAttribute(Qt.WA_NoMouseReplay)
        layout = QVBoxLayout(self.popup)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.show_all_btn = QPushButton("Show all")
        self.show_all_btn.clicked.connect(lambda: self._set_hidden(set()))
        self.hide_all_btn = QPushButton("Hide all")
        self.hide_all_btn.clicked.connect(lambda: self._set_hidden(set(self._counts)))
        for button in (self.show_all_btn, self.hide_all_btn):
            button.setObjectName("tableBtn")
            button.setFixedHeight(32)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.list = QListWidget()
        self.list.setItemDelegate(_SourceDelegate(self.list))
        self.list.setSelectionMode(QListWidget.NoSelection)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.itemClicked.connect(self._on_item_clicked)
        layout.addWidget(self.list)

        self.clicked.connect(self._open)
        self._update_label()

    def paintEvent(self, event):
        """Draw the button with an arrow at its right end, like the other dropdowns.

        @param event: The Qt paint event.
        """
        super().paintEvent(event)
        painter = QPainter(self)
        self._chevron.paint(painter, QRect(self.width() - 22, (self.height() - 12) // 2, 12, 12))
        painter.end()

    def shows(self, source: Optional[str]) -> bool:
        """Return whether songs of a source are visible.

        @param source: Source name, empty for songs without one.
        """
        return (source or NO_SOURCE) not in self._hidden

    def set_sources(self, sources: Iterable[Optional[str]]):
        """Count the songs of every source.

        @param sources: The source of each song in the queue.
        """
        self._counts = Counter(source or NO_SOURCE for source in sources)
        # A source that left the queue is visible when it is added again
        self._hidden &= self._counts.keys()
        self._update_label()
        if self.popup.isVisible():
            self._fill()

    def _set_hidden(self, hidden: set):
        """Hide exactly these sources.

        @param hidden: Names of the sources to hide.
        """
        self._hidden = hidden
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setCheckState(Qt.Unchecked if item.text() in hidden else Qt.Checked)
        self._update_label()
        self.changed.emit()

    def _on_item_clicked(self, item: QListWidgetItem):
        """Show or hide the clicked source.

        @param item: The clicked row.
        """
        self._set_hidden(self._hidden ^ {item.text()})

    def _update_label(self):
        """Say on the button how many sources are visible."""
        total, visible = len(self._counts), len(self._counts) - len(self._hidden)
        self.setText(f"{visible} of {total} sources" if self._hidden else "All sources")
        self.setToolTip("Choose which sources the queue shows. Hidden songs still download.")
        self.setEnabled(total > 0)

    def _fill(self):
        """List the sources by name."""
        self.list.clear()
        for name in sorted(self._counts, key=str.casefold):
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemIsEnabled)  # clicks anywhere on the row are handled here
            item.setCheckState(Qt.Unchecked if name in self._hidden else Qt.Checked)
            item.setData(_COUNT_ROLE, self._counts[name])
            item.setToolTip(name)
            self.list.addItem(item)
        rows = min(self.list.count(), MAX_VISIBLE_ROWS)
        self.list.setFixedHeight(rows * ROW_HEIGHT + 2 * self.list.frameWidth() + 12)

    def _open(self):
        """Open the checklist below the button, inside the screen."""
        self._fill()
        self.popup.setFixedWidth(POPUP_WIDTH)
        self.popup.adjustSize()
        place = self.mapToGlobal(QPoint(0, self.height() + 4))
        area = self.screen().availableGeometry()
        place.setX(max(area.left(), min(place.x(), area.right() - self.popup.width())))
        if place.y() + self.popup.height() > area.bottom():
            place.setY(max(area.top(), self.mapToGlobal(QPoint(0, 0)).y() - self.popup.height() - 4))
        self.popup.move(place)
        self.popup.show()
