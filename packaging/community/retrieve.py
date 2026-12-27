"""A single shoulder hinge for the final reach and the return with the ball."""
from math import pi, cos
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter, QPainterPath, QPixmap
from .stance import articulate


def bow(standing, head, t):
    t = .5 - .5*cos(pi*max(0., min(1., t)))
    if not t and head is standing:
        return standing
    w, h = standing.width(), standing.height()
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(w/484, h/380)

    def draw(pm):
        p.drawPixmap(QRectF(0, 0, 484, 380), pm, QRectF(0, 0, w, h))

    # Hold the dressed torso and all feet fixed in the side drawing.
    chest = QPainterPath()
    chest.moveTo(0, 0)
    chest.lineTo(183, 0)
    chest.lineTo(183, 140)
    chest.lineTo(235, 151)
    chest.cubicTo(243, 155, 255, 175, 346, 185)
    chest.lineTo(365, 380)
    chest.lineTo(0, 380)
    chest.closeSubpath()
    p.save()
    p.setClipPath(chest)
    draw(standing)
    p.restore()

    # Keep the entire ball inside the moving jaw layer; exclude the tail of the
    # donor. The farthest hat tip limits the reach of the shoulder.
    hair = QPainterPath()
    hair.moveTo(232, 0)
    hair.lineTo(484, 0)
    hair.lineTo(484, 258)
    hair.lineTo(366, 258)
    hair.cubicTo(352, 177, 337, 208, 299, 178)
    hair.cubicTo(288, 223, 251, 214, 234, 158)
    hair.closeSubpath()
    p.translate(215+22*t, 195+4*t)
    p.rotate(34*t)
    p.translate(-215, -195)
    p.setClipPath(hair)
    draw(head)
    p.end()
    image.setDevicePixelRatio(standing.devicePixelRatio())
    return QPixmap.fromImage(image)


def retrieve(standing, frames, t, face):
    if t < .40:
        return bow(standing, frames[1], 1-t/.4), face
    # Leave the final frontal pose on screen before switching to play.
    u = min(1., (t-.40)/.54)
    if u < .25:
        return articulate(frames[1], (-12*u*4, -9*u*4, 0, 210)), face
    if u < .75:
        v = (.5-u)*2
        return articulate(frames[2], (v*(25 if v >= 0 else 55), abs(v)*11, 0, 194)), face
    return articulate(frames[3], (55*(1-u)*2*face, 0, 0, 188)), 1
