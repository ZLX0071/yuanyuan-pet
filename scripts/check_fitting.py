"""Drive the real panel, tray, live sprite and scaling under a fresh profile."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon


def exercise():
    from yuanyuan import app
    from yuanyuan.engine.companion import CompanionPanel
    from yuanyuan.engine.wardrobe import Wardrobe
    from yuanyuan.engine.corner_dialog import CornerDialog
    from yuanyuan.engine.arrangement import Arrangement
    from yuanyuan.engine.corner import Layout

    def drive():
        qt = QApplication.instance()
        panel = next(w for w in qt.topLevelWidgets() if isinstance(w, CompanionPanel))
        pet = panel.window
        tray = qt.findChild(QSystemTrayIcon)
        menu = {a.text(): a for a in tray.contextMenu().actions()}
        lifestyle = {a.text(): a for a in menu["衣橱与生活"].menu().actions()}
        submenu = menu["日常动作"].menu()
        toggle = next(a for a in submenu.actions() if a.text().startswith("细微动作"))
        assert toggle.isChecked() and pet.sm.subtle_motion
        toggle.trigger()
        assert not pet.sm.subtle_motion and pet.corner.save.get("subtle_motion.v1") is False
        with patch.object(pet.corner.save, "set", side_effect=OSError("readonly")):
            toggle.trigger()
            assert pet.sm.subtle_motion and pet.corner.save.get("subtle_motion.v1") is False
        toggle.trigger()
        toggle.trigger()
        assert pet.sm.subtle_motion and pet.corner.save.get("subtle_motion.v1") is True
        hero = panel.hero.toImage()
        before = pet.sm.pixmaps["idle"][0].toImage()
        menu["打开陪伴面板"].trigger()
        QTest.qWait(60)
        assert panel.buttons["wardrobe"].isVisible()
        if len(sys.argv) > 1:
            assert panel.grab().save(str(Path(sys.argv[1]) / "panel.png"))
        def corner_dialog():
            return next(w for w in qt.topLevelWidgets() if isinstance(w, CornerDialog) and w.isVisible())

        panel.more.click()
        assert panel.buttons["corner"].isVisible()
        panel.buttons["corner"].click()
        QTest.qWait(60)
        corner_dialog().buttons["mode", "pin"].click()
        def move_bowl():
            editor = qt.activeModalWidget()
            if isinstance(editor, Arrangement):
                editor.buttons["water"].click()
                QTest.mouseClick(editor.board, Qt.MouseButton.LeftButton,
                                 pos=editor.board.area().center())
                editor.apply.click()

        QTimer.singleShot(100, move_bowl)
        corner_dialog().arrange.click()
        assert "water" in corner_dialog().draft.positions and not pet.corner.settings.positions
        corner_dialog().apply.click()
        assert Layout.read(pet.corner.save) == pet.corner.settings
        assert "water" in pet.corner.settings.positions
        assert pet.corner.isVisible()
        lifestyle["生活角…"].trigger()
        assert corner_dialog().draft.mode == "pin"
        pet.actions["toggle_silent"]()
        assert not pet.isVisible() and not pet.corner.isVisible()
        assert not any(isinstance(w, CornerDialog) and w.isVisible() for w in qt.topLevelWidgets())
        pet.actions["toggle_silent"]()
        pet._tick()
        assert pet.corner.isVisible()
        menu["打开陪伴面板"].trigger()
        QTest.qWait(50)
        panel.buttons["wardrobe"].click()
        QTest.qWait(60)

        def visible():
            return next(w for w in qt.topLevelWidgets() if isinstance(w, Wardrobe) and w.isVisible())

        room = visible()
        room.buttons["body", "knit"].click()
        room.buttons["fabric", "grape"].click()
        room.buttons["head", "daisy"].click()
        room.buttons["neck", "bell"].click()
        room.buttons["dye", "pine"].click()
        assert pet.sm.pixmaps["idle"][0].toImage() == before
        room.apply.click()
        after = pet.sm.pixmaps["idle"][0].toImage()
        assert after != before and panel.hero.toImage() != hero
        pet.actions["resize_pet"](.36)
        lifestyle["缘缘的衣橱…"].trigger()
        assert visible().draft.head == "daisy"
        assert visible().draft.body == "knit" and visible().draft.fabric == "grape"
        assert {item.text() for item in menu["日常动作"].menu().actions()} >= {"挥爪招呼", "趴下眯眯", "歪头蹭蹭"}
        visible().reject()
        pet.actions["resize_pet"](.28)
        assert pet.sm.pixmaps["idle"][0].toImage() == after
        if len(sys.argv) > 1:
            assert panel.grab().save(str(Path(sys.argv[1]) / "panel.png"))
        panel.present()
        # Smoke mode advances a minute every second. Observe the value synchronously
        # before the next life tick can legitimately lower it.
        at_drink = []
        pet.sm.state_changed.connect(lambda old, new: at_drink.append(
            (new, pet.corner.life.hydration, pet.corner.save.get("stats")["hydration"])))
        panel.buttons["drink"].click()
        for _ in range(200):
            if any(state == "eat" for state, *_ in at_drink):
                break
            QTest.qWait(10)
        assert pet.corner.manual_water and ("eat", 100, 100) in at_drink
        from desktop_checks import wait_life_tick
        wait_life_tick(pet.corner.life, frozen=False)
        assert pet.sm.pixmaps["water"][0].toImage() != pet.sm.pixmaps["food"][0].toImage()
        pet.sm.force("idle")
        menu["日常动作"].menu().actions()[0].trigger()
        assert pet.sm.gesturing
        pet._tick()
        if len(sys.argv) > 1:
            assert pet.grab().save(str(Path(sys.argv[1]) / "pet.png"))
        qt.aboutToQuit.emit()
        return 0

    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
        assert app.main(["--smoke", "60"]) == 0
    print("托盘、陪伴面板、试穿不影响桌面、应用、缩放和点播通过")


if __name__ == "__main__":
    # Windows keeps Qt's single-instance lock open until the application process exits.
    if os.environ.get("YY_FITTING_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, **{EDITION.env("PROFILE"): folder}, YY_FITTING_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
