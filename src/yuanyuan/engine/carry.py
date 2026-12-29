"""Mouth-anchored tennis ball for the dressed, unscaled cream-curl sprites."""
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRadialGradient

from . import rig
from .decor import draw_ball


def carry_frame(pm: QPixmap, state: str, index: int) -> QPixmap:
    """Keep the muzzle in front of the ball and the collar behind it."""
    grips = rig.active.GRIPS.get(state, ())
    if pm.width() != 484 or pm.height() != 380 or not 0 <= index < len(grips):
        return pm
    x, y, tilt, forward = grips[index]
    result = pm.copy()
    p = QPainter(result)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(x, y)
        p.rotate(tilt)
        if rig.active is rig.almond_rig:
            p.scale(.55, .55)
        # The clipping edge follows the two lobes of the muzzle when facing
        # forward, or the near cheek and underside of the nose in profile.
        lip = QPainterPath(QPointF(-55, -30))
        if forward == 10:
            lip.lineTo(-55, 20)
            lip.cubicTo(-21, 22, -18, 1, -10, -8)
            lip.cubicTo(4, -7, 15, -13, 16, -25)
        else:
            lip.cubicTo(-28, -30, -24, -2, 0, -12)
            lip.cubicTo(24, -2, 28, -30, 55, -30)
        lip.lineTo(60, -30)
        lip.lineTo(60, 88)
        lip.lineTo(-55, 88)
        lip.closeSubpath()
        p.setClipPath(lip)
        p.save()
        p.translate(forward, 24)
        p.scale(2.8, 2.8)
        p.translate(-214, -76)
        draw_ball(p)
        p.restore()
        shade = QRadialGradient(QPointF(-3, -15), 35)
        shade.setColorAt(0, QColor(83, 35, 13, 146))
        shade.setColorAt(1, QColor(83, 35, 13, 0))
        ball = QPainterPath()
        ball.addEllipse(QPointF(forward, 24), 44.8, 44.8)
        p.fillPath(ball, shade)
    finally:
        p.end()
    return result
