"""临时的抛球手柄。只接收球上的按压及其后 Qt 自动捕获的拖动。"""
from collections import deque
import sys
import time

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .decor import draw_ball


def _setup(widget):
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    if sys.platform == "darwin":
        widget.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)


_FLAGS = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
          Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)


class _Guide(QWidget):
    """A click-through hint or aiming reticle, separate from the draggable hit area."""

    def __init__(self, owner):
        super().__init__(owner, _FLAGS | Qt.WindowType.WindowTransparentForInput |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        _setup(self)
        self.text = ""

    def hint(self, geo, pos, radius, text, pet_top):
        self.text = text
        font = self.font()
        font.setPixelSize(12)
        self.setFont(font)
        w = min(geo.width(), self.fontMetrics().horizontalAdvance(text) + 26)
        x = max(geo.left(), min(pos.x() - w//2, geo.right()+1-w))
        y = min(pos.y() - radius - 38, pet_top - 38)
        if y < geo.top():
            y = max(geo.top(), min(geo.bottom()-29, pos.y() + radius + 5))
        self.setGeometry(x, y, w, 30)
        self.show()
        self.update()

    def aim(self, geo, pos, target):
        self.text = ""
        self.start = pos
        self.end = QPoint(target, geo.bottom()-10)
        bounds = QRect(pos, self.end).normalized().adjusted(-17, -10, 17, 10)
        self.setGeometry(bounds.intersected(geo))
        self.show()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        ink = QColor("#e52d5147")
        cream = QColor("#fffae9")
        if self.text:
            p.setBrush(ink)
            p.drawRoundedRect(QRectF(self.rect()), 15, 15)
            p.setPen(cream)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)
        else:
            # Mark horizontal drift below the ball and the landing zone on the floor.
            # No predicted arc: the actual ball can bounce more than once.
            p.translate(-self.pos())
            dx = self.end.x() - self.start.x()
            count = abs(dx)//15
            p.setPen(QPen(ink, 1.5))
            p.setBrush(cream)
            for i in range(1, count):
                point = QPointF(self.start.x()+dx*i/count, min(self.end.y(), self.start.y()+25))
                p.drawEllipse(point, 2.8, 2.8)
            p.setPen(QPen(cream, 2))
            p.setBrush(ink)
            p.drawEllipse(QPointF(self.end), 14, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffad49"))
            p.drawEllipse(QPointF(self.end), 6, 3)
        p.end()


class ThrowToy(QWidget):
    thrown = pyqtSignal(QPoint, int)
    cancelled = pyqtSignal()

    def __init__(self):
        super().__init__(None, _FLAGS)
        _setup(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("小皮球，按住拖动，松手抛出，右键取消")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._guide = _Guide(self)
        self._samples = deque(maxlen=48)
        self._press = None
        self._dragging = False
        self._roll = None
        self._diameter = 26
        self.limit_target = lambda x: x

    @property
    def dragging(self):
        # Hold the timeout from the initial press, even before dragging.
        return self._press is not None

    def present(self, geo: QRect, center: QPoint, diameter: int, *, pet_rect=None):
        self.hide()
        self._area = QRect(geo)
        self._pet_top = pet_rect.top() if pet_rect is not None else geo.bottom()
        self._diameter = max(12, min(80, round(diameter)))
        self._radius = max(21, self._diameter//2 + 8)
        self.setFixedSize(2*self._radius, 2*self._radius)
        side = 1 if center.x() <= geo.center().x() else -1
        offset = max(64, round(3.2*self._diameter))
        if pet_rect is not None:
            offset = pet_rect.width()//2+self._radius+6
        self._place(center + QPoint(side*offset, round(.95*self._diameter)))
        self.show()
        self._hint("按住拖动，松手扔球  ·  右键取消")

    def deliver(self, mouth, now):
        # Keep the handle live as the ball rolls out of the pet's mouth.
        self._guide.hide()
        self._roll = mouth, self._pos, now
        self._place(mouth)

    def roll(self, now):
        if not self._roll:
            return
        start, end, t0 = self._roll
        u = min(1., max(0., (now-t0)/.38))
        x = start.x()+(end.x()-start.x())*u*(2-u)
        y = start.y()+(end.y()-start.y())*min(1., (u/.58)**2)
        if u > .58:
            y -= 5*4*(u-.58)*(1-u)/.42**2
        self._place(QPoint(round(x), round(y)))
        if u >= 1:
            self._roll = None
            self._hint("再扔一次？  ·  右键收起")

    def _hint(self, text):
        self._guide.hint(self._area, self._pos, self._radius, text, self._pet_top)

    def _place(self, pos):
        bounds = self._area.adjusted(self._radius, self._radius, -self._radius, -self._radius)
        self._pos = (QPoint(max(bounds.left(), min(pos.x(), bounds.right())),
                            max(bounds.top(), min(pos.y(), bounds.bottom())))
                     if bounds.isValid() else self._area.center())
        self.move(self._pos - QPoint(self._radius, self._radius))

    def _reset(self):
        self._guide.hide()
        self._samples.clear()
        self._press = None
        self._roll = None
        self._dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def hideEvent(self, event):
        self._reset()
        super().hideEvent(event)

    def _cancel(self):
        self.hide()
        self.cancelled.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
        elif event.button() == Qt.MouseButton.LeftButton:
            self._roll = None
            self._press = event.globalPosition().toPoint()
            self._offset = self._pos - self._press
            self._samples.clear()
            self._samples.append((time.monotonic(), self._pos.x()))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()

    def _track(self, pos):
        if not self._dragging and (pos-self._press).manhattanLength() < 6:
            return None
        self._dragging = True
        self._place(pos + self._offset)
        now = time.monotonic()
        self._samples.append((now, self._pos.x()))
        while len(self._samples) > 1 and now-self._samples[0][0] > .12:
            self._samples.popleft()
        start, x = self._samples[0]
        speed = (self._pos.x()-x)/max(.035, now-start)
        drift = round(max(-300, min(300, speed*.18)))
        target = self._pos.x()+drift
        margin = self._diameter//2+2
        target = max(self._area.left()+margin, min(self._area.right()-margin, target))
        return self.limit_target(target)

    def mouseMoveEvent(self, event):
        if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            target = self._track(event.globalPosition().toPoint())
            if target is not None:
                self._guide.aim(self._area, self._pos, target)

    def mouseReleaseEvent(self, event):
        if self._press is None or event.button() != Qt.MouseButton.LeftButton:
            return
        target = self._track(event.globalPosition().toPoint())
        if target is None:
            self._reset()
            self._hint("拖远一点再松手，甩得快就飞得远")
            self.update()
            return
        release = self._pos
        self.hide()
        self.thrown.emit(release, target)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self._radius, self._radius)
        p.setPen(QPen(QColor("#eafff6db"), 2))
        p.setBrush(QColor("#48345642"))
        r = self._diameter/2 + (3 if self._press is not None else 5)
        p.drawEllipse(QPointF(), r, r)
        p.scale(self._diameter/32, self._diameter/32)
        p.translate(-214, -76)
        draw_ball(p)
        p.end()
