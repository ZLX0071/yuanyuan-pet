"""Original vector corgi atlas. Inputs are the engine's wardrobe anchors only."""
from math import cos, pi, sin
from pathlib import Path

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from yuanyuan.engine.outfit import POSES

INK = "#693722"
CREAM = "#fff9e9"
GOLD = "#efa056"
DARK = "#38212a"


def wash(top, bottom, a, b):
    g = QLinearGradient(0, top, 0, bottom)
    g.setColorAt(0, QColor(a))
    g.setColorAt(1, QColor(b))
    return g


class Drawing:
    def __init__(self, painter):
        self.p = painter

    def fill(self, path, color, edge, width):
        if color:
            self.p.fillPath(path, QColor(color) if isinstance(color, str) else color)
        if edge:
            pen = QPen(QColor(edge), width)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            self.p.strokePath(path, pen)

    def oval(self, x, y, rx, ry, color, edge=None, width=5):
        path = QPainterPath()
        path.addEllipse(QPointF(x, y), rx, ry)
        self.fill(path, color, edge, width)

    def curve(self, color, x, y, *parts, edge=INK, width=5):
        path = QPainterPath(QPointF(x, y))
        for part in parts:
            if len(part) == 2:
                path.lineTo(*part)
            elif len(part) == 4:
                path.quadTo(*part)
            else:
                path.cubicTo(*part)
        if color:
            path.closeSubpath()
        self.fill(path, color, edge, width)
        return path

    def ear(self, sign, lift):
        self.p.save()
        self.p.scale(sign, 1)
        self.p.translate(62, -46)
        self.p.rotate(lift)
        self.curve(wash(-70, 25, "#d87940", GOLD), -38, 0,
                   (-19, -31, 18, -69, 30, -61), (46, -51, 44, 2, 20, 28))
        self.curve(wash(-47, 6, "#ffbdac", "#e07668"), -17, -5,
                   (-3, -21, 17, -46, 23, -44), (32, -43, 27, -2, 14, 12),
                   (8, 2), (3, 6), edge="#b65d3a", width=3)
        self.p.restore()

    def eye(self, x, y, openness, gaze, size):
        self.p.save()
        self.p.translate(x, y)
        self.p.scale(size, 1)
        self.oval(0, -24, 10, 5, "#ffe0aa")
        if openness <= 0:
            self.curve(None, -14, 2, (0, 2 + (13*openness or 10), 14, 1), edge=DARK, width=6)
        else:
            self.p.scale(1, openness)
            self.oval(0, 0, 16, 19, "#fffbf1", INK, 3)
            self.oval(gaze, 0, 14, 18, wash(-5, 18, "#2f1a20", "#aa562c"), DARK, 3)
            self.oval(gaze, -2, 11, 12, "#291920")
            self.oval(gaze-5, -7, 5.6, 6, "white")
            self.oval(gaze+6, 7, 2.8, 3, "#fff6cd")
        self.p.restore()

    def head(self, x, y, angle, side, blink, gaze, happy, flick):
        p = self.p
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        p.save()
        if abs(angle) > 10:
            p.scale(1, .87)
        p.save()
        p.translate(-55*side, 0)
        self.ear(1, flick)
        p.restore()
        self.ear(-1, -flick)
        p.restore()
        mask = self.curve(wash(-74, 46, "#ffca77", "#e47b37"), -96, 6,
                          (-96, -46, -64, -75, 0, -75), (64, -75, 96, -46, 96, 6),
                          (105, 24), (99, 24), (111, 55, 54, 78, 0, 77),
                          (-54, 78, -111, 55, -99, 24), (-105, 24), edge=None)
        p.save()
        p.setClipPath(mask)
        p.translate(side*47+6, 0)
        self.curve(wash(36, 78, CREAM, "#f7d8ad"), -160, 4,
                   (-94, 7, -59, 52, -24, 18), (-9, 4, -10, -46, 0, -63),
                   (12, -43, 11, 6, 24, 18), (57, 53, 79, -2, 119, 12),
                   (120, 90), (-160, 90), edge=None)
        for sign in (-1, 1):
            if sign > 0 and side >= .9:
                continue
            self.oval(sign*55, 20, 16, 9, "#ffb18a")
            self.eye(sign*(42-6*side), -6, blink, gaze, 1-max(0, sign*side)*.34)
        p.restore()
        self.fill(mask, None, INK, 5)
        p.translate(9+side*61, 0)
        if side:
            self.oval(1, 31, 39, 29, CREAM, INK if side >= .9 else None, 4)
            self.oval(-11, 30, 34, 30, CREAM)
        if happy:
            self.curve(DARK, -19, 39, (0, 34), (20, 39), (16, 77, -16, 77, -19, 39),
                       edge=DARK, width=4)
            self.curve("#ff8589", -12, 52, (1, 46, 12, 52), (12, 77, -12, 77, -12, 52),
                       edge="#a23e46", width=2)
        self.curve(CREAM, -25, 37, (-22, 47, -6, 48, 0, 36),
                   (5, 48, 22, 47, 25, 37), edge=None)
        self.curve(None, -25, 37, (-22, 47, -6, 48, 0, 36),
                   (5, 48, 22, 47, 25, 37), edge=DARK, width=4)
        self.curve(None, 0, 19, (0, 36), edge=DARK, width=4)
        p.translate(0, -10)
        self.curve(DARK, -16, 18, (-16, 8, 16, 8, 16, 18),
                   (16, 24, 6, 31, 0, 31), (-6, 31, -16, 24, -16, 18), edge=None)
        self.oval(-5, 16, 6, 2.7, "#ae8580")
        p.restore()

    def paw(self, x, floor, far=False):
        self.oval(x, floor-17, 30, 17, "#e8c49e" if far else CREAM, INK)
        for dx in (-9, 8):
            self.curve(None, x+dx, floor-2, (x+dx-1, floor-8, x+dx+2, floor-11),
                       edge="#ac7250", width=3)

    def leg(self, x, y, foot, floor, far=False):
        path = self.curve(wash(y, floor-13, "#c46a37" if far else GOLD,
                        "#e5b687" if far else CREAM), x-32, y,
                   (x-34, y+47, foot-30, floor-60, foot-24, floor-15),
                   (foot+18, floor-14), (foot+17, floor-55, x+30, y+52, x+32, y),
                   (x+32, y-30, x-33, y-30, x-32, y), edge=None)
        self.p.save()
        self.p.setClipRect(0, round(y+6), 484, 380)
        self.fill(path, None, INK, 5)
        self.p.restore()
        self.paw(foot, floor, far)

    def tail(self, x, y, tilt):
        self.p.save()
        self.p.translate(x, y)
        self.p.rotate(tilt)
        self.curve(GOLD, 0, 28, (-44, 29, -78, -10, -67, -60),
                   (-51, -36, -25, -45, 11, -13))
        self.curve(CREAM, -65, -53, (-68, -39, -65, -22, -58, -11),
                   (-48, -26), (-45, -18), (-34, -35), (-47, -38, -56, -42, -65, -53),
                   edge=None)
        self.p.restore()

    def stride(self, state, i):
        running = state == "run"
        moving = state in ("walk", "run")
        phase = (i-2)*pi/6
        bounce = POSES[state][i][1]*3-66 if moving else 0
        y = 234 + bounce*.55
        self.tail(99, y-7, 16*sin(phase) if moving else 0)

        def step(front, far):
            hip = (302 if front else 123) + (13 if far else -8)
            if moving:
                t = phase + (pi if front == far else 0)
                foot = hip + (68 if running else 46)*cos(t)
                # Keep each toe in its own interpolation region.
                foot = max(263, foot) if front else min(166, foot)
                lift = max(0, -sin(t))*(62 if running else 38)
                if running:
                    lift += max(0, cos(phase+1.7))*13
                # Forepaw plant compensates for the engine's lateral body
                # shift and world travel at contact keys 2, 3 and 4.
                if front and not far and 2 <= i <= 4:
                    foot = ((356, 304, 286) if running else (340, 338.5, 338))[i-2]
                    lift = 0
            else:
                foot, lift = hip + (14 if far else -4), 0
            self.leg(hip, y+6, foot, 370-13*far-lift, far)

        step(False, True)
        step(True, True)
        self.oval(211, y, 149, 81, wash(y-81, y+68, "#ffc16d", "#d87a39"), INK)
        self.oval(278, y+4, 76, 68, CREAM)
        step(False, False)
        step(True, False)

    def sit(self, state, i, shift):
        drag = state == "drag"
        self.tail(176+shift, 312, 18*sin(2*i) if state != "look" else 0)
        self.oval(245+shift, 265, 87, 95, wash(193, 347, GOLD, "#cc6834"), INK)
        for sign in (-1, 1):
            x = 245 + shift + sign*68
            self.oval(x, 304, 43, 53, GOLD, INK)
            self.paw(x+7*sign, 361-12*drag)
        self.oval(247+shift, 244, 69, 84, wash(201, 314, "#f2c998", CREAM))
        self.curve(CREAM, 198, 218, (236, 232, 271, 231, 296, 218),
                   (292, 248, 266, 265, 247, 280), (227, 264, 204, 249, 198, 218),
                   edge=None)
        for sign in (-1, 1):
            x = 247 + shift + sign*38
            lift = (44+sign*11*(-1)**i if drag else
                    70 if state == "shake" and sign == (-1)**i else 0)
            self.leg(x, 263-lift*.4, x+sign*(6+lift*.32), 371-lift)

    def rest(self, nap):
        self.tail(112, 283, 15)
        self.oval(196, 284, 127, 84, wash(200, 350, "#ffc470", "#df783d"), INK)
        self.oval(137, 309, 64, 53, GOLD, INK)
        self.paw(158, 368)
        for x in (233, 349):
            self.leg(x-20, 288 if nap else 267, x, 371)

    def draw(self, state, i):
        if state == "pivot":
            state, i = "rise", 4-i
        hx, hy, _, _, roll, side = POSES[state][i]
        x, y = hx*3+5, hy*3+74
        nap = state == "sleep" or (state, i) in (("dozy", 1), ("settle", 4))
        if nap or (hx, hy) in ((96, 46), (103, 56)):
            self.rest(nap)
            if nap:
                y += 12
            elif (state, i) == ("settle", 3):
                y += 16
        elif side:
            self.stride(state, i)
            if (state, i) == ("rise", 3):
                x -= 24
        else:
            self.sit(state, i, 22 if hx == 96 else 0)
        turn = 1 if side else .36 if hx == 96 else 0
        gaze = 0
        if state == "look":
            x = 245
            turn = .12*i
            gaze = i
        elif (state, i) == ("rise", 1):
            turn = .46
        blink = 1
        if state == "idle":
            blink = (1, .42, 0, 1, 1, 1, 1, .84)[i]
            gaze = (0, 0, 0, 0, -2, 2, -1, 2)[i]
        if state == "pet":
            blink = (-1, .45, 0, -1, -1, -1, 1)[i]
        if state in ("sleep", "dozy", "settle", "eat", "bath"):
            blink = -1 if state == "bath" else 0 if nap or state == "eat" else .36
        happy = state in ("excited", "run", "pet", "bath", "shake") or (
            state in ("hungry", "play", "eat") and i == 1)
        flick = 6*sin(i*pi/3) if state in ("walk", "run") else 4 if i and state != "look" else 0
        self.head(x, y, roll, turn, blink, gaze, happy, flick)
        if state == "bath":
            for j, (dx, dy, r) in enumerate(((-97, 83, 21), (-63, 89, 24), (79, 77, 28),
                                               (105, 47, 14), (-128, -21, 13), (126, -55, 21))):
                bx, by = x+dx, y+dy-i*(j+1)*3
                self.oval(bx, by, r, r, "#bcdbf8ff", "#6198b2", 3)
                self.oval(bx-r*.3, by-r*.4, r*.22, r*.2, "white")
        if state in ("catch", "play"):
            from yuanyuan.engine.decor import draw_ball
            bx, by = ((352, 334), (413, 208), (311, 201), (255, 194))[i] if state == "catch" else (
                (255, 194) if i == 0 else (254, 326))
            self.p.save()
            self.p.translate(bx, by)
            if state == "catch" or not i:
                lip = QPainterPath(QPointF(-56, -30))
                lip.cubicTo(-15, -30, -6, -14, 0, -28)
                lip.quadTo(9, -16, 56, -32)
                lip.lineTo(56, 55)
                lip.lineTo(-56, 55)
                self.p.setClipPath(lip)
            self.p.scale(2.8, 2.8)
            self.p.translate(-214, -76)
            draw_ball(self.p)
            self.p.restore()


def render_sprites(folder: Path):
    """Write the complete set of transparent 484 × 380 PNG frames."""
    for state, anchors in POSES.items():
        dest = folder / "sprites" / state
        dest.mkdir(parents=True, exist_ok=True)
        for i in range(len(anchors)):
            image = QImage(484, 380, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = QPainter(image)
            try:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                Drawing(p).draw(state, i)
            finally:
                p.end()
            path = dest / f"{i:02d}.png"
            if not image.save(str(path), "PNG"):
                raise OSError(f"Can't save {path}")
