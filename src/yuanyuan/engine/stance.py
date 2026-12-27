"""Silk transition rig. One dressed drawing per sample, with the feet on y=374."""
from bisect import bisect_right
from math import sin, pi

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter, QPixmap

from .portrait import _blend, _fade, _mask

# Time, centre of the eyes, left flank and bottom of the rigid head.
# Give the large changes (sit -> raised paw, sit -> bow) more travel time.
_RISE = ((0., 251, 118, 121, 190), (.17, 267, 118, 118, 190),
         (.36, 275, 118, 115, 189), (.76, 339, 124, 83, 201),
         (1., 356, 134, 63, 211))
_SETTLE = ((0., 251, 118, 121, 190), (.16, 275, 118, 115, 189),
           (.55, 296, 206, 68, 270), (.76, 297, 200, 70, 265),
           (1., 318, 267, 44, 301))
DROWSY = .035 + .93*_SETTLE[3][0]


def _interval(name, t):
    keys = _SETTLE if name == "settle" else _RISE
    # Hold the frontal key through the direction swap. Both directions must
    # render the very same bow, eye highlights and off-centre accessories.
    t = min(1., max(0., (t-.035)/.93))
    left = max(0, min(3, bisect_right(keys, (t, float("inf"))) - 1))
    a, b = keys[left:left+2]
    u = (t-a[0])/(b[0]-a[0])
    return keys, left, u


def key_at(name, t):
    """Return a drawing and its signed displacement towards its neighbour."""
    keys, left, u = _interval(name, t)
    a, b = keys[left:left+2]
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
    # A one-pixel strip avoids stair steps on the collar and the ear.
    for y in range(y0, y1):
        bottom = y+1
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


def lead_turn(pm, frames, name, t, reversed_art):
    """Look into the turn before the planted legs change support.

    A single eye line clears the old face. Stop the mask above the shortest
    collar and leave the loaded feet on their original contact strip.
    """
    if name not in ("rise", "pivot"):
        return pm
    keys, left, u = _interval(name, t)
    if left not in (2, 3) or not .18 <= u < .5:
        return pm
    donor = frames[3-left if reversed_art else left+1]
    if donor.size() != pm.size() or donor.devicePixelRatio() != pm.devicePixelRatio():
        return pm
    a, b = keys[left:left+2]
    dx = (b[1]-a[1])*(u-1)
    dy = (b[2]-a[2])*(u-1)
    if left == 2:
        dy += 9*sin(pi*u)
    image = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(1)
    w, h = image.width(), image.height()
    face = QImage(w, h, image.format())
    face.fill(0)
    p = QPainter(face)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(w/484, h/380)
    if left == 2:
        # Only the crown and muzzle belong to this plane. Keep the lifted
        # tail of the profile drawing behind the dog, on its own track.
        p.drawPixmap(QRectF(dx+224, dy, 76, 380), donor, QRectF(192*w/484, 0, 108*w/484, h))
        p.setClipRect(QRectF(dx+300, 0, 184, 380))
    p.drawPixmap(QRectF(dx, dy, 484, 380), donor, QRectF(0, 0, w, h))
    p.end()
    if left == 2:
        # The raised muzzle exposes the background behind the far ear.
        mask = _mask(w, h, ((0, 179), (0, 190)), ((238, 0), (203, 0))).copy()
        p = QPainter(mask)
        p.scale(w/484, h/380)
        edge = 321 + 64*u
        p.fillRect(0, 0, 484, 122, _fade((0, 73), (0, 122)))
        p.fillRect(0, 0, 484, 132, _fade((205+64*u, 0), (189+64*u, 0)))
        p.fillRect(0, 145, 484, 97, _fade((edge, 203), (edge-6, 202)))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.fillRect(0, 0, 484, 245, _fade((edge, 218), (edge-6, 227)))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.fillRect(0, 145, 484, 95, _fade((edge, 0), (edge-5, 0)))
        p.end()
    else:
        mask = _mask(w, h, ((0, 162), (0, 176)), ((269, 0), (230, 0)),
                     ((320, 113), (310, 97)))
    _blend(image, face, mask)
    image.setDevicePixelRatio(pm.devicePixelRatio())
    return QPixmap.fromImage(image)


def shift_weight(pm, frames, name, t, index, reversed_art):
    """Load the haunch before the head changes view, never mixing two faces.

    The tail rotates out from behind the near ear. Only the current
    drawing supplies the face, legs and the grip on the ball.
    """
    _, left, u = _interval(name, t)
    # The three-quarter pose still has a concealed tail. Unfold the
    # far silhouette behind it while the head stays in the previous view.
    if index != left or u < .10 or left != (1 if name == "settle" else 2):
        return pm
    other = left+1
    donor = frames[4-other if reversed_art else other]
    if donor.size() != pm.size() or donor.devicePixelRatio() != pm.devicePixelRatio():
        return pm
    image = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(1)
    w, h = image.width(), image.height()
    far = donor.toImage()
    far.setDevicePixelRatio(1)
    back = QImage(w, h, image.format())
    back.fill(0)
    p = QPainter(back)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(w/484, h/380)
    # Grow from the base of the spine. Tuck the tail in behind the hip
    # until it clears the ear. Keep the paws from the nearer drawing.
    v = (u-.10)/.40
    v = v*v*(3-2*v)
    root = 202
    p.translate(root, 284)
    p.scale(.28+.72*v, .35+.65*v)
    # Fold into the seated thigh instead of ending in a translucent stub.
    p.drawImage(QRectF(-root, -284, 484, 239), far, QRectF(0, 0, w, 239*h/380))
    p.translate(0, -45)
    p.shear(.71, 0)
    p.drawImage(QRectF(-root, 0, 484, 141), far, QRectF(0, 239*h/380, w, 141*h/380))
    p.resetTransform()
    p.scale(w/484, h/380)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    for ramp in [((187, 205), (224, 203)), ((0, 317), (0, 348))]:
        p.fillRect(0, 0, 484, 380, _fade(*ramp))
    p.end()
    p = QPainter(image)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOver)
    p.drawImage(0, 0, back)
    p.end()
    image.setDevicePixelRatio(pm.devicePixelRatio())
    return QPixmap.fromImage(image)
