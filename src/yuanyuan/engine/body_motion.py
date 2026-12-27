"""Secondary movement anchored to the silk artwork's shoulder, tail and lifted paw."""
from math import sin, cos, tau

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QImage, QPainter

from .portrait import _blend, _mask


def chase_progress(elapsed):
    """Trapezoidal velocity, with rounded acceleration and a soft catch."""
    u = max(0., min(1., (elapsed - .31) / 1.38))
    ramp = .18

    def start(fraction):
        x = fraction / ramp
        return ramp * (x**3 - .5*x**4) / (1-ramp)

    if u < ramp:
        return start(u)
    if u > 1-ramp:
        return 1-start(1-u)
    return (u-ramp/2)/(1-ramp)


def paint_body(painter, pm, pose, phase):
    """Composite the dressed sprite above the contact line, before mirroring."""
    if pose not in ("walk", "run", "shake", "play", "bow") or pm.isNull():
        return False
    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)
    frame = QImage(source)
    w, h = source.width(), source.height()

    def joint(x, y, angle, lift, *ramps):
        part = QImage(source.size(), source.format())
        part.fill(0)
        p = QPainter(part)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(w/484, h/380)
        p.translate(x, y+lift)
        p.rotate(angle)
        p.scale(484/w, 380/h)
        p.drawImage(QPointF(-x*w/484, -y*h/380), source)
        p.end()
        _blend(frame, part, _mask(w, h, *ramps))

    a = phase*tau
    if pose in ("walk", "run"):
        running = pose == "run"
        beat = a if running else a*2
        # The near ear trails the shoulder. Keep mouth and carried ball together.
        joint(283, 211, 1.55*sin(beat-.45), -2.6*cos(beat),
              ((0, 156), (0, 255)), ((245, 0), (155, 0)))
        joint(127, 204, (5 if running else 8)*sin(a-.85), -2*sin(beat),
              ((90, 0), (149, 0)), ((0, 157), (0, 220)))
    elif pose == "bow":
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
