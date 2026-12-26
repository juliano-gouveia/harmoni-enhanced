"""Custom painted widgets shared by the views."""

import math
import threading
from collections import OrderedDict
from typing import Optional

from PySide6.QtCore import QObject, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QValidator
from PySide6.QtWidgets import (
    QApplication, QListWidget, QProgressBar, QPushButton, QSpinBox, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget
)

from gui.resources.glyphs import glyph_icon, paint_glyph
from gui.styles import COLORS

FILE_ROLE = Qt.UserRole + 1  # path of a finished song, on its track cell

COVER_SIZE = 40
_COVER_PIXELS = COVER_SIZE * 2
_MAX_COVERS = 400
_MAX_WAITING = 40


def icon_button(text: str, icon: str, kind: str = "") -> QPushButton:
    """Return a button with an icon in the color of its text.

    @param text: Button label.
    @param icon: Icon name from gui.resources.glyphs.
    @param kind: Style name such as "secondary" or "danger". Empty for the main button.
    """
    color = {"": COLORS["on_accent"], "danger": COLORS["error"]}.get(kind, COLORS["text"])
    button = QPushButton(text)
    button.setObjectName(kind)
    button.setIcon(glyph_icon(icon, color, disabled=COLORS["text_disabled"], size=16, gap=5))
    button.setIconSize(QSize(21, 16))
    button.setCursor(Qt.PointingHandCursor)
    return button


def _wave_height(index: int) -> float:
    """Return the height of one bar of the sound wave, from 0 to 1, always the same for the same bar.

    @param index: Position of the bar.
    """
    wave = math.sin(index * 0.31) * math.sin(index * 0.083 + 1) + 0.45 * math.sin(index * 1.27 + 0.6)
    return 0.22 + 0.78 * min(1.0, abs(wave))


class WaveProgress(QProgressBar):
    """A progress bar drawn as a sound wave that fills with color."""

    BAR, GAP = 3, 3

    def __init__(self, parent=None):
        """Create the bar.

        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setTextVisible(False)
        self.setFixedHeight(48)

    def paintEvent(self, event):
        """Draw the wave.

        @param event: The Qt paint event.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        span = max(1, self.maximum() - self.minimum())
        filled = self.width() * (self.value() - self.minimum()) / span
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0, QColor(COLORS["accent"]))
        gradient.setColorAt(1, QColor(COLORS["accent_bright"]))
        middle = self.height() / 2
        for index, x in enumerate(range(0, self.width() - self.BAR + 1, self.BAR + self.GAP)):
            height = max(self.BAR, _wave_height(index) * self.height())
            painter.setBrush(gradient if x < filled else QColor(COLORS["track"]))
            painter.drawRoundedRect(QRectF(x, middle - height / 2, self.BAR, height), 1.5, 1.5)


def _paint_hint(view, icon: str, text: str):
    """Draw an icon and a line of text in the middle of an empty list.

    @param view: List or table to draw on.
    @param icon: Icon name from gui.resources.glyphs.
    @param text: What to do to fill it.
    """
    area = view.viewport().rect()
    painter = QPainter(view.viewport())
    middle = area.center()
    paint_glyph(painter, icon, QRectF(middle.x() - 16, middle.y() - 42, 32, 32), COLORS["text_disabled"], 1.4)
    painter.setPen(QColor(COLORS["text_muted"]))
    painter.drawText(QRect(16, middle.y() + 4, area.width() - 32, 60), Qt.AlignHCenter | Qt.TextWordWrap, text)
    painter.end()


class HintTable(QTableWidget):
    """A table that says how to fill it while it is empty."""

    def __init__(self, icon: str, text: str, parent=None):
        """Create the table.

        @param icon: Icon name from gui.resources.glyphs.
        @param text: Text shown while there are no rows.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._hint = (icon, text)

    def paintEvent(self, event):
        """Draw the rows, or the hint.

        @param event: The Qt paint event.
        """
        super().paintEvent(event)
        if self.rowCount() == 0:
            _paint_hint(self, *self._hint)


class HintList(QListWidget):
    """A list that says how to fill it while it is empty."""

    def __init__(self, icon: str, text: str, parent=None):
        """Create the list.

        @param icon: Icon name from gui.resources.glyphs.
        @param text: Text shown while there are no entries.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._hint = (icon, text)

    def paintEvent(self, event):
        """Draw the entries, or the hint.

        @param event: The Qt paint event.
        """
        super().paintEvent(event)
        if self.count() == 0:
            _paint_hint(self, *self._hint)


def read_cover(path: str) -> Optional[bytes]:
    """Return the picture stored in an audio file, or None.

    @param path: Audio file to read.
    """
    from mutagen import File

    try:
        audio = File(path)
        if audio is None:
            return None
        if getattr(audio, "pictures", None):
            return audio.pictures[0].data
        for key, value in (audio.tags or {}).items():
            if key.startswith("APIC"):
                return value.data
            if key == "covr" and value:
                return bytes(value[0])
    except Exception:
        pass  # a cover is decoration, so an unreadable file just has none
    return None


class CountSpinBox(QSpinBox):
    """A number box whose step after the highest number means no limit."""

    NO_LIMIT = "∞"

    def __init__(self, highest: int, parent=None):
        """Create the box.

        @param highest: Highest number before no limit.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setRange(1, highest + 1)

    def textFromValue(self, value):
        """Return the text for a value.

        @param value: Value of the box.
        """
        return self.NO_LIMIT if value == self.maximum() else str(value)

    def valueFromText(self, text):
        """Return the value for a text.

        @param text: Text of the box.
        """
        return self.maximum() if text == self.NO_LIMIT else super().valueFromText(text)

    def validate(self, text, position):
        """Accept the no limit sign next to numbers.

        @param text: Text typed so far.
        @param position: Cursor position.
        """
        if text == self.NO_LIMIT:
            return QValidator.State.Acceptable, text, position
        return super().validate(text, position)

    def count(self) -> int:
        """Return the number, or 0 for no limit."""
        return 0 if self.value() == self.maximum() else self.value()

    def set_count(self, count: int):
        """Show a number. Anything above the highest number is no limit.

        @param count: Number to show.
        """
        self.setValue(min(count, self.maximum()))


class CoverLoader(QObject):
    """Reads album covers from finished songs on a background thread, newest request first."""

    _loaded = Signal(str, QImage)
    changed = Signal()

    def __init__(self, parent=None):
        """Create the loader. Its thread starts with the first request.

        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._covers: OrderedDict[str, Optional[QPixmap]] = OrderedDict()
        self._waiting: list[str] = []
        self._reading: Optional[str] = None
        self._wake = threading.Condition()
        self._thread: Optional[threading.Thread] = None
        self._loaded.connect(self._store)

    def get(self, path: str) -> Optional[QPixmap]:
        """Return a song's cover, or None while it is loading or when it has none.

        @param path: Finished audio file.
        """
        if path in self._covers:
            self._covers.move_to_end(path)
            return self._covers[path]
        with self._wake:
            if path not in self._waiting and path != self._reading:
                self._waiting.append(path)
                # Rows scrolled past are asked for again when they come back
                del self._waiting[:-_MAX_WAITING]
                self._wake.notify()
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return None

    def _run(self):
        """Read covers until the app closes."""
        while True:
            with self._wake:
                while not self._waiting:
                    self._wake.wait()
                path = self._reading = self._waiting.pop()
            image = QImage()
            data = read_cover(path)
            if data and image.loadFromData(data):
                image = image.scaled(
                    _COVER_PIXELS, _COVER_PIXELS, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                )
            try:
                self._loaded.emit(path, image)
            except RuntimeError:
                return  # the window is gone

    def _store(self, path: str, image: QImage):
        """Keep a cover that was read.

        @param path: Audio file it belongs to.
        @param image: The cover, or a null image when there is none.
        """
        self._covers[path] = None if image.isNull() else QPixmap.fromImage(image)
        with self._wake:
            if self._reading == path:
                self._reading = None
        while len(self._covers) > _MAX_COVERS:
            self._covers.popitem(last=False)
        self.changed.emit()


def _paint_cell(option: QStyleOptionViewItem, painter: QPainter):
    """Draw a cell's background and selection without its text.

    @param option: Style option of the cell.
    @param painter: Painter to draw with.
    """
    option.text = ""
    style = option.widget.style() if option.widget else QApplication.style()
    style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)


class SongDelegate(QStyledItemDelegate):
    """Draws a song as its cover with the title above the artist, which it reads from the first column."""

    def __init__(self, covers: CoverLoader, parent=None):
        """Create the delegate.

        @param covers: Loader for the covers.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.covers = covers

    def sizeHint(self, option, index):
        """Return the size that fits the cover and both lines, for a double click on the column border.

        @param option: Style option of the cell.
        @param index: Model index of the cell.
        """
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        font = QFont(option.font)
        font.setWeight(QFont.DemiBold)
        artist = index.sibling(index.row(), 0).data() or ""
        text = max(QFontMetrics(font).horizontalAdvance(index.data() or ""), option.fontMetrics.horizontalAdvance(artist))
        return QSize(COVER_SIZE + 36 + text, COVER_SIZE + 20)

    def paint(self, painter, option, index):
        """Draw one song.

        @param painter: Painter to draw with.
        @param option: Style option of the cell.
        @param index: Model index of the cell.
        """
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        _paint_cell(option, painter)
        rect = option.rect
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        cover_rect = QRect(rect.left() + 12, rect.center().y() - COVER_SIZE // 2 + 1, COVER_SIZE, COVER_SIZE)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(cover_rect), 6, 6)
        path = index.data(FILE_ROLE)
        cover = self.covers.get(path) if path else None
        if cover:
            painter.setClipPath(shape)
            side = min(cover.width(), cover.height())
            source = QRect((cover.width() - side) // 2, (cover.height() - side) // 2, side, side)
            painter.drawPixmap(cover_rect, cover, source)
            painter.setClipping(False)
        else:
            painter.fillPath(shape, QColor(COLORS["border"]))
            paint_glyph(painter, "music", QRectF(cover_rect).adjusted(11, 11, -11, -11), COLORS["text_muted"])

        left = cover_rect.right() + 13
        width = rect.right() - left - 8
        font = QFont(option.font)
        font.setWeight(QFont.DemiBold)
        for text, color, top, row_font in (
            (index.data(), COLORS["text"], cover_rect.top(), font),
            (index.sibling(index.row(), 0).data(), COLORS["text_secondary"], cover_rect.top() + 20, option.font),
        ):
            painter.setFont(row_font)
            painter.setPen(QColor(color))
            line = painter.fontMetrics().elidedText(text or "", Qt.ElideRight, width)
            painter.drawText(QRect(left, top, width, 20), Qt.AlignLeft | Qt.AlignVCenter, line)
        painter.restore()


class StatusDelegate(QStyledItemDelegate):
    """Draws a status as a rounded label tinted with the cell's text color."""

    def paint(self, painter, option, index):
        """Draw one status.

        @param painter: Painter to draw with.
        @param option: Style option of the cell.
        @param index: Model index of the cell.
        """
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        _paint_cell(option, painter)
        color = index.data(Qt.ForegroundRole).color()
        text = index.data() or ""
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 20
        pill = QRectF(option.rect.left() + 8, option.rect.center().y() - 11, width, 24)
        tint = QColor(color)
        tint.setAlphaF(0.14)
        painter.setPen(Qt.NoPen)
        painter.setBrush(tint)
        painter.drawRoundedRect(pill, 12, 12)
        painter.setPen(color)
        painter.drawText(pill, Qt.AlignCenter, text)
        painter.restore()


class CenteredWidgetDelegate(QStyledItemDelegate):
    """Centers a cell's widget in its row, since the stylesheet's cell padding would squash it flat."""

    def __init__(self, height: int, parent=None):
        """Create the delegate.

        @param height: Height given to the widget.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._height = height

    def updateEditorGeometry(self, editor, option, index):
        """Place the widget in its cell.

        @param editor: The cell's widget.
        @param option: Style option holding the cell rectangle.
        @param index: Model index of the cell.
        """
        rect = option.rect
        editor.setGeometry(rect.left() + 8, rect.center().y() - self._height // 2 + 1, rect.width() - 16, self._height)
