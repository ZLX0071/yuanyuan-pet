"""Mouth-anchored tennis ball for the dressed, unscaled cream-curl sprites."""
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRadialGradient

from .decor import draw_ball


# Lip centre, muzzle tilt in degrees and horizontal offset towards the snout.
# The last few idle frames tilt the whole head, including the grip.
_IDLE = (
    (255, 170, -4, 0), (258, 169, -5, 0), (257, 170, -4, 0),
    (254, 172, -1, 0), (262, 171, -12, 0), (275, 166, -25, 0),
    (258, 170, -4, 0), (264, 171, 7, 0),
)
_GRIPS = {
    "idle": _IDLE,
    "rise": (_IDLE[0], (288, 168, -6, 2), (307, 176, -16, 4),
             (380, 179, 0, 10), (403, 184, 0, 10)),
    "walk": ((410, 192, 0, 10),) * 12,
    "run": (
        (426, 191, 0, 10), (423, 212, 0, 10), (419, 217, 0, 10),
        (415, 218, 0, 10), (420, 227, 0, 10), (416, 214, 0, 10),
        (412, 208, 0, 10), (413, 199, 0, 10), (417, 190, 0, 10),
        (418, 189, 0, 10), (418, 183, 0, 10), (420, 177, 0, 10),
    ),
}


def carry_frame(pm: QPixmap, state: str, index: int) -> QPixmap:
    """Keep the muzzle in front of the ball and the collar behind it."""
    grips = _GRIPS.get(state, ())
    if pm.width() != 484 or pm.height() != 380 or not 0 <= index < len(grips):
        return pm
    x, y, tilt, forward = grips[index]
    result = pm.copy()
    p = QPainter(result)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(x, y)
        p.rotate(tilt)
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
