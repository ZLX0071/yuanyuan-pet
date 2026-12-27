"""Clothing silhouettes for the silk rig. Coordinates use the same 161 × 127 canvas as the collar."""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

BODY = {"": "不穿", "sailor": "条纹衫", "knit": "针织衫", "denim": "背带装",
        "moon": "星月睡衣", "heart": "爱心卫衣"}


def curve(x, y, *segments):
    line = QPainterPath(QPointF(x, y))
    for segment in segments:
        if len(segment) == 2:
            line.lineTo(*segment)
        else:
            line.cubicTo(*segment)
    return line


# Contours start at the left shoulder. The chest stops above the paws.
FRONT = curve(61, 75, (68, 74, 70, 69, 71, 64), (80, 69, 89, 67, 96, 64),
              (97, 70, 100, 72, 106, 73), (108, 79, 108, 86, 106, 93),
              (103, 95, 99, 95, 96, 94), (92, 101, 85, 103, 81, 102),
              (78, 99), (66, 102, 62, 97, 61, 93), (60, 84, 60, 80, 61, 75))
TURN = curve(59, 79, (72, 83, 80, 80, 82, 68), (89, 70, 99, 68, 104, 66),
             (106, 69, 108, 71, 110, 72), (112, 82, 109, 94, 104, 98),
             (97, 104, 89, 100, 88, 99), (81, 104, 75, 103, 69, 101),
             (67, 96, 64, 93, 57, 92))
SIDE = curve(53, 59, (60, 56, 63, 58, 67, 57), (69, 76, 96, 85, 101, 62),
             (106, 64, 112, 65, 116, 66), (117, 81, 110, 89, 101, 96),
             (98, 102, 87, 102, 81, 98), (70, 98, 57, 94, 55, 90),
             (57, 80, 56, 66, 53, 59))
BOW = curve(43, 85, (48, 81, 54, 80, 58, 80), (56, 97, 77, 111, 87, 92),
            (96, 95, 104, 94, 110, 92), (113, 96, 117, 101, 118, 106),
            (106, 103, 92, 101, 84, 109), (80, 112, 79, 116, 79, 119),
            (72, 119, 69, 118, 67, 116), (66, 110, 58, 106, 51, 108))
NAP = curve(26, 96, (27, 77, 47, 57, 76, 68), (66, 78, 46, 84, 55, 115),
            (48, 106, 40, 101, 26, 96))
DRAG = curve(62, 61, (69, 60, 71, 57, 72, 53), (80, 55, 88, 54, 92, 51),
             (93, 55, 95, 57, 100, 59), (101, 66),
             (86, 58, 82, 74, 88, 85), (92, 86, 95, 86, 97, 85), (97, 90),
             (88, 97, 76, 98, 65, 91), (65, 85), (78, 92, 85, 56, 63, 67))
CATCH = curve(44, 44, (54, 40, 70, 44, 81, 51), (69, 58, 60, 72, 60, 88),
              (55, 77, 48, 69, 38, 63))
SHAKE = curve(61, 79, (69, 78, 74, 73, 74, 68), (83, 69, 91, 66, 95, 62),
              (99, 62, 101, 64, 102, 66), (97, 68, 91, 84, 101, 87),
              (99, 102, 87, 105, 80, 101), (73, 104, 66, 103, 62, 99))
# The visible front edge of a running shirt shifts as the foreleg reaches forward.
RUN = curve(52, 65, (62, 65, 68, 67, 78, 65), (89, 66, 101, 60, 107, 55),
            (114, 59, 118, 60, 121, 61), (122, 71, 116, 79, 110, 86),
            (105, 94, 96, 94, 92, 94), (77, 96, 66, 92, 56, 90),
            (58, 82, 56, 73, 52, 65))
RUN_OFFSETS = (3, 7, 9, 10, 10, 9, 7, 4, 2, 0, -1, 1)


def silhouette(state, index, pose):
    _, y, _, _, tilt, side = pose
    if state == "eat":
        # Only the sleeve ends peek out from behind the bowl and ears.
        sleeves = QPainterPath()
        sleeves.addPath(curve(42, 99, (52, 105, 60, 102, 69, 101),
                              (59, 103), (56, 111), (43, 109)))
        sleeves.addPath(curve(97, 103, (104, 104, 110, 104, 116, 101),
                              (116, 110), (100, 112)))
        return sleeves, False
    if state == "drag":
        return DRAG, False
    if state == "catch" and index == 0:
        return CATCH, True
    if state == "shake" and index < 2:
        return SHAKE, False
    if state == "run":
        return RUN.translated(0, RUN_OFFSETS[index]), True
    if side:
        return SIDE.translated(0, y-22), True
    if state == "sleep" or (state, index) in (("dozy", 1), ("settle", 4)):
        return NAP, True
    if (state, index) in (("dozy", 0), ("excited", 0), ("settle", 2), ("settle", 3)):
        return BOW, True
    if (state, index) in (("catch", 2), ("excited", 2), ("pivot", 2), ("pivot", 3), ("rise", 2)):
        return TURN, False
    if tilt > 0:
        return FRONT.translated(-3, 0), False
    if tilt < 0:
        return TURN.translated(-4, 1), False
    return FRONT, False


def patch(p, kind, base):
    """Draw an embroidered motif around the visible center of the fabric."""
    cream = QColor("#fff5dc")
    p.setPen(QPen(base.darker(150), 1))
    if kind == "moon":
        p.setBrush(QColor("#ffdb78"))
        p.drawPath(curve(2, -9, (-4, -4, -2, 4, 8, 4),
                         (4, 12, -9, 9, -9, 0), (-9, -6, -4, -10, 2, -9)))
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, size in [(5, -4, 3.8), (-12, -6, 2), (11, 7, 1.6)]:
            p.save()
            p.translate(x, y)
            p.scale(size, size)
            p.setBrush(cream)
            p.drawPath(curve(0, -1, (.2, -.2), (1, 0), (.2, .2), (0, 1),
                             (-.2, .2), (-1, 0), (-.2, -.2)))
            p.restore()
    else:
        heart = curve(0, 9, (-2, 7, -10, 2, -10, -3),
                      (-10, -9, -3, -10, 0, -5), (3, -10, 10, -9, 10, -3),
                      (10, 2, 2, 7, 0, 9))
        p.setBrush(QColor("#ed4869"))
        p.setPen(QPen(cream, 2.3))
        p.drawPath(heart)
        p.setPen(QPen(QColor("#ffc0c9"), 1.3, Qt.PenStyle.DashLine))
        p.scale(.72, .72)
        p.drawPath(heart)


def garment(p, kind, color, state, index, pose):
    path, profile = silhouette(state, index, pose)
    bowed = path is BOW
    sleeping = path is NAP
    box = path.boundingRect()
    p.save()
    # Paint inside the original alpha, including subpixel antialiasing at the fur.
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    path = QPainterPath(path)
    path.closeSubpath()
    p.setClipPath(path)
    p.translate(box.topLeft())
    w, h = box.width(), box.height()
    ivory = QColor("#fff2cf")
    base = color.lighter(117) if kind == "knit" else color
    light = QLinearGradient(0, 0, w, h*.45)
    for position, tone in [(0, base.darker(140)), (.32, base), (.68, base.lighter(124)),
                           (1, base.darker(126))]:
        light.setColorAt(position, tone)
    p.fillRect(QRectF(0, 0, w, h), light)

    def seam(tone, width, start, *rest):
        p.setPen(QPen(tone, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(curve(*start, *rest))

    if kind == "sailor":
        for t in range(-6, int(w if profile else h)+6, 9):
            if profile:
                seam(ivory, 3.7, (t, -3), (t+7, h*.45, t, h*.75, t+5, h+4))
            else:
                seam(ivory, 3.7, (-2, t), (w*.42, t+5, w*.65, t+4, w+2, t-2))
    elif kind == "knit":
        for x in range(1, int(w), 4):
            for y in range(0, int(h), 5):
                seam(QColor(255, 250, 231, 75), 1.1, (x, y), (x+1.4, y+2), (x+2.8, y))
        seam(ivory, 3, (0, h-5), (w*.25, h-2, w*.75, h-2, w, h-8))
    elif kind in ("moon", "heart"):
        if kind == "moon":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 246, 205, 205))
            for row, y in enumerate(range(3, int(h), 9)):
                for x in range(3 + row % 2 * 6, int(w), 12):
                    p.drawEllipse(QPointF(x, y), .9, .9)
            p.setBrush(Qt.BrushStyle.NoBrush)
            seam(ivory, 1.4, (0, h-6), (w*.4, h-1, w*.7, h-1, w, h-8))
        else:
            # Ribbed trim, contrast sleeves and a pair of hood cords.
            for x in (2, w-2):
                seam(base.darker(125), 8, (x, 0), (x, h))
                seam(ivory, 1.4, (x, h*.56), (x, h*.75))
            seam(base.darker(135), 5, (0, h-5), (w*.3, h-1, w*.7, h-1, w, h-6))
            if not profile and state not in ("eat", "drag"):
                for sign in (-1, 1):
                    x = w*.5 + sign*7
                    seam(ivory, 1.4, (x, 1), (x+sign*4, 13))
                    seam(base.darker(155), 2, (x+sign*4, 13), (x+sign*4, 15))
        if state not in ("eat", "drag"):
            p.save()
            if bowed:
                p.translate(w*.31, h*.66)
                p.scale(.55, .55)
            elif sleeping:
                p.translate(w*.35, h*.49)
                p.scale(.85, .85)
            elif state == "catch" and index == 0:
                p.translate(w*.39, h*.36)
                p.scale(.79, .79)
            elif profile and state != "run":
                p.translate(w*.30, h*.63)
                p.scale(.9, .9)
            elif profile:
                p.translate(w*.36, h*.58)
            else:
                p.translate(w*.5, h*.62)
            patch(p, kind, base)
            p.restore()
    else:
        # Contrasting undershirt, woven straps and brass buttons.
        p.fillRect(QRectF(0, 0, w, h*.48), ivory)
        for x in (w*.24, w*.76):
            seam(base, 6, (x, h*.52), (x-4, -3))
            p.setBrush(QColor("#ffc563"))
            p.setPen(QPen(base.darker(140), .8))
            p.drawEllipse(QPointF(x, h*.53), 2.3, 2.3)
            p.setBrush(Qt.BrushStyle.NoBrush)
        seam(ivory, .9, (w*.5-6, h*.63), (w*.5+6, h*.63),
             (w*.5+5, h*.8), (w*.5, h*.87), (w*.5-5, h*.8), (w*.5-6, h*.63))

    if kind in ("knit", "sailor") and state not in ("eat", "drag") and not bowed:
        p.save()
        p.translate(w*.36 if profile else w*.65, h*.53 if profile else h*.65)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#fff5db"))
        p.drawEllipse(QPointF(), 5.7, 5.7)
        p.setBrush(color.darker(117))
        p.drawEllipse(QPointF(0, 1.3), 2.6, 2)
        for x in (-2.6, 0, 2.6):
            p.drawEllipse(QPointF(x, -2.5+abs(x)*.42), 1, 1.3)
        p.restore()

    # Soft occlusion under the chin and at the hem.
    shade = QLinearGradient(0, 0, 0, h)
    for pos, alpha in [(0, 120), (.31, 8), (.68, 0), (1, 90)]:
        shade.setColorAt(pos, QColor(48, 26, 17, alpha))
    p.fillRect(QRectF(0, 0, w, h), shade)
    p.translate(-box.topLeft())
    p.setPen(QPen(base.darker(132), 1.5))
    p.drawPath(path)
    p.restore()
