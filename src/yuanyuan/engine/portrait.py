"""Subtle secondary motion for the silk rig, in its native 484 × 380 coordinates."""
from functools import lru_cache
from math import cos, isfinite, sin, tau

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient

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


@lru_cache(maxsize=8)
def _head_mask(width, height):
    # Let the ears clear the shoulders, while blending the collar higher up.
    mask = _mask(width, height, ((0, 218), (0, 248))).copy()
    collar = _mask(width, height, ((0, 218), (0, 177)),
                   ((194, 0), (172, 0)), ((303, 0), (325, 0)))
    p = QPainter(mask)
    p.setCompositionMode(_MODE.CompositionMode_DestinationOut)
    p.drawImage(0, 0, collar)
    p.end()
    return mask


def _layers(width, height, sleeping, tilt):
    def mask(*ramps):
        return _mask(width, height, *ramps)

    if sleeping:
        # Diagonal seam from crown to the tucked foreleg.
        head = mask(((231, 218), (177, 188)))
        left = mask(((207, 0), (267, 0)), ((0, 269), (0, 202)))
        right = mask(((424, 0), (378, 0)), ((0, 264), (0, 210)))
    else:
        head = _head_mask(width, height)
        left = mask(((159, 0), (206, 0)), ((0, 157+tilt), (0, 89+tilt)))
        right = mask(((344, 0), (296, 0)), ((0, 157-tilt), (0, 89-tilt)))
    return mask(((0, 253 if sleeping else 265), (0, 321))), head, left, right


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


# Original catchlights in each open-eyed drawing. Never add light to closed lids.
_OPEN = ((220, 117), (278, 111))
_HALF = ((220, 123), (277, 118))
_TILT = ((215, 125), (272, 108)), ((217, 127), (271, 103))
_LIGHTS = {
    "idle": (_OPEN, _HALF, None, ((217, 118), (277, 114)), *_TILT,
             ((221, 119), (275, 111)), ((228, 118), (284, 111))),
    "pet": (None, _HALF, None, None, *_TILT, _OPEN),
}
_CHEEKS = (((205, 143), (303, 130)), ((201, 143), (296, 135)),
           ((201, 146), (296, 137)), ((207, 122), (301, 101)),
           ((201, 146), (296, 124)), ((207, 151), (294, 117)),
           ((201, 141), (296, 132)))


def _expression(source, state, index, lift, stroke):
    """Keep painted highlights and warmth attached to the moving face."""
    lights = _LIGHTS[state][index]
    warmth = .7 + .3*lift if state == "pet" else abs(stroke)
    if not lights and not warmth:
        return
    p = QPainter(source)
    p.setCompositionMode(_MODE.CompositionMode_SourceAtop)
    p.scale(source.width()/484, source.height()/380)
    if lights:
        light = QRadialGradient(0, 0, 4)
        light.setColorAt(0, QColor(255, 250, 235, round(145+90*lift)))
        light.setColorAt(1, QColor(255, 250, 235, 0))
        for x, y in lights:
            p.save()
            p.translate(x, y)
            p.fillRect(-4, -4, 8, 8, light)
            p.restore()
    if warmth:
        cheeks = _CHEEKS[index] if state == "pet" or index in (4, 5) else _CHEEKS[2]
        for side, (x, y) in zip((-1, 1), cheeks):
            blush = QRadialGradient(0, 0, 23)
            blush.setColorAt(0, QColor(240, 96, 81, round(warmth*(65+25*side*stroke))))
            blush.setColorAt(1, QColor(240, 96, 81, 0))
            p.save()
            p.translate(x, y)
            p.scale(1, .55)
            p.fillRect(-23, -23, 46, 46, blush)
            p.restore()
    p.end()


def paint_portrait(painter: QPainter, pm: QPixmap, state: str, index: int, t: float,
                   stroke: float = 0.) -> bool:
    """Draw a pre-dressed silk frame relative to its bottom centre. Stroke is signed in unmirrored coordinates."""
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
    stroke = 0. if sleeping or not isfinite(stroke) else max(-1., min(1., stroke))
    nuzzle = sin(tau*t/1.65) if state == 'pet' else 0.

    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)
    if not sleeping:
        _expression(source, state, index, lift, stroke)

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
        # Shift weight through the shoulders, keeping the paws planted.
        chest = draw(249, 308, 0, 0, .95*stroke+.20*nuzzle,
                     1+.035*breath, 1+.029*breath-.012*abs(stroke))
        x, y = 251, 144
        dx = 1.45*sway + .8*nuzzle + 6.5*stroke
        dy = -3.1*lift + 1.25*nuzzle + 3*abs(stroke)
        roll = 1.05*sway + .85*nuzzle + 4*stroke
        roots = ((178, 111+tilt), (316, 111-tilt))

    # The muzzle moves rigidly. Only the ear tips swing relative to the skull.
    pose = x, y, dx, dy, roll
    face = draw(*pose)
    for side, ear, (u, v) in zip((-1, 1), (left, right), roots):
        lag = sin(phase-.72+side*.17)
        drop = (.5+.5*lag) * (.65 if sleeping else 1.8)
        swing = side*lag*(.55 if sleeping else 1.45) - .55*nuzzle - 2*stroke
        tip = draw(u, v, 0, 0, swing, 1, 1+drop/105, pose)
        _blend(face, tip, ear)
    _blend(chest, face, head)
    frame = QImage(source)
    _blend(frame, chest, body)
    frame.setDevicePixelRatio(pm.devicePixelRatio())
    size = pm.deviceIndependentSize()
    painter.drawImage(QPointF(-size.width()/2, -size.height()), frame)
    return True
