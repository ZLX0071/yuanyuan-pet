"""Half-step poses for the cream curl. Distances are in the 484 × 380 rig."""
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter, QPixmap

from . import rig
from .crossing import separate
from .portrait import _blend, _mask

# One pose between each pair of consecutive drawings, including 11 → 0.
# Pick the silhouette with the correct leg in front at crossovers. The two
# foot targets describe the visible hock and wrist, relative to that drawing.
# (shoulder lift (+down), hind x/y, fore x/y)
_KEYS = {
    "walk": (
        (-2, 8, -5, -3, 3), (-1, 7, -7, -9, 0),
        (-1, -16, 0, -1, 0), (1, -13, -5, 0, 0),
        (2, 11, 4, -10, 0), (0, -3, 0, 12, -7),
        (-2, -4, 0, -19, 2), (-2, -6, 0, -22, 0),
        (1, -5, 0, 14, -9), (2, -9, 0, -13, 1),
        (1, -4, 3, -5, 0), (-1, -6, 3, -3, 0),
    ),
    "run": (
        (10, 9, 9, -6, 12), (7, 17, 3, -18, 16),
        (2, 23, -6, -27, 0), (5, 21, 7, -10, 0),
        (-6, -8, 0, -8, 0), (-5, 0, 0, 7, 1),
        (-8, -7, 0, 19, -5), (-9, -9, 0, 11, -7),
        (-1, -9, -7, 5, -7), (-4, -6, -8, 6, -7),
        (-5, -5, -6, -4, -3), (6, 4, 10, -2, 5),
    ),
}


def half_step(pm, clip, index):
    """Pose one dressed frame. Preserve the original head, grip and accessories."""
    if rig.active is rig.almond_rig:
        from .almond_steps import half_step as almond_step
        return almond_step(pm, clip, index)
    lift, hind_x, hind_y, fore_x, fore_y = _KEYS[clip][index]
    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)
    source = separate(source, clip, index)
    w, h = source.width(), source.height()
    joint_y = 235 if clip == "walk" else 248

    # Split the source in the gap between legs, before moving either paw.
    gaps = {"walk": (226, 217, 211, 198, 200, 201, 196, 206, 193, 214, 226, 224),
            "run": (222, 220, 215, 216, 234, 229, 236, 220, 222, 222, 222, 222)}
    split = round(w*gaps[clip][index]/484)

    def layer(left, right, dx, dy, result=None):
        if result is None:
            result = QImage(w, h, source.format())
            result.fill(0)
        p = QPainter(result)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(w/484, h/380)
        p.translate(0, joint_y+lift)
        length = 366-joint_y
        p.shear(dx/length, 0)
        p.scale(484/w, (1+(dy-lift)/length)*380/h)
        rect = QRectF(left, 0, right-left, h)
        p.drawImage(rect.translated(0, -joint_y*h/380), source, rect)
        p.end()
        return result

    # Blend around the belly and above both knees. Keep one opaque paw at
    # each contact, never superimpose two different phases of the feet.
    legs = layer(0, split, hind_x, hind_y)
    layer(split, w, fore_x, fore_y, legs)
    body = layer(0, w, 0, lift)
    # The belly remains continuous even when the paws separate below it.
    x = gaps[clip][index]
    # The passing paw can occupy the old belly seam. End the feather
    # above that wrist so the unposed toe never bleeds back through.
    cutoff = 283 if (clip, index) == ("walk", 3) else 309
    seam = _mask(w, h, ((x-10, 0), (x-32, 0)), ((x+10, 0), (x+32, 0)),
                 ((0, cutoff), (0, cutoff+21)))
    _blend(legs, body.copy(), seam)
    _blend(body, legs, _mask(w, h, ((0, joint_y+38), (0, joint_y-18))))
    body.setDevicePixelRatio(pm.devicePixelRatio())
    return QPixmap.fromImage(body)
