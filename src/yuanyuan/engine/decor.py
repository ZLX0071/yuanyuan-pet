"""生活角的三层透明插画，共用 260 × 100 的设计坐标。"""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

THEMES = {"sage": "鼠尾草绿", "peach": "蜜桃粉", "blue": "雾霭蓝"}
# Velvet in direct light, midtone, shade and deep folds.
_FABRIC = {
    "sage": ("#e4edcb", "#a4c1a2", "#739487", "#455f57"),
    "peach": ("#ffe1cd", "#efa997", "#c47a70", "#874f4c"),
    "blue": ("#dff2f6", "#a2c4da", "#688ea8", "#40526d"),
}


def _gradient(top, bottom, *colors):
    g = QLinearGradient(0, top, 0, bottom)
    for i, color in enumerate(colors):
        g.setColorAt(i / (len(colors) - 1), QColor(color))
    return g


def _curve(x, y, *segments):
    path = QPainterPath(QPointF(x, y))
    for segment in segments:
        path.cubicTo(*segment)
    return path


def _stroke(p, path, color, width, dashed=False):
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    if dashed:
        pen.setDashPattern([2, 3])
    p.strokePath(path, pen)


def _oval(p, x, y, w, h, fill):
    path = QPainterPath()
    path.addEllipse(QRectF(x, y, w, h))
    p.fillPath(path, fill)
    return path


def _shadow(p, x, y, w, h):
    shade = QRadialGradient(0, 0, 1)
    shade.setColorAt(0, QColor("#97673823"))
    shade.setColorAt(.65, QColor("#59673823"))
    shade.setColorAt(1, QColor("#00673823"))
    p.save()
    p.translate(x, y)
    p.scale(w / 2, h / 2)
    _oval(p, -1, -1, 2, 2, shade)
    p.restore()


def _rug(p, fabric):
    _oval(p, 7, 53, 246, 46, _gradient(53, 99, "#efd3a1", "#c79971"))
    _oval(p, 7, 51, 246, 46, _gradient(51, 97, "#ffe6c4", "#fff4d9", "#ebc698"))
    border = _oval(p, 13, 53, 234, 42, _gradient(53, 95, "#e6bf96", "#fff0d0"))
    _stroke(p, border, fabric[2], .95, True)


def _bed(p, fabric):
    light, mid, shade, dark = fabric
    _shadow(p, 102, 87, 186, 24)
    shell = _curve(22, 61, (22, 36, 57, 31, 100, 31),
                   (150, 31, 178, 39, 178, 61), (178, 87, 149, 94, 100, 94),
                   (52, 94, 22, 89, 22, 61))
    p.fillPath(shell, _gradient(31, 62, light, mid, shade, dark))
    _stroke(p, shell, shade, .7)
    _stroke(p, _curve(26, 50, (44, 28, 151, 29, 174, 50)), "#a0fffbe4", 1.5)
    for x in (46, 72, 100, 128, 154):
        y = 34 + ((100 - x) / 22) ** 2
        _stroke(p, _curve(x, y, (x - 2, y + 4, x, 48, x, 53)), "#30644a32", 1.4)
    _oval(p, 35, 48, 130, 34, _gradient(48, 75, "#aa7755", "#f3d3ac", "#fff4dd"))
    for x in (66, 100, 134):
        _shadow(p, x, 61, 14, 5)
    lip = _curve(22, 61, (22, 45, 34, 43, 43, 53),
                 (55, 68, 72, 70, 100, 70), (128, 70, 145, 68, 157, 53),
                 (166, 43, 178, 45, 178, 61))
    front = QPainterPath(lip)
    front.cubicTo(178, 87, 149, 94, 100, 94)
    front.cubicTo(52, 94, 22, 89, 22, 61)
    p.fillPath(front, _gradient(47, 95, light, mid, light, mid, shade, dark))
    _stroke(p, lip, "#fff6d9", 1.5)
    _stroke(p, _curve(26, 67, (37, 96, 163, 96, 174, 67)), "#cbfff6da", 1, True)
    tag = QPainterPath()
    tag.addRoundedRect(QRectF(89, 74, 22, 14), 4, 4)
    p.fillPath(tag, _gradient(74, 88, "#ffcd8d", "#c17a4c"))
    _stroke(p, tag, "#ab633e", .7)
    ink = QColor("#83472c")
    _oval(p, 96.5, 80.5, 7, 4.5, ink)
    for x, y in ((95, 78), (98.7, 76.5), (102.4, 78)):
        _oval(p, x, y, 2.6, 3, ink)


def draw_bone(p):
    _shadow(p, 196, 83, 48, 11)
    p.save()
    p.translate(194, 76)
    p.rotate(-18)
    bone = _curve(-15, 0, (-23, -4, -16, -13, -10, -5),
                  (-6, -4, 6, -4, 10, -5), (16, -13, 23, -4, 15, 0),
                  (23, 4, 16, 13, 10, 5), (6, 4, -6, 4, -10, 5),
                  (-16, 13, -23, 4, -15, 0))
    p.fillPath(bone, _gradient(-8, 8, "#fff8da", "#ffe1a7", "#ca8849"))
    _stroke(p, bone, "#b87943", .8)
    p.restore()



def draw_ball(p):
    p.save()
    orange = QRadialGradient(209, 70, 23)
    for stop, color in ((0, "#ffdf82"), (.5, "#ffa83f"), (.83, "#e36a24"), (1, "#a2431f")):
        orange.setColorAt(stop, QColor(color))
    ball = _oval(p, 198, 60, 32, 32, orange)
    p.setClipPath(ball, Qt.ClipOperation.IntersectClip)
    for seam in (_curve(201, 65, (214, 64, 221, 73, 218, 60)),
                 _curve(213, 94, (205, 78, 220, 78, 232, 75))):
        _stroke(p, seam, "#7ab74716", 3)
        _stroke(p, seam, "#fff7ce", 1.9)
    p.restore()


def draw_corner(p: QPainter, *, bed=True, rug=True, toy=True, with_ball=True, theme="sage"):
    fabric = _FABRIC.get(theme, _FABRIC["sage"])
    p.save()
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if rug:
            _rug(p, fabric)
        if bed:
            _bed(p, fabric)
        if toy:
            draw_bone(p)
            if with_ball:
                _shadow(p, 216, 90, 39, 10)
                draw_ball(p)
    finally:
        p.restore()
