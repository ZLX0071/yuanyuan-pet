"""离屏检查桌宠移动、拖动、交互和高清绘制。运行：python scripts/check_motion.py"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION

from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.animator import StateMachine
from yuanyuan.engine.pet_window import PetWindow


def main():
    app = QApplication([])
    pack = load_pack(ROOT / ("pets/demo-blob" if EDITION.community else "pets/yuanyuan"))
    pm = QPixmap(240, 200)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.GlobalColor.white)
    sm = StateMachine(pack, {name: [pm] for name in pack.states})
    seen = []
    pet = PetWindow(pack, sm, actions={"panel": lambda: seen.append("panel"),
                                     "head_pat": lambda: seen.append("pat")})
    pet.place_on(app.primaryScreen())
    pet.show()
    assert pet.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert pet.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    if sys.platform == "darwin":
        assert pet.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
    pet.go_home()
    assert (pet.width(), pet.height()) == (120, 100)
    assert sm.current == "sleep"
    pet._tick()
    assert pet._anim_timer.interval() >= 125
    assert pet.grab().toImage().pixelColor(60, 50).alpha() > 0
    pet.set_roaming(False)
    sm.force("idle")
    wander = next(b for b in pack.behaviors if b.to_state == "walk")
    assert not sm._can_fire(wander)
    pet.set_roaming(True)
    assert sm._can_fire(wander)
    pet.set_roaming(False)
    assert pet.take_walk() and sm.current == "walk"
    # 负坐标副屏，原版 0.99 px/帧截断成零。
    geo = QRect(-800, -80, 800, 600)
    pet.move(-200, 420)
    pet._walk_dir = -1
    for _ in range(30):
        pet._walk(geo, 30, 0.033)
    assert pet.x() == -229 and pet.y() == 420
    pet.move(-800, 420)
    pet._walk(geo, 30, 0.05)
    assert pet.x() == -800 and pet._walk_dir == 1
    pet._screen_name = "removed-screen"
    assert pet._current_geo() == app.primaryScreen().availableGeometry()
    pet.go_home()
    pet.contextMenuEvent(None)
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(20, 16))
    assert seen == ["panel", "pat"]
    assert pet._touch_time > 0
    before = pet.pos()
    QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=QPoint(90, 60))
    QTest.mouseMove(pet, QPoint(65, 40))
    assert pet.pos() == before - QPoint(25, 20)
    assert sm.current == "drag" and not sm.force("excited")
    QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=QPoint(90, 60))
    assert sm.current == "idle" and pet._physics.mode == "falling"
    pet.hide()
    assert not pet._anim_timer.isActive()
    print("通过：Retina、静止降频、回窝、漫步开关、手动散步、边界、多屏、面板、摸头、拖放、隐藏暂停")


if __name__ == "__main__":
    main()
