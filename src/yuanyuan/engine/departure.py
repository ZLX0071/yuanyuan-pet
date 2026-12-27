"""Transfer support from the standing drawing to the first stride."""
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QImage, QPainter

from .portrait import _blend, _fade


def _pose(art, incoming, offset, u, running):
    """Register head, shoulder and feet in the same contact coordinates."""
    w, h = art.width(), art.height()
    frame = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    frame.fill(0)
    p = QPainter(frame)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(w/484, h/380)
    v = u-1 if incoming else u
    # The running picture is crouched lower, with a longer reach.
    dip = (32 if running else 5)*v
    reach = (7 if running else 1)*v
    if not incoming:
        p.translate(-offset, 0)
    p.translate(reach, dip)
    joint = 274 if incoming and running else 242
    p.drawImage(QRectF(0, 0, 484, joint), art, QRectF(0, 0, w, joint*h/380))
    p.translate(0, joint)
    fixed = 321 if incoming else 374
    length = fixed-joint
    # Bend the shirt and both legs on one continuous plane. A slice
    # through the middle of the garment would break patterned fabrics.
    step = (45 if running and not incoming else 0)*v
    p.scale(1, 1-dip/length)
    p.shear((step-reach)/length, 0)
    end = fixed if incoming else 380
    p.drawImage(QRectF(0, 0, 484, end-joint), art,
                QRectF(0, joint*h/380, w, (end-joint)*h/380))
    if incoming:
        # At touch-down the complete sole must match the stride artwork,
        # including at fractional desktop scales.
        p.resetTransform()
        top = round(fixed*h/380)
        feet = QRectF(0, top, w, h-top)
        p.drawImage(feet, art, feet)
    p.end()
    return frame


def launch(frame, standing, offset, progress, running):
    """Switch the hind feet, shoulders and head at separate points in the push."""
    if progress >= 1 or standing.size() != frame.size():
        return frame
    source = standing.toImage()
    source.setDevicePixelRatio(1)
    u = max(0., progress)
    if u < .18:
        return _pose(source, False, offset, u, running)
    moving = _pose(frame, True, offset, u, running)
    if u >= .72:
        return moving
    support = _pose(source, False, offset, u, running)
    mask = QImage(frame.size(), QImage.Format.Format_Alpha8)
    mask.fill(0)
    p = QPainter(mask)
    p.scale(frame.width()/484, frame.height()/380)
    # Exchange full regions at their joints. A short spatial feather
    # avoids hard seams without ever showing two hats, eyes or feet.
    p.fillRect(0, 0, 202, 380, _fade((98, 274), (108, 249)))
    if u >= .30:
        p.fillRect(202, 0, 282, 380, _fade((315, 292), (311, 268)))
    if u >= .41:
        if running:
            # The streaming ear reaches into the previous tail tip. Clear
            # the old curl inside the gap before revealing the shorter tail.
            clear = QPainter(support)
            clear.scale(frame.width()/484, frame.height()/380)
            clear.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            clear.fillRect(126, 75, 65, 117, QColor("black"))
            clear.end()
            p.fillRect(0, 0, 484, 380, _fade((151, 135), (165, 135)))
        else:
            p.fillRect(0, 0, 484, 380, _fade((181, 135), (196, 135)))
    if u >= .54:
        p.fillRect(0, 0, 484, 380, _fade((0, 214), (0, 194)))
    p.end()
    _blend(support, moving, mask)
    return support
