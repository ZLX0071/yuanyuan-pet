"""Half steps for the procedural corgi. Work on the composited image so
a carried toy and the selected garments stay registered with the dog.
"""
from PyQt6.QtGui import QImage, QPainter, QPixmap

from .portrait import _blend, _mask


def _pose(source, dx, dy):
    """Shear a foot about its shoulder without cutting out its outline."""
    w, h = source.width(), source.height()
    result = QImage(source.size(), source.format())
    result.fill(0)
    p = QPainter(result)
    try:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(w/484, h/380)
        p.translate(0, 255)
        p.shear(dx/109, 0)
        p.scale(484/w, (1+dy/109)*380/h)
        p.translate(0, -255*h/380)
        p.drawImage(0, 0, source)
    finally:
        p.end()
    return result


# Mid-pass corrections for the short, rounded corgi legs. Each pair
# bends into the stride while the opposite planted paw holds its ground.
_PASS = {
    ("walk", 2): (False, 5), ("walk", 3): (False, 6),
    ("walk", 6): (True, -6), ("walk", 7): (True, -5),
    ("run", 3): (False, 9), ("run", 5): (True, -7),
}


def separate(source, clip, index):
    key = _PASS.get((clip, index))
    if not key:
        return source
    front, delta = key
    w, h = source.width(), source.height()
    ramp = ((246, 0), (222, 0)) if front else ((184, 0), (205, 0))
    result = source.copy()
    _blend(result, _pose(source, delta, 0),
           _mask(w, h, ramp, ((0, 310), (0, 275))))
    return result


# Offsets of the near wrists in native atlas pixels. Contacts at #2 and
# #3 include the sub-frame compensation for the world's x displacement.
_STEPS = {
    "walk": ((-6, -5, 9, 6), (-3, -6, 4, 7), (0, -5, -5, 0),
             (4, -6, -4, 0), (9, -2, -8, 0), (10, 3, -11, 0),
             (8, 7, -4, 0), (4, 7, -1, 0), (-3, 0, 4, -5),
             (-8, 0, 9, -6), (-9, 0, 12, -2), (-9, 0, 12, 3)),
    "run": ((-7, -3, 14, 6), (-4, -5, 6, 6), (-3, -6, -3, 0),
            (7, -7, -3, 0), (12, -3, -10, 0), (12, 2, -7, 0),
            (9, 6, -6, 0), (4, 6, -2, 0), (-4, 0, 4, -5),
            (-9, 0, 11, -7), (-12, 0, 14, -2), (-10, 0, 14, 3)),
}


def half_step(pm, clip, index):
    source = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    source.setDevicePixelRatio(1)
    w, h = source.width(), source.height()
    legs = separate(source, clip, index)
    hx, hy, fx, fy = _STEPS[clip][index]
    # Overlap both complete layers at the belly instead of splitting a
    # pre-cut silhouette. Keep the shirt and neckline stationary.
    _blend(source, _pose(legs, hx, hy),
           _mask(w, h, ((184, 0), (214, 0)), ((0, 314), (0, 262))))
    _blend(source, _pose(legs, fx, fy),
           _mask(w, h, ((250, 0), (219, 0)), ((0, 314), (0, 262))))
    source.setDevicePixelRatio(pm.devicePixelRatio())
    return QPixmap.fromImage(source)
