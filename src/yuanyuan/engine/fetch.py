"""一颗不会抢焦点、不会挡住鼠标的小皮球。"""
import math
import sys

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QWidget

from .decor import draw_ball


class FetchBall(QWidget):
    def __init__(self):
        flags = Qt.WindowType
        super().__init__(None, flags.Tool | flags.FramelessWindowHint | flags.WindowStaysOnTopHint
                         | flags.WindowTransparentForInput | flags.WindowDoesNotAcceptFocus
                         | flags.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFixedSize(26, 26)
        self.diameter = 26
        self.angle = 0
        self.from_corner = False

    def toss(self, screen, origin, target, height, now, *, from_corner=False):
        self.start, self.end, self.floor, self.t0 = origin, target, screen.bottom()+1, now
        self.from_corner = from_corner
        self.height0 = self.diameter*.25 if from_corner else height*.40
        size = max(26, self.diameter+2)
        self.setFixedSize(size, size)
        self.step(now)
        self.show()

    def step(self, now):
        elapsed = max(0., now - self.t0)
        # 第一次抛起后两次衰减反弹；水平速度逐渐归零。
        y = 0
        for start, duration, apex in [(0, .67, 67), (.67, .37, 24), (1.04, .21, 7)]:
            u = (elapsed-start)/duration
            if 0 <= u < 1:
                y = 4 * apex * u * (1-u) + (self.height0 * (1-u) if not start else 0)
                break
        distance = (self.end-self.start) * (1 - max(0., 1-elapsed/1.52)**2)
        self.angle = math.degrees(distance/12)
        radius = self.width()/2
        self.move(round(self.start+distance-radius), round(self.floor-radius-self.diameter/2-y))
        self.update()
        return elapsed

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2, self.height()/2)
        if self.from_corner:
            p.rotate(self.angle)
            p.scale(self.diameter/32, self.diameter/32)
            p.translate(-214, -76)
            draw_ball(p)
            return
        p.scale(self.diameter/26,self.diameter/26)
        p.translate(-13,-13)
        g = QRadialGradient(9, 7, 20)
        g.setColorAt(0, QColor("#ff9c68"))
        g.setColorAt(1, QColor("#be4122"))
        p.setPen(QPen(QColor("#8b391e"), 1))
        p.setBrush(g)
        p.drawEllipse(QPointF(13, 13), 12, 12)
        p.translate(13, 13)
        p.rotate(self.angle)
        p.setPen(QPen(QColor("#79351f"), 1.4))
        p.drawLine(-12, 0, 12, 0)
        p.drawLine(0, -12, 0, 12)
        p.drawArc(-17, -10, 11, 20, -85*16, 170*16)
        p.drawArc(6, -10, 11, 20, 95*16, 170*16)
