"""Exercise pointer-based and legacy throws without global cursor or user data."""
import math
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtWidgets import QApplication
from yuanyuan.engine.fetch import FetchBall


class Probe(FetchBall):
    # A native host may relocate windows placed on a simulated second screen.
    def move(self, x, y):
        self.rect_at_step = QRect(QPoint(x, y), self.size())

    def show(self):
        pass


app = QApplication([])
ball = Probe()
for screen in (QRect(10, 50, 900, 620), QRect(-1920, -480, 1920, 1080),
               QRect(0, -800, 320, 240)):
    for diameter in (12, 25, 48):
        ball.diameter = diameter
        for release, target in ((screen.center(), screen.left()-40),
                                (screen.topLeft()-QPoint(50, 200), screen.right()),
                                (screen.bottomRight()+QPoint(10, 10), screen.left()),
                                (screen.center(), screen.center().x())):
            ball.throw_from(screen, release, target, 2.)
            assert 0 < ball.duration < 3
            assert ball.step(1.) == 0
            radius = ball.width()//2
            pos = ball.rect_at_step
            if release == screen.center():
                assert pos.topLeft()+QPoint(radius, radius) == release
            direction = 1 if ball.end >= ball.start else -1
            for i in range(1, 161):
                elapsed = ball.duration*i/160
                assert math.isclose(ball.step(2+elapsed), elapsed)
                assert screen.contains(ball.rect_at_step)
                assert (ball.rect_at_step.x()-pos.x())*direction >= 0
                pos = ball.rect_at_step
            assert pos.x()+radius == ball.end and pos.bottom() == screen.bottom()
            ball.step(10000.)
            assert ball.rect_at_step == pos

screen = QRect(0, 0, 960, 640)
ball.throw_from(screen, QPoint(100, 400), 820, 0.)
_, first, second, rolling, _ = ball._flight
heights = []
for instant in (first, (first+second)/2, second, (second+rolling)/2, rolling):
    ball.step(instant)
    heights.append(screen.bottom()-ball.rect_at_step.bottom())
assert heights[0] == heights[2] == heights[4] == 0
assert heights[1] > heights[3] > 0 and ball.rect_at_step.x()+ball.width()//2 < ball.end
for corner in (False, True):
    ball.toss(screen, 300, 500, 120, 100., from_corner=corner)
    assert ball.duration == 1.52 and ball.from_corner == corner and ball._flight is None
    ball.step(102.)
    assert ball.rect_at_step.x()+ball.width()//2 == 500

# Check the real widget too, using only this screen's available work area.
live = FetchBall()
screen = app.primaryScreen().availableGeometry()
live.throw_from(screen, screen.center(), screen.center().x()+75, 0.)
assert live.isVisible() and live.windowFlags() & Qt.WindowType.WindowTransparentForInput
image = live.grab().toImage()
assert image.pixelColor(image.width()//2, image.height()//2).alpha() > 200
live.hide()
print("通过：鼠标抛球、两次衰减反弹、滚停、跨屏边界、跳帧、旧玩法和透明窗口")
