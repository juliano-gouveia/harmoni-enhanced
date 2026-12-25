"""Line icons drawn in code, so they stay sharp at any size and need no image files or SVG module."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap

# Each icon is a list of shapes on a 24x24 grid: ("line", x, y, x, y, ...), ("shape", ...) for a closed line,
# ("circle", x, y, radius), ("box", x, y, width, height, corner) or ("arc", x, y, radius, start degrees, sweep)
_ICONS = {
    "home": [("line", 3, 11, 12, 3.5, 21, 11), ("line", 5.5, 9.5, 5.5, 20, 18.5, 20, 18.5, 9.5),
             ("line", 10, 20, 10, 14, 14, 14, 14, 20)],
    "music": [("line", 9, 17.5, 9, 5.5, 19.5, 3.5, 19.5, 15.5), ("circle", 6.5, 17.5, 2.5), ("circle", 17, 15.5, 2.5)],
    "video": [("box", 2.5, 5, 19, 14, 4), ("shape", 10, 9, 15, 12, 10, 15)],
    "download": [("line", 12, 3.5, 12, 15), ("line", 7, 10.5, 12, 15.5, 17, 10.5), ("line", 4, 20, 20, 20)],
    "settings": [("line", 3.5, 7, 13, 7), ("line", 19, 7, 20.5, 7), ("circle", 16, 7, 2.7),
                 ("line", 3.5, 17, 5, 17), ("line", 11, 17, 20.5, 17), ("circle", 8, 17, 2.7)],
    "folder": [("shape", 3, 19, 3, 5.5, 9.5, 5.5, 11.5, 8, 21, 8, 21, 19)],
    "file": [("line", 13.5, 3, 5.5, 3, 5.5, 21, 18.5, 21, 18.5, 8, 13.5, 3, 13.5, 8, 18.5, 8),
             ("line", 12, 18, 12, 12), ("line", 9.3, 14.5, 12, 11.8, 14.7, 14.5)],
    "retry": [("arc", 12, 12, 8, 50, 285), ("line", 17.6, 2.8, 17.6, 6.6, 13.8, 6.6)],
    "play": [("shape", 7, 4.5, 19, 12, 7, 19.5)],
    "pause": [("line", 8.5, 5, 8.5, 19), ("line", 15.5, 5, 15.5, 19)],
    "close": [("line", 6, 6, 18, 18), ("line", 18, 6, 6, 18)],
    "check": [("line", 5, 12.5, 10, 17.5, 19.5, 7)],
    "search": [("circle", 10.5, 10.5, 6.5), ("line", 15.5, 15.5, 20.5, 20.5)],
    "external": [("line", 13.5, 4, 20, 4, 20, 10.5), ("line", 20, 4, 11, 13),
                 ("line", 9, 5, 4, 5, 4, 20, 19, 20, 19, 15)],
    "trash": [("line", 4, 6.5, 20, 6.5), ("line", 9, 6.5, 9, 3.5, 15, 3.5, 15, 6.5),
              ("line", 6, 6.5, 7, 20.5, 17, 20.5, 18, 6.5)],
    "back": [("line", 11, 5, 4, 12, 11, 19), ("line", 4, 12, 20, 12)],
}


def paint_glyph(painter: QPainter, name: str, rect: QRectF, color: str, width: float = 1.8):
    """Draw an icon.

    @param painter: Painter to draw with.
    @param name: Icon name from _ICONS.
    @param rect: Square to fill.
    @param color: Line color.
    @param width: Line width on the 24x24 grid.
    """
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(rect.topLeft())
    painter.scale(rect.width() / 24, rect.height() / 24)
    painter.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    for kind, *n in _ICONS[name]:
        if kind in ("line", "shape"):
            path = QPainterPath(QPointF(n[0], n[1]))
            for x, y in zip(n[2::2], n[3::2]):
                path.lineTo(x, y)
            if kind == "shape":
                path.closeSubpath()
            painter.drawPath(path)
        elif kind == "circle":
            painter.drawEllipse(QPointF(n[0], n[1]), n[2], n[2])
        elif kind == "box":
            painter.drawRoundedRect(QRectF(*n[:4]), n[4], n[4])
        else:
            painter.drawArc(QRectF(n[0] - n[2], n[1] - n[2], n[2] * 2, n[2] * 2), n[3] * 16, n[4] * 16)
    painter.restore()


def glyph_pixmap(name: str, color: str, size: int = 18, gap: int = 0) -> QPixmap:
    """Return an icon as a pixmap that is sharp on the current screen.

    @param name: Icon name from _ICONS.
    @param color: Line color.
    @param size: Width and height in pixels.
    @param gap: Empty space to add on the right.
    """
    ratio = max(2.0, QGuiApplication.instance().devicePixelRatio())
    pixmap = QPixmap(round((size + gap) * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    paint_glyph(painter, name, QRectF(0, 0, size, size), color)
    painter.end()
    return pixmap


def glyph_icon(name: str, color: str, selected: str = None, disabled: str = None, size: int = 18, gap: int = 0) -> QIcon:
    """Return an icon for a button or list entry.

    @param name: Icon name from _ICONS.
    @param color: Normal color.
    @param selected: Color while its list entry is selected.
    @param disabled: Color while its button is disabled.
    @param size: Width and height in pixels.
    @param gap: Empty space to add on the right, to keep a button's text off its icon.
    """
    icon = QIcon(glyph_pixmap(name, color, size, gap))
    if selected:
        icon.addPixmap(glyph_pixmap(name, selected, size, gap), QIcon.Selected)
    if disabled:
        icon.addPixmap(glyph_pixmap(name, disabled, size, gap), QIcon.Disabled)
    return icon
