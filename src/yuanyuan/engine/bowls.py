"""Ceramic bowls shared by the desktop, wardrobe and silk meal sprites."""
from math import sin, tau

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def _glaze(*colors):
    gradient = QLinearGradient(-22, 0, 22, 0)
    for stop, color in zip((0, .18, .37, .8, 1), colors):
        gradient.setColorAt(stop, QColor(color))
    return gradient


def _empty_interior(p, water, surface):
    # The back wall sits in shadow. The near lip reflects the cream glaze.
    wall = QLinearGradient(0, -23, 0, -16)
    wall.setColorAt(0, QColor("#516f83" if water else "#a76143"))
    wall.setColorAt(.48, QColor("#cbdcde" if water else "#f0d5b7"))
    wall.setColorAt(1, QColor("#fffdf3"))
    p.fillPath(surface, wall)
    p.setBrush(QColor("#fdfbf1"))
    p.drawEllipse(QPointF(0, -18.25), 11.8, 1.9)
    if water:
        for x, y, r in ((-9, -19, 1.4), (-6.2, -18.5, .7), (12, -20.4, .85)):
            p.setBrush(QColor("#5398b7"))
            p.drawEllipse(QPointF(x, y), r, .72*r)
            p.setBrush(QColor("#d4ffff"))
            p.drawEllipse(QPointF(x-.22*r, y-.19*r), .6*r, .35*r)
    else:
        for x, y, r in ((-7, -18, .65), (7, -18.8, 1.1), (9.5, -19.6, .57)):
            p.setBrush(QColor("#b86932"))
            p.drawEllipse(QPointF(x, y), r, .75*r)
            p.setBrush(QColor("#f7b970"))
            p.drawEllipse(QPointF(x-.2*r, y-.23*r), .68*r, .35*r)


def _contents(p, water, phase, full):
    surface = QPainterPath()
    surface.addEllipse(QPointF(0, -19.5), 16.7, 3.55)
    p.setClipPath(surface, Qt.ClipOperation.IntersectClip)
    if not full:
        _empty_interior(p, water, surface)
        return
    if water:
        blue = QLinearGradient(0, -23, 0, -16)
        blue.setColorAt(0, QColor("#27759c"))
        blue.setColorAt(.5, QColor("#54bde4"))
        blue.setColorAt(1, QColor("#b5f5fc"))
        p.fillPath(surface, blue)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#cfffffff"), .55))
        wave = sin(tau * phase)
        p.drawEllipse(QPointF(1, -19.7), 6 + wave, 1.35 + .25 * wave)
        p.drawEllipse(QPointF(1, -19.7), 11 - wave, 2.55 - .18 * wave)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#edffff"))
        p.drawEllipse(QPointF(-12, -19.6 + .45 * wave), 2, .48)
        return

    p.fillPath(surface, QColor("#743818"))
    biscuits = ("#de9243", "#bd6933", "#f2b961", "#c77a3b")
    for row, count in enumerate((8, 9, 8)):
        for i in range(count):
            x = (i - (count - 1) / 2) * 3.75
            y = -21.8 + row * 2.35 + .3 * sin(i * 4 + row)
            p.setPen(QPen(QColor("#8c4824"), .34))
            p.setBrush(QColor(biscuits[(i + row) % 4]))
            p.drawEllipse(QPointF(x, y), 2.05, 1.55)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#aaffdc94"))
            p.drawEllipse(QPointF(x - .6, y - .65), .85, .36)


def draw_bowl(p: QPainter, kind: str, phase: float = 0.0, full: bool = True):
    """Draw a 44-unit bowl with its bottom centre at the current origin."""
    water = kind == "water"
    edge, shade, mid, light, pearl = (
        ("#497993", "#5996ad", "#90cada", "#c7eced", "#efffff") if water else
        ("#ae6146", "#d77855", "#f5a07c", "#ffd5ad", "#fff9dd")
    )
    p.save()
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(edge))
        p.drawEllipse(QPointF(0, -4.95), 22, 4.95)
        body = QPainterPath(QPointF(-18.65, -19.8))
        body.lineTo(-21.9, -5.7)
        body.cubicTo(-23, .65, 23, .65, 21.9, -5.7)
        body.lineTo(18.65, -19.8)
        body.closeSubpath()
        p.setBrush(_glaze(shade, light, mid, shade, light))
        p.drawPath(body)
        p.setBrush(_glaze(mid, pearl, light, light, pearl))
        p.drawEllipse(QPointF(0, -19.55), 18.7, 4.65)
        p.setBrush(QColor(pearl))
        for x, y in ((-3, -10), (-1.1, -11.7), (1.1, -11.7), (3, -10)):
            p.drawEllipse(QPointF(x, y), .9, 1.1)
        p.drawEllipse(QPointF(0, -8), 2.45, 1.85)
        _contents(p, water, phase, full)
    finally:
        p.restore()


def meal_frame(pm: QPixmap, kind: str, phase: float = 0.0, full: bool = True) -> QPixmap:
    """Replace the baked-in bowl on either silk eat pose after dressing."""
    if (pm.width(), pm.height()) != (484, 380) or kind not in ("food", "water"):
        return pm
    # The tongue occupies this pixel only in the raised pose.
    raised = pm.toImage().pixelColor(255, 302).red() > 180
    result = pm.copy()
    p = QPainter(result)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        mask = QPainterPath(QPointF(175, 296))
        if raised:
            mask.lineTo(242, 296)
            mask.cubicTo(244, 307, 268, 308, 269, 296)
        else:
            mask.lineTo(204, 306)
            mask.cubicTo(229, 310, 242, 309, 255, 313)
            mask.cubicTo(269, 309, 287, 310, 300, 306)
        mask.lineTo(325, 296)
        mask.lineTo(325, 380)
        mask.lineTo(175, 380)
        mask.closeSubpath()
        p.setClipPath(mask)
        p.translate(249.5, 375)
        p.scale(3.1, 3.1)
        draw_bowl(p, kind, phase, full)
    finally:
        p.end()
    return result
