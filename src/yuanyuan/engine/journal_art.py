"""Small transparent illustrations for the companionship diary."""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from .bowls import draw_bowl
from .decor import draw_ball


def _wash(y, height, light, shade):
    gradient = QLinearGradient(0, y, 0, y + height)
    gradient.setColorAt(0, QColor(light))
    gradient.setColorAt(1, QColor(shade))
    return gradient


def _ink(color, width=1.4):
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _dot(p, x, y, radius, color):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x, y), radius, radius)


def _paw(p, x, y, scale, color):
    p.save()
    p.translate(x, y)
    p.scale(scale, scale)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    for u, v, angle in ((-8, -3, -30), (-3, -7, -12), (3, -7, 12), (8, -3, 30)):
        p.save()
        p.translate(u, v)
        p.rotate(angle)
        p.drawEllipse(QRectF(-2.25, -3, 4.5, 6))
        p.restore()
    pad = QPainterPath(QPointF(-7, 4))
    pad.cubicTo(-1, -4, 1, -4, 7, 4)
    pad.cubicTo(10, 9, 5, 10, 0, 8)
    pad.cubicTo(-5, 10, -10, 9, -7, 4)
    p.drawPath(pad)
    p.restore()


def _heart(p):
    p.translate(24, 24)
    p.rotate(-9)
    shape = QPainterPath(QPointF(0, -10))
    shape.cubicTo(-11, -26, -36, -4, 0, 18)
    shape.cubicTo(36, -4, 11, -26, 0, -10)
    p.setPen(_ink("#bc5361"))
    p.setBrush(_wash(-16, 32, "#ffb5b8", "#e95d76"))
    p.drawPath(shape)
    p.setPen(_ink("#fff2da", 2.3))
    p.drawArc(QRectF(-15, -12, 12, 12), 106*16, 55*16)
    _paw(p, 0, 0, .88, "#fff6da")


def _shake(p):
    p.translate(24, 24)
    p.rotate(12)
    paw = QPainterPath(QPointF(-11, 16))
    paw.cubicTo(-12, 8, -20, 5, -19, -4)
    paw.cubicTo(-18, -10, -14, -12, -10, -9)
    paw.cubicTo(-12, -20, -2, -23, 0, -15)
    paw.cubicTo(3, -23, 12, -20, 11, -10)
    paw.cubicTo(16, -13, 21, -8, 18, 0)
    paw.cubicTo(16, 7, 11, 9, 10, 16)
    paw.cubicTo(5, 19, -6, 19, -11, 16)
    p.setPen(_ink("#b4774a"))
    p.setBrush(_wash(-18, 36, "#fff9e3", "#f2bf82"))
    p.drawPath(paw)
    _paw(p, 0, -1.3, 1.46, "#d47d6b")


def _book(p):
    p.translate(24, 24)
    p.rotate(-8)
    p.setPen(_ink("#41695b"))
    p.setBrush(QColor("#fff3cd"))
    p.drawRoundedRect(QRectF(-15, -17, 30, 36), 4, 4)
    p.setBrush(_wash(-19, 35, "#9ad5b0", "#489783"))
    p.drawRoundedRect(QRectF(-15, -19, 30, 35), 4, 4)
    p.drawLine(-10, -18, -10, 15)
    p.setPen(_ink("#a35943", 1))
    p.setBrush(QColor("#ff926f"))
    ribbon = QPainterPath(QPointF(4, -19))
    for x, y in ((4, -9), (7, -12), (10, -9), (10, -19)):
        ribbon.lineTo(x, y)
    p.drawPath(ribbon)
    _paw(p, 2, 3, .87, "#fff2cf")


def _focus(p):
    p.setPen(_ink("#bb5844"))
    p.setBrush(_wash(10, 31, "#ff9981", "#e15645"))
    p.drawRoundedRect(QRectF(6, 10, 36, 32), 15, 15)
    p.setPen(_ink("#48714c"))
    p.setBrush(QColor("#81af66"))
    leaves = QPainterPath(QPointF(24, 10))
    leaves.cubicTo(20, 5, 15, 4, 12, 6)
    leaves.cubicTo(15, 13, 20, 13, 24, 10)
    leaves.cubicTo(28, 13, 34, 12, 36, 6)
    leaves.cubicTo(32, 5, 27, 6, 24, 10)
    p.drawPath(leaves)
    p.drawLine(24, 10, 25, 5)
    _dot(p, 24, 26, 11.5, "#fff5d9")
    p.setPen(_ink("#72432d", 2.2))
    p.drawLine(24, 19, 24, 26)
    p.drawLine(24, 26, 30, 29)
    _dot(p, 24, 26, 2, "#d16a47")


def _care(p):
    for kind, x, y in (("water", 30, 26), ("food", 18, 39)):
        p.save()
        p.translate(x, y)
        p.scale(.68, .68)
        draw_bowl(p, kind)
        p.restore()


def _ball(p):
    p.translate(24, 24)
    p.scale(1.08, 1.08)
    p.translate(-214, -76)
    draw_ball(p)


_ART = {"pet": _heart, "shake": _shake, "play_ball": _ball, "care": _care,
        "focus": _focus, "book": _book}


def icon(kind: str, size: int = 44) -> QPixmap:
    """Return a 2x pixmap at the requested logical size, on the GUI thread."""
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size / 48, size / 48)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#20a15c2f"))
        p.drawEllipse(QRectF(8, 38, 32, 6))
        _ART.get(kind, _book)(p)
    finally:
        p.end()
    return pixmap
