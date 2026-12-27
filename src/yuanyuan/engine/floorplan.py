"""Screen-relative furniture anchors. Each point is on the item's floor line."""
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QPainter

from .bowls import draw_bowl
from .decor import draw_ball, draw_bone, draw_corner

ITEMS = {"rug": "地毯", "bed": "狗窝", "bone": "骨头", "toy": "小球",
         "food": "饭盆", "water": "水碗"}
# Horizontal anchors, half width, occupied height and visual center above baseline.
METRICS = {"rug": (130, 126, 51, 25), "bed": (100, 96, 72, 37),
           "bone": (194, 28, 45, 24), "toy": (214, 23, 44, 24),
           "food": (279, 26, 30, 15), "water": (339, 26, 30, 15)}


def enabled(layout, key):
    return {"rug": layout.rug, "bed": True, "toy": layout.toy, "bone": layout.toy,
            "food": layout.bowls, "water": layout.bowls}[key]


def valid_positions(raw):
    if not isinstance(raw, dict):
        return {}
    return {k: tuple(v) for k, v in raw.items()
            if k in ITEMS and isinstance(v, (list, tuple)) and len(v) == 2
            and all(type(n) in (int, float) and 0 <= n <= 1 for n in v)}


def placement(geo, width, side):
    """Original bedside footprint, including the legacy 24-point inset."""
    scale = min(width / 161, geo.width() / 260, geo.height() / 100)
    w, h = round(260*scale), round(100*scale)
    inset = min(24 + width//2, geo.width()//2)
    left = side == "left"
    anchor = geo.left() + inset if left else geo.right()+1 - inset - width%2
    bed = round((100 if left else 160)*scale)
    x = max(geo.left(), min(geo.right()+1-w, anchor-bed))
    rect = QRect(x, geo.bottom()+1-h, w, h)
    return rect, x+bed-width//2, x+round((214 if left else 46)*scale)


def anchors(geo, width, layout):
    rect, bed_x, ball_x = placement(geo, width, layout.side)
    scale = width/161
    left = layout.side == "left"
    result = {}
    for key, (offset, half, height, _) in METRICS.items():
        x = rect.x()+round((offset if left else 260-offset)*scale)
        y = geo.bottom()+1
        if key == "bed":
            x = bed_x + width//2
        if key == "toy":
            x = ball_x
        if key in layout.positions:
            u, v = layout.positions[key]
            x, y = geo.left()+round(u*geo.width()), geo.top()+round(v*geo.height())
        elif key in ("food", "water") and geo.width() < 419*scale:
            # Stack the bowls above the bed on very narrow work areas.
            x = rect.center().x() + round((-35 if key == "food" else 35)*scale)
            y -= round(105*scale)
        margin = round(half*scale)
        if key in ("food", "water"):
            margin = (width+1)//2
        top = round((155 if key == "bed" else 131 if key in ("toy", "food", "water") else height)*scale)
        x = max(geo.left()+margin, min(geo.right()+1-margin, x))
        y = min(geo.bottom()+1, max(geo.top()+top, y))
        result[key] = QPoint(x, y)
    return result


def bounds(key, anchor, scale):
    _, half, height, _ = METRICS[key]
    r, h = round(half*scale)+2, round(height*scale)+2
    return QRect(anchor.x()-r, anchor.y()-h, 2*r, h)


def paint_item(p, layout, key, point, scale, full=True):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(point)
    p.scale(scale, scale)
    if key in ("food", "water"):
        p.translate(0, -4)
        draw_bowl(p, key, full=full)
    else:
        if layout.side == "right":
            p.scale(-1, 1)
        p.translate(-METRICS[key][0], -100)
        if key == "bone":
            draw_bone(p)
        elif key == "toy":
            draw_ball(p)
        else:
            draw_corner(p, bed=key == "bed", rug=key == "rug", toy=False, theme=layout.theme)
    p.restore()
