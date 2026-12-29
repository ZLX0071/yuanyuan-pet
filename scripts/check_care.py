"""Exercise real care controls, request and meal transitions with isolated data."""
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
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon


def exercise():
    from yuanyuan import app
    from yuanyuan.engine.companion import CompanionPanel
    from yuanyuan.engine.bubble import Bubble
    from yuanyuan.engine.corner import ASKED, ASK_INTERVAL, Layout, LivingCorner
    from yuanyuan.engine.pet_window import PetWindow
    from yuanyuan.engine.animator import StateMachine
    from yuanyuan.life.save import Save
    from yuanyuan.life.stats import Evolution
    from yuanyuan.engine.corner_dialog import CornerDialog
    import time

    def drive():
        qt = QApplication.instance()
        panel = next(w for w in qt.topLevelWidgets() if isinstance(w, CompanionPanel))
        bubble = next(w for w in qt.topLevelWidgets() if isinstance(w, Bubble))
        pet = panel.window
        sm, home, life = pet.sm, pet.corner, panel.life
        save = life.save
        sm._decision_timer.stop()
        pet._anim_timer.stop()
        geo = pet._current_geo()
        pet.restore_position(qt.primaryScreen())
        home.commit(Layout(mode="pin"))
        sm.force("idle")
        life.hunger = life.hydration = 10
        assert life.take_meal("food") and life.take_meal("water")
        life.hunger, life.hydration = 14, 24
        pet.move(geo.left()+4, geo.bottom()+1-pet.height())
        now = time.monotonic()

        def grab(widget, name):
            if len(sys.argv) > 1:
                assert widget.grab().save(str(Path(sys.argv[1]) / (name+".png")))

        def advance(n):
            nonlocal now
            for _ in range(n):
                now += 1/30
                sm._tick()
                pet._tick()

        with patch("time.monotonic", lambda: now):
            home.commit(Layout(seek=False))
            assert not home.idle(now-10, 10)
            home.commit(Layout(mode="pin"))
            with patch.object(home, "fullscreen", return_value=True):
                assert not home.idle(now-10, 10)
            pet.set_roaming(False)
            assert not home.idle(now-10, 10)
            pet.set_roaming(True)
            assert home.idle(now-10, 10)
            assert home.trip == "request"
            advance(6)
            sm.on_event("drag_start")
            assert not home.trip and not home.asking and not save.get(ASKED)
            sm.on_event("drag_end")
            sm.force("idle")
            sm._last_interaction = now-10
            sm._last_auto = now-5
            for _ in range(1000):
                advance(1)
                if home.asking:
                    break
            assert home.asking == "food" and bubble.isVisible()
            assert abs(pet.x()+pet.width()//2-geo.center().x()) <= 1
            assert "添粮" in bubble._label.text()
            assert save.get(ASKED) and not home.can_ask()
            with patch("time.time", return_value=save.get(ASKED)+ASK_INTERVAL):
                assert home.can_ask()
            advance(15)
            grab(bubble, "request")
            grab(home, "empty")
            empty = home.grab().toImage()
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
            assert panel.isVisible() and not bubble.isVisible()
            assert all(b.isEnabled() for b in panel.supplies.values())
            grab(panel, "care")
            before = life.as_dict()
            with patch.object(save, "set_many", side_effect=OSError("read only")):
                panel.supplies["food"].click()
                assert "未保存" in panel.status() and not home.full("food")
            panel.supplies["food"].click()
            assert not panel.supplies["food"].isEnabled() and home.full("food")
            assert life.as_dict() == before and not home.asking and sm._gesture == "thanks"
            grab(panel, "refilled")
            panel.hide()
            advance(60)
            pet.actions["corner"]()
            dlg = next(w for w in qt.topLevelWidgets() if isinstance(w, CornerDialog) and w.isVisible())
            assert not dlg.supplies["food"].isEnabled() and dlg.supplies["water"].isEnabled()
            grab(dlg, "corner")
            dlg.checks["seek"].click()
            dlg.supplies["water"].click()
            dlg.reject()
            assert home.settings.seek and home.full("water") and life.as_dict() == before
            assert home.grab().toImage() != empty
            for kind in ("food", "water"):
                for _ in range(1000):
                    advance(1)
                    if home.meal:
                        break
                assert home.meal == kind and not home.full(kind)
                assert sm.pixmaps[kind][0].toImage() != sm.pixmaps["empty_"+kind][0].toImage()
                advance(20)
                grab(pet, kind)
                advance(76)
                grab(pet, "empty_"+kind)
                advance(30)
                assert sm._gesture == ("savor" if kind == "food" else "nuzzle") and not home.meal
            assert not life.need() and not any(life.stock.values())
            advance(65)
            life.hydration = 1
            assert not home.idle(now-10, 10)
            assert not home.trip and not home.asking
            db = Save(next((Path(os.environ[EDITION.env("PROFILE")])/"data").glob("pet-*.db")))
            reopened = Evolution(pet.pack, db)
            clone = PetWindow(pet.pack, StateMachine(pet.pack, sm.pixmaps))
            restarted = LivingCorner(clone, db, lambda: False, lambda: False, reopened)
            assert not restarted.can_ask() and not any(reopened.stock.values())
            db.close()
            print("通过：来找人、拖动取消、点按求助、备粮加水、只读重试、空满动画、饭后回应与冷却")
        qt.aboutToQuit.emit()
        return 0

    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
        assert app.main(["--smoke", "60"]) == 0



if __name__ == "__main__":
    # Windows keeps Qt's single-instance lock open until the application process exits.
    if os.environ.get("YY_CARE_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, **{EDITION.env("PROFILE"): folder}, YY_CARE_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
