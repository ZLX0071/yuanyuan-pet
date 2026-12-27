"""Depth mattes for the silk rig's passing poses, in original art coordinates."""
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QLinearGradient

# Clip the near paw along the painted fur boundary. The second contour is
# the *hidden* outline of the supporting limb, including its rounded heel.
# Travel here is relative to the far limb's transform in inbetweens.
# (pivot y, relative dx/dy, near outline, far silhouette)
_PASSES = {
    ("walk", 2): (256, 43, -7,
        ((56, 256), (191, 256), (176, 294, 144, 286, 126, 292),
         (112, 306, 134, 316, 115, 336), (93, 354, 53, 330, 56, 256)),
        ((135, 256), (130, 288, 110, 300, 115, 327),
         (119, 357, 156, 370, 202, 365), (202, 256))),
    ("walk", 3): (256, 25, 13,
        ((68, 256), (198, 256), (181, 280, 164, 288, 146, 290),
         (196, 320, 148, 362, 97, 306), (83, 291, 81, 279, 68, 256)),
        ((80, 256), (160, 256), (146, 294, 141, 294, 128, 333),
         (126, 369, 60, 370, 59, 333), (59, 256))),
    ("walk", 6): (270, 40, 5,
        ((230, 270), (329, 270), (354, 302, 303, 369, 255, 347),
         (248, 340, 256, 320, 266, 316), (243, 307, 236, 295, 230, 270)),
        ((214, 270), (403, 270), (403, 377), (336, 377),
         (286, 332, 216, 312, 214, 270))),
    ("walk", 7): (270, 38, 1,
        ((235, 270), (341, 270), (362, 298, 341, 360, 285, 354),
         (269, 349, 270, 329, 285, 315), (245, 307, 242, 294, 235, 270)),
        ((226, 270), (315, 270), (316, 297, 318, 316, 343, 334),
         (365, 364, 307, 383, 253, 367), (226, 270))),
    ("run", 3): (276, -17, 5,
        ((82, 276), (179, 276), (193, 310, 159, 307, 149, 310),
         (216, 292, 234, 368, 167, 356), (140, 334, 88, 335, 82, 276)),
        ((94, 276), (198, 276), (158, 306, 194, 335, 158, 348),
         (143, 364, 91, 337, 94, 276))),
    ("run", 5): (277, 18, -8,
        ((207, 277), (279, 277), (319, 301, 299, 360, 248, 357),
         (225, 355, 221, 331, 239, 319), (214, 309, 211, 304, 207, 277)),
        ((206, 277), (361, 277), (361, 358), (291, 356),
         (250, 310, 197, 328, 206, 277))),
}


# Clear the soft fringe outside the lifted paw without cutting its neighbour.
_FRINGE = {
    ("walk", 2): ((66, 316), (118, 316), (130, 344), (65, 344)),
    ("walk", 3): ((88, 299), (158, 301), (183, 345), (105, 356)),
    ("walk", 6): ((224, 272), (298, 330), (304, 356), (224, 356)),
    ("walk", 7): ((274, 321), (326, 328), (322, 350), (278, 350)),
    ("run", 3): ((128, 316), (163, 307), (202, 311, 224, 326, 231, 351), (221, 364), (139, 360)),
    ("run", 5): ((207, 306), (260, 314), (288, 360), (227, 360), (226, 320), (205, 315)),
}


def _path(points):
    path = QPainterPath(QPointF(*points[0]))
    for segment in points[1:]:
        if len(segment) == 2:
            path.lineTo(*segment)
        else:
            path.cubicTo(*segment)
    path.closeSubpath()
    return path


def separate(source, clip, index):
    entry = _PASSES.get((clip, index))
    if not entry:
        return source
    pivot, dx, dy, near, far = entry
    w, h = source.width(), source.height()
    near, far = _path(near), _path(far)
    front = QImage(w, h, source.format())
    front.fill(0)
    p = QPainter(front)
    p.scale(w/484, h/380)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillPath(near, QColor("white"))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.drawImage(QRectF(0, 0, 484, 380), source)
    p.end()

    back = source.copy()
    p = QPainter(back)
    p.scale(w/484, h/380)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    p.fillPath(near.united(_path(_FRINGE[clip, index])).subtracted(far), QColor("black"))
    # Reuse the curl texture under the moving paw, with warm occlusion
    # increasing below the joint. Preserve transparent space between toes.
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    shade = QLinearGradient(0, pivot, 0, pivot+52)
    shade.setColorAt(0, QColor(96, 57, 29, 0))
    shade.setColorAt(1, QColor(96, 57, 29, 82))
    p.fillPath(near.intersected(far), shade)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.translate(0, pivot)
    p.shear(dx/(355-pivot), 0)
    p.scale(1, 1+dy/(355-pivot))
    p.drawImage(QRectF(0, -pivot, 484, 380), front)
    p.end()
    return back
