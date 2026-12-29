"""Exercise the real Qt scene and pet with a simulated idle clock and isolated data."""
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
from PyQt6.QtCore import Qt, QRect
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.animator import StateMachine
from yuanyuan.engine.corner import KEY, Layout, LivingCorner, furniture, placement
from yuanyuan.engine.corner_dialog import CornerDialog
from yuanyuan.engine.outfit import Outfit, decorate
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.life.save import Save
from yuanyuan.sense.focus import FocusTimer


def main(tmp):
    app = QApplication([])
    path = Path(tmp) / "pet.db"
    save = Save(path)
    assert Layout.read(save) == Layout()
    save.set(KEY, {"side": [], "rug": 0, "toy": "false", "theme": "invalid"})
    assert Layout.read(save) == Layout()
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    outfit = Outfit("bow", "bell", "berry", "knit", "lake")
    frames = {name: [decorate(QPixmap(str(p)), name, i, outfit).scaledToWidth(
        150, Qt.TransformationMode.SmoothTransformation) for i, p in enumerate(st.frame_paths)]
        for name, st in pack.states.items()}
    now = 1000.
    full = busy = False
    with patch("time.monotonic", lambda: now), patch("yuanyuan.engine.animator._local_hour", return_value=10):
        sm = StateMachine(pack, frames, lambda: {"hunger": 70, "mood": 60})
        sm.focus = FocusTimer()
        pet = PetWindow(pack, sm, focus=sm.focus)
        pet.restore_position(app.primaryScreen())
        pet.show()
        corner = LivingCorner(pet, save, lambda: full, lambda: busy)
        sm._decision_timer.stop()
        pet._anim_timer.stop()
        app.processEvents()
        geo = pet._current_geo()

        def advance(seconds):
            nonlocal now
            for _ in range(round(seconds*30)):
                now += 1/30
                sm._tick()
                pet._tick()

        advance(2)
        assert not corner.isVisible()
        assert corner.windowFlags() & Qt.WindowType.WindowTransparentForInput
        assert corner.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
        dialog = CornerDialog(corner, outfit)
        dialog.show()
        app.processEvents()
        dialog.buttons["theme", "blue"].click()
        dialog.buttons["side", "left"].click()
        dialog.checks["toy"].click()
        assert not dialog.checks["autoplay"].isEnabled()
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        assert not dialog.isVisible() and corner.settings == Layout()
        dialog = CornerDialog(corner, outfit)
        dialog.show()
        app.processEvents()
        dialog.buttons["mode", "pin"].click()
        dialog.buttons["side", "left"].click()
        dialog.buttons["theme", "peach"].click()
        if len(sys.argv) > 1:
            assert dialog.grab().save(sys.argv[1])
        save._conn.execute("PRAGMA query_only=ON")
        dialog.apply.click()
        assert dialog.isVisible() and "未能保存" in dialog.note.text() and not corner.isVisible()
        save._conn.execute("PRAGMA query_only=OFF")
        dialog.apply.click()
        assert not dialog.isVisible() and corner.isVisible()
        assert not corner.grab().isNull()
        pinned = Layout(mode="pin", side="left", theme="peach")
        assert corner.settings == pinned
        save.close()
        save = Save(path)
        corner.save = save
        assert Layout.read(save) == pinned
        print("通过：预览取消、只读重试、设置重启、穿透和不抢焦点")

        for area in (geo, QRect(-1440, -500, 1440, 811), QRect(0, 0, 350, 350)):
            for width in (95, 115, 150, 183):
                for side in ("left", "right"):
                    rect, x, toy = placement(area, width, side)
                    assert area.contains(rect) and rect.left() < toy < rect.right()
                    assert area.left() <= x <= area.right()+1-width

        full = True
        pet._tick()
        assert not corner.isVisible()
        full = False
        sm.focus.restore({"deadline": sm.focus.now()+200}, sm.focus.now())
        pet._tick()
        assert not corner.isVisible() and not corner.idle(now-80, 80)
        assert sm.focus.pause(sm.focus.now())
        pet._tick()
        assert not corner.isVisible()
        sm.focus.cancel()
        pet._tick()
        assert corner.isVisible()
        pet.hide()
        assert not corner.isVisible()
        pet.show()
        pet.set_roaming(False)
        assert not corner.idle(now-81, 81) and not corner.idle(now-125, 125)
        pet.go_home()
        advance(1)
        assert corner.docked and sm.current == "sleep" and pet.x() == geo.left()+24
        assert pet.geometry().bottom() < geo.bottom()
        pet.apply_size(115, 90)
        pet._tick()
        assert pet.x() == geo.left()+24
        pet.apply_size(150, 118)
        corner.commit(Layout())
        pet._tick()
        assert pet.x() == geo.right()+1-pet.width()-24
        sm.on_event("click")
        advance(1)
        assert sm.current == "idle" and not corner.isVisible()
        print("通过：屏幕边界、缩放、召回、静默、全屏、专注、手动回窝和唤醒")

        pet.set_roaming(True)
        pet.move(geo.right()-pet.width()-155, pet.y())
        busy = True
        assert not corner.idle(now-80, 80)
        busy = False
        corner.commit(Layout(toy=False))
        assert not corner.idle(now-80, 80)
        corner.commit(Layout(autoplay=False))
        assert not corner.idle(now-80, 80)
        corner.commit(Layout())
        for hour in (12, 13, 22, 0, 5):
            with patch("yuanyuan.engine.animator._local_hour", return_value=hour):
                assert not corner.idle(now-75, 75) and not corner.trip
        print("通过：午休和夜间不自动玩球，白天恢复原有时段")
        sm._last_interaction = now-75
        sm._last_auto = now-4
        since = sm._last_interaction
        advance(.1)
        assert corner.trip == "toy" and corner.isVisible()
        for _ in range(70):
            advance(1/30)
            if pet.ball.isVisible():
                break
        assert pet.ball.isVisible() and corner.chasing
        assert pet.ball.start == placement(geo, pet.width(), "right")[2]
        advance(.1)
        assert not corner.toy_visible and pet.ball.from_corner
        def furniture_frame(settings, show_ball):
            frame = QPixmap(260, 100)
            frame.fill(Qt.GlobalColor.transparent)
            painter = QPainter(frame)
            furniture(painter, settings, show_ball)
            painter.end()
            return frame.toImage()
        assert furniture_frame(Layout(), False) != furniture_frame(Layout(toy=False), False)
        assert furniture_frame(Layout(), False) != furniture_frame(Layout(), True)
        advance(1.8)
        assert not pet.ball.isVisible() and sm.current == "play"
        advance(3.3)
        assert sm._last_interaction == since and not corner.isVisible()
        assert not corner.idle(since, 90)
        sm._last_interaction = now-122
        sm._last_auto = now-4
        advance(3)
        assert sm.current == "dozy" and corner.isVisible() and corner.docked
        now += 60
        advance(1)
        assert sm.current == "sleep" and corner.docked
        print("通过：自主寻球、追球、无重复球、冷却、不重置睡眠时钟、回窝打盹和睡着")

        pet.restore_position(app.primaryScreen())
        advance(.4)
        assert not corner.docked and pet.x() == geo.center().x()-pet.width()//2
        sm.on_event("click")
        advance(1)
        pet.move(geo.right()-pet.width()-85, pet.y())
        pet.return_home("bedtime")
        advance(2)
        assert sm.current == "sleep" and sm._behavior_until is None and corner.docked
        sm.on_event("click")
        advance(1)
        assert corner.idle(now-71, 71)
        advance(.1)
        assert pet.ball.isVisible()
        full = True
        advance(.1)
        assert not pet.ball.isVisible() and not corner.isVisible() and sm.current == "idle"
        full = False
        pet.move(geo.left()+90, pet.y())
        pet.return_home()
        advance(.1)
        sm.on_event("drag_start")
        assert not corner.trip and pet._home_x is None
        sm.on_event("drag_end")
        pet.return_home()
        advance(.1)
        corner.commit(replace(pinned, mode="off"))
        assert not corner.isVisible() and sm.current == "idle" and not corner.idle(now-130, 130)
        pet.hide()
        save.close()
        print("通过：拖动中断和收起取消")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ[EDITION.env("PROFILE")] = tmp
        main(tmp)
