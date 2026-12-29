"""Secondary movement anchored to the silk artwork's shoulder, tail and lifted paw."""
from math import sin, cos, tau

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage, QPainter, QRadialGradient

from . import rig
from .departure import launch
from .portrait import _blend, _mask


_CHASE_DELAY, _CHASE_TIME, _RAMP = .31, 1.38, .18


def chase_transfer(elapsed):
    """Signed acceleration of the chase, normalized to its peak.

    Front-load the launch, then rock back onto the haunches to brake.
    Cruising and stationary poses have no residual lean.
    """
    u = (elapsed - _CHASE_DELAY) / _CHASE_TIME
    x = min(u, 1-u) / _RAMP
    if not 0 < x < 1:
        return 0.
    return (1 if u < .5 else -1) * 4*x*(1-x)


def chase_progress(elapsed):
    """Trapezoidal velocity, with rounded acceleration and a soft catch."""
    u = max(0., min(1., (elapsed - _CHASE_DELAY) / _CHASE_TIME))
    ramp = _RAMP

    def start(fraction):
        x = fraction / ramp
        return ramp * (x**3 - .5*x**4) / (1-ramp)

    if u < ramp:
        return start(u)
    if u > 1-ramp:
        return 1-start(1-u)
    return (u-ramp/2)/(1-ramp)


def paint_body(painter, pm, pose, phase, contact_offset=0., departure=None, *, transfer=0.):
    """Composite the dressed sprite above the contact line, before mirroring."""
    if pose not in ("walk", "run", "shake", "play", "bow") or pm.isNull():
        return False
    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)
    frame = QImage(source)
    w, h = source.width(), source.height()

    def joint(x, y, angle, lift, *ramps, shift=0.):
        part = QImage(source.size(), source.format())
        part.fill(0)
        p = QPainter(part)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(w/484, h/380)
        p.translate(x+shift, y+lift)
        p.rotate(angle)
        p.scale(484/w, 380/h)
        p.drawImage(QPointF(-x*w/484, -y*h/380), source)
        p.end()
        _blend(frame, part, _mask(w, h, *ramps))

    a = phase*tau
    if pose in ("walk", "run"):
        running = pose == "run"
        beat = a if running else a*2
        # The near wrist loads first, then the haunch catches up. Transfer
        # the movement through the shirt and waist, tapering out above the
        # knees. The phase is travelled distance, so stationary paws hold.
        load = sin(a-.31)
        spring = cos(beat-.45)
        joint(265, 278, -1.35*load, 1.7*spring,
              ((0, 203), (0, 142)), ((0, 252), (0, 308)),
              ((245, 0), (156, 0)), ((326, 0), (382, 0)), shift=1.6*load)
        joint(122, 274, 1.7*load, -2.2*cos(beat-.84),
              ((0, 189), (0, 136)), ((0, 250), (0, 305)),
              ((143, 0), (228, 0)), shift=-2.8*load)
        # The near ear trails the shoulder. Keep mouth and carried ball together.
        joint(283, 211, 1.55*sin(beat-.45), -2.6*cos(beat),
              ((0, 156), (0, 255)), ((245, 0), (155, 0)), shift=-3.8*cos(beat))
        joint(127, 204, (5 if running else 8)*sin(a-.85), -2*sin(beat),
              ((90, 0), (149, 0)), ((0, 157), (0, 220)))
        # A small delayed swing in the ear tips leaves the eye, snout and
        # ball on the rigid head. Rake light along the original curls, with
        # a soft contact shadow under the ear, never outside the alpha matte.
        ear_y = 183 if running else 154
        lag = sin(beat-1.08)
        joint(260, ear_y-47, 3.8*lag, 1.4*lag,
              ((239, 0), (195, 0)), ((274, 0), (303, 0)),
              ((0, ear_y+6), (0, ear_y-44)), ((0, ear_y+42), (0, ear_y+76)))
        light = QPainter(frame)
        light.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        light.scale(w/484, h/380)
        for x, y, radius, color in (
            (241+5*lag, ear_y+54, 44, QColor(91, 54, 27, round(23+5*lag))),
            (261-6*lag, ear_y-11, 55, QColor(255, 248, 223, round(28+9*lag))),
            (109, 193+4*load, 49, QColor(255, 238, 205, round(21-7*load))),
        ):
            glow = QRadialGradient(x, y, radius)
            glow.setColorAt(0, color)
            color.setAlpha(0)
            glow.setColorAt(1, color)
            light.fillRect(0, 0, 484, 302, glow)
        light.end()
        # The contact correction belongs at the foot. Let the chest travel
        # over that support instead of lurching sideways at each plant.
        # Move the centre of mass relative to the planted paws. Use the
        # existing correction pass so a shoulder and its shirt travel together.
        if running:
            contact_offset -= 7*transfer
        if abs(contact_offset) > .1:
            spine = QImage(w, h, frame.format())
            spine.fill(0)
            p = QPainter(spine)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            # Sample the stripes only once. Cross-fading shifted copies of
            # a patterned shirt would split its edges and chest emblem.
            dx = -contact_offset*w/484
            waist, knee = round(244*h/380), round(317*h/380)
            upper = QRectF(0, 0, w, waist)
            p.drawImage(upper.translated(dx, 0), frame, upper)
            p.save()
            p.translate(dx, waist)
            p.shear(-dx/max(1, knee-waist), 0)
            band = QRectF(0, 0, w, knee-waist)
            p.drawImage(band, frame, band.translated(0, waist))
            p.restore()
            feet = QRectF(0, knee, w, h-knee)
            p.drawImage(feet, frame, feet)
            p.end()
            frame = spine
        if departure is not None:
            standing, progress = departure
            frame = launch(frame, standing, contact_offset, progress, running)
    elif pose == "bow":
        if rig.active is rig.almond_rig:
            joint(242, 197, 2.8*sin(a), 5*sin(a), ((0, 160), (0, 260)))
        else:
            joint(138, 174, 10*sin(a), 0, ((108, 0), (170, 0)), ((0, 122), (0, 184)))
    elif pose == "shake":
        joint(280, 252, 5*sin(a), -4*sin(a),
              ((310, 0), (267, 0)), ((0, 247), (0, 300)), ((0, 198), (0, 156)))
    else:
        joint(254, 202, 2.4*sin(a), -3*cos(a-.4), ((0, 190), (0, 264)))
    frame.setDevicePixelRatio(pm.devicePixelRatio())
    size = pm.deviceIndependentSize()
    painter.drawImage(QPointF(-size.width()/2, -size.height()), frame)
    return True
