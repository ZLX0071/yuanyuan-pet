"""Local wardrobe. Only the rig ID, item IDs and dye travel across the save boundary."""
from dataclasses import asdict, dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from . import rig
from .clothes import BODY, RUN_OFFSETS, garment

RIG = "yuanyuan-silk"
KEY = f"wardrobe.v1.{RIG}"
HEAD = {"": "不戴", "bow": "缎带结", "daisy": "雏菊", "cap": "贝雷帽"}
NECK = {"": "不戴", "scarf": "三角巾", "tie": "小领结", "bell": "铃铛"}
DYES = {"berry": ("莓果", "#c04c59"), "lake": ("湖蓝", "#31789a"),
        "pine": ("松绿", "#307966"), "grape": ("藤紫", "#9163aa"),
        "honey": ("蜂蜜", "#c58533")}


@dataclass(frozen=True)
class Outfit:
    head: str = ""
    neck: str = ""
    dye: str = "berry"
    body: str = ""
    fabric: str = "berry"

    @classmethod
    def read(cls, save):
        raw = save.get(KEY)
        if not isinstance(raw, dict):
            return cls()
        def valid(key, options):
            value = raw.get(key)
            return value if isinstance(value, str) and value in options else next(iter(options))
        return cls(valid("head", HEAD), valid("neck", NECK), valid("dye", DYES), valid("body", BODY),
                   valid("fabric", DYES))

    def write(self, save):
        save.set(KEY, asdict(self))


# Coordinates in 161 x 127 design space: crown x/y, collar x/y, roll, side view.
# A tucked chin occludes the collar entirely while asleep.
SIT = (80, 19, 81, 67, 0, False)
LEFT = (76, 20, 82, 67, -17, False)
RIGHT = (84, 20, 79, 67, 17, False)
BOW = (96, 46, 92, 94, -14, False)
NAP = (103, 62, 0, 0, -8, False)
STAND = (113, 22, 104, 72, 0, True)
TURN = (96, 19, 91, 66, -8, False)
POSES = {
    "bath": [SIT]*2,
    "catch": [(103, 56, 0, 0, 27, True), STAND, TURN, SIT],
    "dozy": [BOW, NAP],
    "drag": [(80, 18, 81, 62, 0, False)]*2,
    "eat": [(82, 37, 0, 0, 0, False), (82, 44, 0, 0, 0, False)],
    "excited": [BOW, LEFT, TURN, STAND],
    "hungry": [SIT]*2,
    "idle": [SIT]*4 + [LEFT, RIGHT, SIT, SIT],
    "look": [SIT, (81, 19, 81, 67, 0, False), (84, 19, 83, 67, 0, False),
             (87, 19, 84, 67, 0, False)],
    "pet": [SIT]*3 + [(81, 18, 81, 63, 0, False), LEFT, RIGHT, SIT],
    "pivot": [STAND, STAND, TURN, SIT, SIT],
    "play": [SIT]*2,
    "rise": [SIT, SIT, TURN, STAND, STAND],
    "run": [(x, y, x-9, y+40, -3, True) for x, y in
            [(112,28),(112,34),(111,35),(110,36),(110,39),(111,34),
             (112,33),(112,30),(112,27),(112,26),(112,25),(112,22)]],
    "settle": [SIT, LEFT, BOW, BOW, NAP],
    "shake": [LEFT, RIGHT, SIT],
    "sleep": [NAP],
    "walk": [(113, y, 104, y+50, 0, True) for y in
             (22,23,24,23,22,21,22,23,24,23,22,21)],
}


def ribbon(p, color):
    for side in (1, -1):
        p.save()
        p.scale(side, 1)
        wing = QPainterPath()
        wing.cubicTo(17, -13, 17, -8, 15, 5)
        wing.cubicTo(14, 12, 6, 4, 0, 0)
        p.drawPath(wing)
        p.setPen(QPen(color.darker(128), 1))
        p.drawLine(QPointF(2, 0), QPointF(9, -2))
        p.restore()
    p.drawRoundedRect(QRectF(-3.5, -4, 7, 8), 2, 2)


def decorate(pm, state, index, outfit):
    if not outfit.head and not outfit.neck and not outfit.body:
        return pm
    poses = POSES.get(state, ())
    if index >= len(poses) or pm.isNull():
        return pm
    x, y, u, v, angle, side = poses[index]
    low = rig.active is rig.almond_rig and (state == "sleep" or (state, index) in (("dozy", 1), ("settle", 4)))
    if rig.active is rig.almond_rig and side:
        v = (88, 90, 90, 88, 85, 82, 80, 80, 81, 82, 84, 86)[index] if state == "run" else 80
        u = 95
    if low:
        x, y = 99, 51
    result = pm.copy()
    p = QPainter(result)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(pm.width()/161, pm.height()/127)
    color = QColor(DYES[outfit.dye][1])
    if outfit.body:
        p.save()
        if state == "run":
            # Follow the back independently of the bobbing head. The last
            # airborne frame has a particularly high waist and tucked belly.
            back = (66, 72, 73, 74, 75, 72, 71, 70, 68, 66, 62, 59)[index]
            p.translate(52, back)
            p.scale(.95, .94)
            p.translate(-52, -65 - RUN_OFFSETS[index])
        if low:
            p.translate(17, 3)
            p.scale(.9, .94)
        garment(p, outfit.body, QColor(DYES[outfit.fabric][1]), state, index, poses[index])
        p.restore()
    fabric = QLinearGradient(0, -8, 0, 10)
    fabric.setColorAt(0, color.lighter(138))
    fabric.setColorAt(.44, color)
    fabric.setColorAt(1, color.darker(125))
    p.setBrush(fabric)
    p.setPen(QPen(color.darker(145), .85))
    if outfit.neck and u:
        p.save()
        p.translate(u, v)
        quarter = poses[index] == TURN
        p.rotate(-24 if side else -12 if quarter else angle*.32)
        if quarter:
            p.scale(.86, .90)
        if side:
            p.scale(.72, .77)
        band = QPainterPath(QPointF(-18, -3))
        band.quadTo(0, 4, 18, -3)
        band.lineTo(17, 3)
        band.quadTo(0, 10, -17, 3)
        band.closeSubpath()
        p.drawPath(band)
        p.translate(0, 4)
        if outfit.neck == "scarf":
            p.drawPolygon(QPolygonF([QPointF(-17, -2), QPointF(17, -2), QPointF(1, 17)]))
            p.setPen(QPen(QColor("#ffe6bd"), 1.3, Qt.PenStyle.DashLine))
            p.drawPolyline(QPolygonF([QPointF(-12, 0), QPointF(1, 13), QPointF(12, 0)]))
        elif outfit.neck == "tie":
            ribbon(p, color)
        else:
            p.setBrush(QColor("#ffcc61"))
            p.setPen(QPen(QColor("#975826"), 1))
            p.drawEllipse(QPointF(0, 5), 6, 6)
            p.drawLine(0, 6, 0, 11)
            p.setBrush(QColor("#82472b"))
            p.drawEllipse(QPointF(0, 6), 1.4, 1.4)
            p.setBrush(QColor("#fff2be"))
            p.drawEllipse(QPointF(-2, 3), 1.5, 1.5)
        p.restore()
    p.translate(x, y)
    p.rotate(angle - 10)
    if outfit.head == "cap":
        p.drawRoundedRect(QRectF(-17, -1, 34, 6), 2, 2)
        p.drawEllipse(QPointF(-2, -4), 22, 9)
        p.drawEllipse(QPointF(-2, -13), 2.4, 1.8)
        p.setBrush(QColor("#ffdd97"))
        p.drawEllipse(QPointF(10, -2), 2.6, 2.6)
    elif outfit.head:
        p.translate(-17, 1)
        p.rotate(-12)
        if outfit.head == "bow":
            ribbon(p, color)
        else:
            p.setBrush(QColor("#fffbdf"))
            for _ in range(7):
                p.drawEllipse(QPointF(0, -7), 3.6, 5.6)
                p.rotate(360/7)
            p.setBrush(color)
            p.drawEllipse(QPointF(), 5, 5)
    p.end()
    return result
