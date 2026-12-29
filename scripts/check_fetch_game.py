"""Exercise throwing and retrieval using an isolated profile and the real Qt windows."""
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
    from yuanyuan.life.journal import Journal
    import time

    def drive():
        qt = QApplication.instance()
        panel = next(w for w in qt.topLevelWidgets() if isinstance(w, CompanionPanel))
        pet = panel.window
        sm, life = pet.sm, panel.life
        game = pet.game
        sm._decision_timer.stop()
        pet.restore_position(qt.primaryScreen())
        pet.actions["panel"]()
        QTest.qWait(80)
        assert panel.buttons["throw"].isVisible()
        if len(sys.argv)>1:
            panel.grab().save(str(Path(sys.argv[1]) / "panel.png"))
        panel.buttons["throw"].click()
        QTest.qWait(70)
        pet._anim_timer.stop()
        toy = game.toy
        initial = life.journal.data
        assert game.phase == "aim" and toy.isVisible()
        assert not toy._guide.geometry().intersects(pet.geometry())
        assert not toy.geometry().intersects(pet.geometry())
        assert toy.width() >= 42 and toy._diameter == pet.ball.diameter
        QTest.mouseClick(toy, Qt.MouseButton.RightButton)
        assert not game.phase and not toy.isVisible() and initial == life.journal.data

        from PyQt6.QtCore import QPoint
        pet.actions["throw"]()
        first = pet.x()
        now = time.monotonic()

        def advance(n):
            nonlocal now
            for _ in range(n):
                now += 1/60
                pet._tick()
                assert pet._current_geo().contains(pet.geometry())
                assert not pet.grab().isNull()

        with patch("time.monotonic", lambda: now):
            for side in (-1, 1):
                assert game.phase == "aim"
                origin = toy.rect().center()
                QTest.mousePress(toy, Qt.MouseButton.LeftButton, pos=origin)
                now += .06
                goal = pet.geometry().center()+QPoint(side*210, -170)
                QTest.mouseRelease(toy, Qt.MouseButton.LeftButton, pos=toy.mapFromGlobal(goal))
                assert game.phase == "chase" and pet.ball.isVisible()
                assert (pet.ball.end-pet.geometry().center().x())*side > 0
                seen = set()
                for _ in range(700):
                    advance(1)
                    seen.add(game.phase)
                    if game.phase == "aim":
                        break
                assert seen == {"chase", "catch", "return", "drop", "aim"}, seen
                assert not pet.ball.isVisible() and pet.x() == first and toy.isVisible()
                count = sum(row.get("play_ball", 0) for row in Journal(life.save).days.values())
                assert count == (1 if side < 0 else 2), count
                advance(25)
                assert toy._guide.isVisible()
            before = life.journal.data
            game.launch(pet.pos(), game.geo.right()+400)
            assert game.phase == "chase"
            advance(30)
            pet.hide()
            assert not game.phase and not toy.isVisible() and not pet.ball.isVisible()
            pet.show()
            pet.actions["throw"]()
            QTest.mousePress(toy, Qt.MouseButton.LeftButton)
            now += 31
            advance(1)
            assert game.phase == "aim"
            QTest.mouseRelease(toy, Qt.MouseButton.LeftButton)
            now += 31
            advance(1)
            assert not game.phase and life.journal.data == before
            pet.actions["throw"]()
            game.launch(pet.pos(), game.geo.left())
            pet.actions["toggle_focus"]()
            assert panel.focus.on and not game.phase and not pet.ball.isVisible()
            pet.actions["toggle_focus"]()
            assert not panel.focus.on and before == life.journal.data
            assert life.save.get("chat_history") in ([], None)
        print("通过：面板手动抛球、取消、左右追球、转身衔球返回、连续两轮、隐藏和超时")
        qt.aboutToQuit.emit()
        return 0

    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
        assert app.main(["--smoke", "60"]) == 0



if __name__ == "__main__":
    # Windows keeps Qt's single-instance lock open until the application process exits.
    if os.environ.get("YY_FETCH_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, **{EDITION.env("PROFILE"): folder}, YY_FETCH_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
