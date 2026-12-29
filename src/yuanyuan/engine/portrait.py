"""Subtle secondary motion for the silk rig, in its native 484 × 380 coordinates."""
from functools import lru_cache
from math import cos, isfinite, sin, tau

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient

from . import rig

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
def _head_mask(width, height, expressive, styled):
    # Let the ears clear the shoulders, while blending the collar higher up.
    seam = (204, 220) if styled else (218, 248)
    mask = _mask(width, height, ((0, seam[0]), (0, seam[1]))).copy()
    # Extra lean can otherwise duplicate the edge of a shirt under the ears.
    collar = (_mask(width, height, ((0, 191), (0, 174)),
                    ((166, 0), (143, 0)), ((332, 0), (352, 0))) if expressive else
              _mask(width, height, ((0, 218), (0, 177)),
                    ((194, 0), (172, 0)), ((303, 0), (325, 0))))
    p = QPainter(mask)
    p.setCompositionMode(_MODE.CompositionMode_DestinationOut)
    p.drawImage(0, 0, collar)
    p.end()
    return mask


def _layers(width, height, sleeping, tilt, expressive, styled):
    def mask(*ramps):
        return _mask(width, height, *ramps)

    if sleeping:
        # Diagonal seam from crown to the tucked foreleg.
        head = mask(((231, 218), (177, 188)))
        left = mask(((207, 0), (267, 0)), ((0, 269), (0, 202)))
        right = mask(((424, 0), (378, 0)), ((0, 264), (0, 210)))
    else:
        head = _head_mask(width, height, expressive, styled)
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
           None, ((207, 122), (301, 101)),
           ((201, 146), (296, 124)), ((207, 151), (294, 117)),
           ((201, 141), (296, 132)))


def _eyes(source, lights, expression, style, strength):
    """Reshape the original iris and lids together, feathering into the fur."""
    sx, sy = {"quiet": (1., .72), "joy": (1.03, .84), "curious": (1.12, 1.14),
              "": (1., 1.)}[expression]
    if style == "pet":
        sy -= .18*strength
    elif style == "play_ball":
        sx += .08*strength
        sy += .12*strength
    elif style == "shake":
        sx -= .08*strength
        sy += .04*strength
    w, h = source.width()/484, source.height()/380
    radius = 27
    patch = QImage(round(2*radius*w), round(2*radius*h), source.format())
    edge = QRadialGradient(0, 0, radius)
    edge.setColorAt(.59, QColor(0, 0, 0))
    edge.setColorAt(1, QColor(0, 0, 0, 0))
    for side, (x, y) in zip((-1, 1), lights):
        # Highlights sit just above and to the inside of each eye.
        cx, cy = (x + 3*side)*w, (y + 6)*h
        rx, ry = radius*w/sx, radius*h/sy
        patch.fill(0)
        p = QPainter(patch)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(patch.rect()), source, QRectF(cx-rx, cy-ry, 2*rx, 2*ry))
        p.setCompositionMode(_MODE.CompositionMode_DestinationIn)
        p.translate(patch.width()/2, patch.height()/2)
        p.scale(patch.width()/(2*radius), patch.height()/(2*radius))
        p.fillRect(-radius, -radius, 2*radius, 2*radius, edge)
        p.end()
        p = QPainter(source)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QPointF(cx-patch.width()/2, cy-patch.height()/2), patch)
        p.end()


def _expression(source, state, index, lift, stroke, expression, style="", strength=0.):
    """Keep painted highlights and warmth attached to the moving face."""
    lights = _LIGHTS[state][index]
    warmth = .7 + .3*lift if state == "pet" else abs(stroke)
    if expression == "joy":
        warmth = max(warmth, 1.15 + .15*lift)
    if strength:
        warmth += {"pet": 1.05, "play_ball": .55, "shake": .25}[style]*strength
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
        cheeks = (_CHEEKS[index] if state == "pet" or index in (4, 5) else None) or rig.active.CHEEK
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
    if lights and (expression or strength) and source.width() >= 20:
        _eyes(source, lights, expression, style, strength)


def paint_portrait(painter: QPainter, pm: QPixmap, state: str, index: int, t: float,
                   stroke: float = 0., expression: str = "",
                   style: str = "", strength: float = 0.) -> bool:
    """Draw a pre-dressed silk frame relative to its bottom centre. Stroke is signed in unmirrored coordinates."""
    count = {"idle": 8, "pet": 7, "sleep": 1}.get(state, 0)
    if (not isinstance(index, int) or not 0 <= index < count
            or pm.isNull() or not painter.isActive()
            or not isfinite(t) or abs(pm.width()/pm.height() - 484/380) > .03):
        return False
    sleeping = state == 'sleep'
    if sleeping or expression not in ("quiet", "joy", "curious"):
        expression = ""
    if sleeping or style not in ("pet", "play_ball", "shake") or not isfinite(strength):
        strength = 0.
    strength = max(0., min(1., strength))
    if expression == "quiet":
        strength *= .4
    tilt = {4: 9, 5: 18}.get(index, 0)
    body, head, left, right = _layers(pm.width(), pm.height(), sleeping, tilt,
                                      bool(expression or strength), bool(strength))
    phase = tau*t/(4.6 if sleeping else 3.35)
    breath = .5 - .5*cos(phase)
    lift = .5 - .5*cos(phase-.32)
    sway = sin(phase*.5-.45)
    stroke = 0. if sleeping or not isfinite(stroke) else max(-1., min(1., stroke))
    nuzzle = sin(tau*t/1.65) if state == 'pet' else 0.

    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)
    if not sleeping:
        _expression(source, state, index, lift, stroke, expression, style, strength)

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

    ear_angle = ear_drop = 0.
    if sleeping:
        chest = draw(151, 310, 0, 0, 0, 1+.019*breath, 1+.045*breath)
        x, y, dx, dy, roll = 338, 294, .35*sway, -1.25*lift, .28*sway
        roots = ((234, 226), (388, 226))
    else:
        # Shift weight through the shoulders, keeping the paws planted.
        x, y = 251, 144
        dx = 1.45*sway + .8*nuzzle + 6.5*stroke
        dy = -3.1*lift + 1.25*nuzzle + 3*abs(stroke)
        roll = 1.05*sway + .85*nuzzle + 4*stroke
        shoulder = .95*stroke + .20*nuzzle
        rise = .029*breath - .012*abs(stroke)
        if expression == "quiet":
            dy += 6 + lift
            rise -= .023
            ear_angle, ear_drop = -2., 4.
        elif expression == "joy":
            bounce = .5 - .5*cos(phase*2)
            # The upturned chin drawing has less room above its beret.
            limit = -2.5 + 3*abs(stroke) if state == "pet" and index == 3 else -5.
            dy = max(limit, dy - 2 - 2.5*bounce)
            rise += .019 + .015*bounce
            ear_angle, ear_drop = 4 + 3*bounce, -3.
        elif expression == "curious":
            # The hand takes precedence when leaning into a stroke.
            lean = (1 - abs(stroke)) * (1 - tilt/36)
            roll -= 6*lean
            dx -= 4*lean
            shoulder -= 2*lean
            rise += .018
            ear_angle, ear_drop = 2., -5.
        if strength:
            # Keep the clock independent of the changing preference weight.
            # A stroke always wins over a spontaneous sideways lean.
            lean = strength * (1-abs(stroke)) * (1-tilt/36)
            if style == "pet":
                rub = sin(phase-.5)
                dx += lean*(4 + 3*rub)
                roll += lean*(4 + 2*rub)
                dy += strength*(3 + rub)
                shoulder += lean*(1.6 + .6*rub)
                rise -= .013*strength
                ear_angle -= 3*strength
                ear_drop += 4*strength
            elif style == "play_ball":
                hop = (.5 + .5*sin(2*phase))**2
                dy -= strength*(2 + 4*hop)
                roll += lean*2*sin(2*phase-.6)
                rise += strength*(.016 + .017*hop)
                ear_angle += strength*(3 + 2*hop)*(1-ear_angle/8)
                ear_drop -= 3*strength
            else:  # Hold one shoulder forward, then nod.
                nod = (.5 - .5*cos(.75*phase))**3
                dx -= 3*lean
                roll -= 3*lean
                dy += strength*(5*nod - 1)
                shoulder -= 2*lean
                rise += strength*(.019 - .01*nod)
                ear_angle -= strength*(2 + 2*nod)
                ear_drop -= 2*strength
            if state == "pet" and index == 3:
                dy = max(-1.5 + 3*abs(stroke), dy)
            else:
                dy = max(-5., dy)
        chest = draw(249, 308, 0, 0, shoulder, 1+.035*breath, 1+rise)
        roots = ((178, 111+tilt), (316, 111-tilt))

    # The muzzle moves rigidly. Only the ear tips swing relative to the skull.
    pose = x, y, dx, dy, roll
    face = draw(*pose)
    for side, ear, (u, v) in zip((-1, 1), (left, right), roots):
        lag = sin(phase-.72+side*.17)
        drop = (.5+.5*lag) * (.65 if sleeping else 1.8)
        swing = side*lag*(.55 if sleeping else 1.45) - .55*nuzzle - 2*stroke
        tip = draw(u, v, 0, 0, swing-side*ear_angle, 1, 1+(drop+ear_drop)/105, pose)
        _blend(face, tip, ear)
    _blend(chest, face, head)
    frame = QImage(source)
    _blend(frame, chest, body)
    frame.setDevicePixelRatio(pm.devicePixelRatio())
    size = pm.deviceIndependentSize()
    painter.drawImage(QPointF(-size.width()/2, -size.height()), frame)
    return True


def glance_pose(frames, amount, pitch=0., ears=0.):
    """Turn the muzzle inside a forward-facing collar and a fixed crown.

    The source atlas contains rightward views. Reflect only the face area
    about the resting nose, never the bow, clothing, paws or ear outlines.
    """
    t = min(1., abs(amount))
    index = round(t*3)
    if not (t or pitch or ears):
        return frames[0]
    base = frames[0].toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    base.setDevicePixelRatio(1)
    w, h = base.width(), base.height()
    face = frames[index].toImage()
    face.setDevicePixelRatio(1)
    posed = QImage(w, h, base.format())
    posed.fill(0)
    p = QPainter(posed)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(w/484, h/380)
    side = 1 if amount >= 0 or not index else -1
    p.translate(254, 141)
    p.scale(side, 1)
    # Align the nose between the three discrete eye directions.
    x = 17*(t*3-index) if index else 29*amount
    p.drawImage(QRectF(-254+x, -141+6*pitch, 484, 380), face)
    p.end()
    left, right = (180, 336) if side == 1 else (162, 307)
    _blend(base, posed, _mask(w, h, ((0, 102), (0, 92)), ((0, 177), (0, 195)),
                              ((left+21, 0), (left, 0)), ((right-14, 0), (right+17, 0))))
    # Outer ears follow the turn with less travel than the eyes. The lower
    # tips compress slightly where the curls meet the shoulder.
    for direction, x in ((-1, 174), (1, 317)):
        ear = QImage(w, h, base.format())
        ear.fill(0)
        p = QPainter(ear)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(w/484, h/380)
        p.translate(x, 106)
        # Let the curls settle after the muzzle, including during a reversal.
        p.rotate(-4.7*ears + 1.4*direction*pitch)
        p.scale(1, 1-.037*ears*direction+.026*pitch)
        p.drawImage(QRectF(-x, -106, 484, 380), base)
        p.end()
        # Shade the outer folds on the receding ear, and rake a narrow
        # highlight over the nearer curls without adding opaque pixels.
        light = QPainter(ear)
        light.scale(w/484, h/380)
        light.setCompositionMode(_MODE.CompositionMode_SourceAtop)
        color = QColor(255, 238, 201) if direction != side else QColor(105, 62, 28)
        glow = QRadialGradient(x+16*direction, 153, 39)
        glow.setColorAt(0, QColor(color.red(), color.green(), color.blue(), round(29*t)))
        color.setAlpha(0)
        glow.setColorAt(1, color)
        light.fillRect(0, 0, 484, 215, glow)
        light.end()
        _blend(base, ear, _mask(w, h, ((x-14*direction, 0), (x-37*direction, 0)),
                                 ((0, 128), (0, 99)), ((0, 176), (0, 191))))
    base.setDevicePixelRatio(frames[0].devicePixelRatio())
    return QPixmap.fromImage(base)
