"""Subtle secondary motion for the silk rig, in its native 484 × 380 coordinates."""
from functools import lru_cache
from math import cos, isfinite, sin, tau

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap

_MODE = QPainter.CompositionMode


def _fade(start, end):
    gradient = QLinearGradient(*start, *end)
    gradient.setColorAt(0, QColor(0, 0, 0, 255))
    gradient.setColorAt(1, QColor(0, 0, 0, 0))
    return gradient


@lru_cache(maxsize=32)
def _mask(width, height, *ramps):
    """Feather in destination space so moving layers never open translucent seams."""
    mask = QImage(width, height, QImage.Format.Format_Alpha8)
    mask.fill(255)
    p = QPainter(mask)
    p.scale(width/484, height/380)
    p.setCompositionMode(_MODE.CompositionMode_DestinationIn)
    for ramp in ramps:
        p.fillRect(0, 0, 484, 380, _fade(*ramp))
    p.end()
    return mask


def _layers(width, height, sleeping, tilt):
    def mask(*ramps):
        return _mask(width, height, *ramps)

    if sleeping:
        # Diagonal seam from crown to the tucked foreleg.
        head = ((231, 218), (177, 188))
        left = mask(((207, 0), (267, 0)), ((0, 269), (0, 202)))
        right = mask(((424, 0), (378, 0)), ((0, 264), (0, 210)))
    else:
        head = ((0, 177), (0, 246))
        left = mask(((159, 0), (206, 0)), ((0, 157+tilt), (0, 89+tilt)))
        right = mask(((344, 0), (296, 0)), ((0, 157-tilt), (0, 89-tilt)))
    return mask(((0, 253 if sleeping else 265), (0, 321))), mask(head), left, right


def _blend(base, top, mask):
    for target, mode in ((top, _MODE.CompositionMode_DestinationIn),
                         (base, _MODE.CompositionMode_DestinationOut)):
        p = QPainter(target)
        p.setCompositionMode(mode)
        p.drawImage(0, 0, mask)
        p.end()
    p = QPainter(base)
    p.setCompositionMode(_MODE.CompositionMode_Plus)
    p.drawImage(0, 0, top)
    p.end()


def paint_portrait(painter: QPainter, pm: QPixmap, state: str, index: int, t: float) -> bool:
    """Draw a pre-dressed silk frame relative to its bottom centre. Caller owns mirroring."""
    count = {"idle": 8, "pet": 7, "sleep": 1}.get(state, 0)
    if (not isinstance(index, int) or not 0 <= index < count
            or pm.isNull() or not painter.isActive()
            or not isfinite(t) or abs(pm.width()/pm.height() - 484/380) > .03):
        return False
    sleeping = state == 'sleep'
    tilt = {4: 9, 5: 18}.get(index, 0)
    body, head, left, right = _layers(pm.width(), pm.height(), sleeping, tilt)
    phase = tau*t/(4.6 if sleeping else 3.35)
    breath = .5 - .5*cos(phase)
    lift = .5 - .5*cos(phase-.32)
    sway = sin(phase*.5-.45)
    stroke = sin(tau*t/1.65) if state == 'pet' else 0.

    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)

    def draw(x, y, dx, dy, angle, sx=1., sy=1., parent=None):
        layer = QImage(source.size(), source.format())
        layer.fill(0)
        p = QPainter(layer)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(source.width()/484, source.height()/380)
        if parent:
            cx, cy, tx, ty, roll = parent
            p.translate(cx+tx, cy+ty)
            p.rotate(roll)
            p.translate(-cx, -cy)
        p.translate(x+dx, y+dy)
        p.rotate(angle)
        p.scale(sx*484/source.width(), sy*380/source.height())
        p.drawImage(QPointF(-x*source.width()/484, -y*source.height()/380), source)
        p.end()
        return layer

    if sleeping:
        chest = draw(151, 310, 0, 0, 0, 1+.019*breath, 1+.045*breath)
        x, y, dx, dy, roll = 338, 294, .35*sway, -1.25*lift, .28*sway
        roots = ((234, 226), (388, 226))
    else:
        chest = draw(249, 308, 0, 0, 0, 1+.035*breath, 1+.029*breath)
        x, y = 251, 144
        dx, dy = 1.45*sway + .8*stroke, -3.1*lift + 1.25*stroke
        roll = 1.05*sway + .85*stroke
        roots = ((178, 111+tilt), (316, 111-tilt))

    # The muzzle moves rigidly. Only the ear tips swing relative to the skull.
    pose = x, y, dx, dy, roll
    face = draw(*pose)
    for side, ear, (u, v) in zip((-1, 1), (left, right), roots):
        lag = sin(phase-.72+side*.17)
        drop = (.5+.5*lag) * (.65 if sleeping else 1.8)
        swing = side*lag*(.55 if sleeping else 1.45) - .55*stroke
        tip = draw(u, v, 0, 0, swing, 1, 1+drop/105, pose)
        _blend(face, tip, ear)
    _blend(chest, face, head)
    frame = QImage(source)
    _blend(frame, chest, body)
    frame.setDevicePixelRatio(pm.devicePixelRatio())
    size = pm.deviceIndependentSize()
    painter.drawImage(QPointF(-size.width()/2, -size.height()), frame)
    return True
