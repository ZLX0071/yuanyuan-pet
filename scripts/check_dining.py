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
from PyQt6.QtCore import Qt, QRect, QPoint
from PyQt6.QtGui import QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.animator import StateMachine
from yuanyuan.engine.corner import KEY, Layout, LivingCorner
from yuanyuan.engine.corner_dialog import CornerDialog
from yuanyuan.engine.outfit import Outfit, decorate
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.engine.arrangement import Arrangement
from yuanyuan.engine.floorplan import anchors, bounds
from yuanyuan.life.stats import Evolution
from yuanyuan.life.save import Save
from yuanyuan.sense.focus import FocusTimer


def main(tmp):
    app = QApplication([])
    path = Path(tmp) / "pet.db"
    save = Save(path)
    assert Layout.read(save) == Layout()
    save.set(KEY, {"side": [], "rug": 0, "toy": "false", "theme": "invalid"})
    assert Layout.read(save) == Layout()
    save.set(KEY, {"positions": {"bed": [0.5, 1], "rug": 5, "toy": [True, 0],
                                 "water": [1, -1], "food": [1, 2], "x": [1, 1]}})
    assert Layout.read(save).positions == {"bed": (.5, 1)}
    save.set(KEY, {})
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    outfit = Outfit("bow", "bell", "berry", "knit", "lake")
    frames = {name: [decorate(QPixmap(str(p)), name, i, outfit).scaledToWidth(
        150, Qt.TransformationMode.SmoothTransformation) for i, p in enumerate(st.frame_paths)]
        for name, st in pack.states.items()}
    now = 1000.
    full = busy = False
    with patch("time.monotonic", lambda: now):
        life = Evolution(pack, save)
        sm = StateMachine(pack, frames, life.as_dict)
        sm.focus = FocusTimer()
        pet = PetWindow(pack, sm, focus=sm.focus)
        pet.restore_position(app.primaryScreen())
        pet.show()
        corner = LivingCorner(pet, save, lambda: full, lambda: busy, life)
        sm._decision_timer.stop()
        pet._anim_timer.stop()
        app.processEvents()
        # Cocoa 可在弹窗关闭后更新桌面可用区域，按各次到达时的工作区核对绝对坐标。

        def advance(seconds):
            nonlocal now
            for _ in range(round(seconds*30)):
                now += 1/30
                sm._tick()
                pet._tick()

        advance(2)
        dlg = CornerDialog(corner, outfit)
        dlg.show()
        app.processEvents()
        dlg.checks["bowls"].click()
        assert not dlg.checks["automatic"].isEnabled()
        dlg.checks["bowls"].click()
        editor = Arrangement(dlg)
        editor.show()
        app.processEvents()
        board = editor.board
        pt = board.mapping()[0]["water"]-QPoint(0, 5)
        end = board.area().center()
        QTest.mousePress(board, Qt.MouseButton.LeftButton, pos=pt)
        QTest.mouseMove(board, end)
        QTest.mouseRelease(board, Qt.MouseButton.LeftButton, pos=end)
        assert board.selected == "water" and "water" in editor.draft.positions
        moved = editor.draft
        QTest.keyClick(board, Qt.Key.Key_Right)
        assert editor.draft != moved
        editor.undo.click()
        assert editor.draft == moved
        editor.reset.click()
        assert not editor.draft.positions
        editor.undo.click()
        assert editor.draft == moved
        editor.buttons["bed"].click()
        QTest.mouseClick(board, Qt.MouseButton.LeftButton, pos=end-QPoint(board.area().width()//4, 0))
        assert "bed" in editor.draft.positions
        if len(sys.argv) > 1:
            for widget, name in ((dlg, "corner"), (editor, "layout")):
                assert widget.grab().save(str(Path(sys.argv[1]) / (name+".png")))
        editor.reject()
        dlg.reject()
        assert Layout.read(save) == corner.settings == Layout()
        plan = Layout(mode="pin", positions={"water": (.28, .55), "food": (.67, .75),
                                             "bed": (.42, .52), "toy": (.33, .47)})
        for screen in (QRect(-1920, -840, 1920, 1080), QRect(0, 0, 350, 350)):
            for w in (96, 150, 183):
                for key, pt in anchors(screen, w, plan).items():
                    assert screen.contains(bounds(key, pt, w/161).adjusted(2, 2, -2, 0))
        print("通过：错误坐标、拖放、微调、撤销、复位、取消和跨屏缩放")
        life.hunger, life.hydration = 21, 12
        for option in (replace(plan, bowls=False), replace(plan, automatic=False), replace(plan, mode="off")):
            corner.commit(option)
            assert not corner.idle(now-10, 10)
        corner.commit(plan)
        pet.set_roaming(False)
        assert not corner.idle(now-10, 10)
        pet.set_roaming(True)
        busy = True
        assert not corner.idle(now-10, 10)
        busy = False
        assert corner.idle(now-10, 10)
        assert corner.trip == "water" and life.hydration == 12
        sm.focus.restore({"deadline": sm.focus.now()+200}, sm.focus.now())
        advance(.3)
        assert not corner.trip and life.hydration == 12 and not corner.isVisible()
        sm.focus.cancel()
        advance(.5)
        sm._last_interaction, sm._last_auto = now-10, now-5
        advance(.1)
        assert corner.trip == "water"
        for kind in ("water", "food"):
            for _ in range(600):
                advance(1/30)
                if corner.meal:
                    break
            assert corner.meal == kind and sm.current == "eat"
            assert (pet.x(), pet.y()+pet.height()) == corner.target(pet._current_geo(), kind)
            advance(.5)
            assert kind not in corner.scene
            assert life.hydration == 80 and life.hunger == (21 if kind == "water" else 80)
            advance(4)
        assert not life.need() and not corner.meal
        print("通过：专注中断、原地陪伴、到碗边才补给、缺水优先、饭水不重复")
        advance(2)
        assert not any(life.stock.values())
        assert life.refill("water")
        life.hydration = 0
        with patch.object(save, "set_many", side_effect=OSError("readonly")):
            pet.go_home("water")
        assert life.hydration == 0 and not corner.idle(now-10, 10)
        life.hydration = 80
        pet.go_home("toy")
        assert pet.ball.floor == anchors(pet._current_geo(), pet.width(), plan)["toy"].y()
        advance(2)
        assert sm.current == "play"
        pet.go_home()
        advance(1)
        bed = anchors(pet._current_geo(), pet.width(), plan)["bed"]
        assert pet.x() == bed.x()-pet.width()//2
        assert pet.geometry().bottom()+1 == bed.y()-round(23*pet.width()/161)
        pet.hide()
        save.close()
        reopened = Save(path)
        assert Layout.read(reopened) == plan
        assert Evolution(pack, reopened).hydration == 80
        reopened.close()
        print("通过：只读失败退避、自定义玩具与狗窝、关闭再读档")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ[EDITION.env("PROFILE")] = tmp
        main(tmp)
