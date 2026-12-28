"""Real Qt pointer events, no cursor movement, storage or external services."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from yuanyuan.engine.throw_toy import ThrowToy

app = QApplication([])
toy = ThrowToy()
geo = app.primaryScreen().availableGeometry()
throws, cancellations = [], []
toy.thrown.connect(lambda p, x: throws.append((p, x)))
toy.cancelled.connect(lambda: cancellations.append(True))
left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton


def event(kind, pos, button=none, buttons=left):
    ev = QMouseEvent(kind, QPointF(toy.mapFromGlobal(pos)), QPointF(pos),
                     button, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(toy, ev)


def start():
    toy.present(geo, geo.center(), 26)
    app.processEvents()
    assert toy.isVisible() and toy._guide.isVisible()
    assert toy._guide.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert not toy.grab().isNull()
    return toy._pos


pos = start()
QTest.mouseClick(toy, left)
assert not throws and toy._guide.isVisible() and "甩" in toy._guide.text
QTest.mouseClick(toy, Qt.MouseButton.RightButton)
assert not toy.isVisible() and not toy._guide.isVisible() and len(cancellations) == 1
start()
QTest.keyClick(toy, Qt.Key.Key_Escape)
assert len(cancellations) == 2 and not toy.isVisible()
press = QEvent.Type.MouseButtonPress
move = QEvent.Type.MouseMove
release = QEvent.Type.MouseButtonRelease
for direction in (-1, 1):
    for delay in (.01, .25):
        pos = start()
        drag = pos + QPoint(52*direction, -48)
        with patch("yuanyuan.engine.throw_toy.time.monotonic", side_effect=[1, 1.04, 1.04+delay]):
            event(press, pos, left)
            event(move, drag)
            assert toy._dragging and toy._guide.end.x() != drag.x()
            assert not toy._guide.grab().isNull()
            event(release, drag, left, none)
        point, x = throws[-1]
        assert point == drag and geo.left() < x < geo.right()
        assert (x-point.x())*direction > 0 if delay < .1 else x == point.x()
        assert not toy.isVisible() and not toy._guide.isVisible() and not toy._samples

pos = start()
toy.limit_target = lambda x: geo.center().x()
event(press, pos, left)
assert toy.dragging
event(move, pos-QPoint(45, 35))
assert toy._guide.end.x() == geo.center().x()
toy.hide()
assert not toy.dragging
toy.limit_target = lambda x: x
event(release, pos, left, none)
assert len(throws) == 4 and len(cancellations) == 2 and not toy._guide.isVisible()
geo = QRect(-1920, -50, 1920, 1024)
pos = start()
event(press, pos, left)
event(release, QPoint(300, -500), left, none)
assert len(throws) == 5 and geo.contains(throws[-1][0]) and geo.left() < throws[-1][1] < geo.right()
print("✓ 抛球轻点提示、右键和 Esc 取消、左右甩动与停手、隐藏打断、负坐标和跨屏限制")
