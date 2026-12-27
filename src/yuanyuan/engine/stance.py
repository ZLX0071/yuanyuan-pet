"""Silk transition rig. One dressed drawing per sample, with the feet on y=374."""
from bisect import bisect_right
from math import sin, pi

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter, QPixmap

# Time, centre of the eyes, left flank and bottom of the rigid head.
# Give the large changes (sit -> raised paw, sit -> bow) more travel time.
_RISE = ((0., 251, 118, 121, 190), (.17, 267, 118, 118, 190),
         (.36, 275, 118, 115, 189), (.76, 339, 124, 83, 201),
         (1., 356, 134, 63, 211))
_SETTLE = ((0., 251, 118, 121, 190), (.16, 275, 118, 115, 189),
           (.55, 296, 206, 68, 270), (.76, 297, 200, 70, 265),
           (1., 318, 267, 44, 301))
DROWSY = .035 + .93*_SETTLE[3][0]


def key_at(name, t):
    """Return a drawing and its signed displacement towards its neighbour."""
    keys = _SETTLE if name == "settle" else _RISE
    # Hold the frontal key through the direction swap. Both directions must
    # render the very same bow, eye highlights and off-centre accessories.
    t = min(1., max(0., (t-.035)/.93))
    left = max(0, min(3, bisect_right(keys, (t, float("inf"))) - 1))
    a, b = keys[left:left+2]
    u = (t-a[0])/(b[0]-a[0])
    index = left + (u >= .5)
    v = u - (index-left)
    dx, dy, flank = ((b[i]-a[i])*v for i in (1, 2, 3))
    # A weight transfer precedes the hind legs unfolding. Ease the compression
    # out again as the lifted paw reaches the floor.
    if name != "settle" and left == 2:
        dy += 9*sin(pi*u)
    return index, (dx, dy, flank, keys[index][4])


def articulate(pm, adjustment):
    """Carry the head, hat and mouth as a unit. Bend the spine under them.

    Horizontal bands share their source boundaries, so there are no cracks,
    double silhouettes or cross-faded eyes. The lower limbs taper back to
    the untouched contact strip. All dimensions refer to the original atlas.
    """
    dx, dy, flank, neck = adjustment
    if max(abs(dx), abs(dy), abs(flank)) < .1:
        return pm
    source = pm.toImage()
    source.setDevicePixelRatio(1)
    w, h = source.width(), source.height()
    result = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(0)
    p = QPainter(result)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    # Compress the shoulders rather than squash the face into the front paws.
    # The head remains full height unless the chin is already on the floor.
    floor = 354
    dy = min(dy, .36*(floor-neck))
    y0 = round((neck+dy)*h/380)
    y1 = round(floor*h/380)
    head = QRectF(0, 0, w, y0-dy*h/380)
    p.drawImage(head.translated(dx*w/484, dy*h/380), source, head)
    step = max(1, round(3*h/380))
    for y in range(y0, y1, step):
        bottom = min(y1, y+step)
        a, b = (y-y0)/(y1-y0), (bottom-y0)/(y1-y0)
        u = (a+b)*.5
        weight = 1-u*u*(3-2*u)
        # As the shoulder shifts, the haunches open in the opposite direction.
        side = (flank-dx)*.58*sin(pi*u)
        x = (dx*weight + side)*w/484
        top = y-(1-a)*dy*h/380
        height = bottom-(1-b)*dy*h/380-top
        p.drawImage(QRectF(x, y, w-side*w/350, bottom-y), source,
                    QRectF(0, top, w, height))
    feet = QRectF(0, y1, w, h-y1)
    p.drawImage(feet, source, feet)
    p.end()
    result.setDevicePixelRatio(pm.devicePixelRatio())
    return QPixmap.fromImage(result)
