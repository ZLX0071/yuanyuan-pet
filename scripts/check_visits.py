"""Exercise the real windows and local invitations with simulated presence."""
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
    from yuanyuan.engine.corner import Layout
    from yuanyuan.engine.corner_dialog import CornerDialog
    from yuanyuan.engine.visits import PICKUP
    from dataclasses import replace
    import time

    def drive():
        qt = QApplication.instance()
        panel = next(w for w in qt.topLevelWidgets() if isinstance(w, CompanionPanel))
        bubble = next(w for w in qt.topLevelWidgets() if isinstance(w, Bubble))
        pet = panel.window
        sm, home, life = pet.sm, pet.corner, panel.life
        visits = home.visits
        visits.quiet = lambda: False
        sm._decision_timer.stop()
        pet._anim_timer.stop()
        pet.restore_position(qt.primaryScreen())
        geo = pet._current_geo()
        sm.force("idle")
        now = time.monotonic()
        layout = Layout(mode="pin", positions={"toy": (.82, .9)})
        home.commit(layout)
        life.hunger, life.hydration = 80, 80
        life.mood, life.intimacy = 74, 48
        assert life.bond == "亲密伙伴" and life.visit_delay == 1500

        def grab(widget, name):
            if len(sys.argv) > 1:
                assert widget.grab().save(str(Path(sys.argv[1]) / (name+".png")))

        def advance(n):
            nonlocal now
            for _ in range(n):
                now += 1/30
                sm._tick()
                pet._tick()

        def until(test):
            for _ in range(1300):
                advance(1)
                if test():
                    return
            raise AssertionError((sm.current, home.trip, visits.offer, visits.line, life.as_dict()))

        def rest(seconds):
            pet.go_home("bedtime")
            sm._last_interaction = now-seconds
            sm._last_auto = now-9
            pet.gait.route.clear()
            pet._tick()

        with patch("time.monotonic", lambda: now):
            visits.observe(None, now)
            rest(1900)
            advance(20)
            assert sm.current == "sleep" and not home.trip
            visits.observe(650, now)
            advance(30)
            assert not home.trip and home.docked
            visits.observe(1, now)
            until(lambda: visits.line)
            assert visits.offer == "welcome" and sm._gesture == "wave" and bubble.isVisible()
            advance(20)
            grab(pet,"welcome")
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
            assert life.intimacy == 50 and life.mood == 85 and sm.current == "pet"
            assert not visits.offer and not visits.accept()
            bubble.hide()
            advance(65)
            visits.observe(0, now)
            assert not visits.welcome_until
            print("通过：感知不可用、离开不打扰、睡眠迎接、点按奖励与防重复")
            visits.next_invite = 0
            rest(1490)
            advance(12)
            assert not home.trip and not visits.offer
            sm._last_interaction -= 20
            until(lambda: home.trip == PICKUP)
            assert home.toy_visible
            until(lambda: home.trip == "bring")
            advance(3)
            assert visits.carrying and not home.toy_visible
            grab(pet, "running")
            until(lambda: visits.line)
            assert visits.offer == "bring" and not home.toy_visible and bubble.isVisible()
            assert pet.gait.sample(now, 1, True)[0].toImage() != pet.gait.sample(now, 1)[0].toImage()
            grab(pet,"ball")
            grab(bubble,"invitation")
            advance(130)
            assert visits.carrying
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
            assert pet.ball.isVisible() and not visits.offer
            assert life.intimacy == 52 and life.hunger == 72 and life.mood == 100
            advance(180)
            assert home.toy_visible
            print("通过：到球边取球、叼球走来、等候无重影、点击追球与结算")
            life.mood = 21
            before = life.as_dict()
            rest(1900)
            advance(10)
            assert not home.trip
            visits.next_invite = 0
            until(lambda: visits.line)
            assert visits.offer == "cuddle" and sm._gesture == "nuzzle"
            advance(8)
            grab(pet,"cuddle")
            advance(340)
            assert not visits.offer and not bubble.isVisible() and life.as_dict() == before
            visits.next_invite = 0
            rest(1900)
            until(lambda: visits.line)
            with patch.object(life.save, "set_many", side_effect=OSError("readonly")):
                QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
            assert not visits.offer and life.as_dict() == before and "保存" in bubble._label.text()
            bubble.hide()
            print("通过：低心情蹭蹭、限频、忽略不扣分、只读失败不记分")
            for setting in (replace(layout, visits=False), replace(layout, mode="off")):
                home.commit(setting)
                visits.next_invite = 0
                rest(1900)
                advance(10)
                assert not home.trip and not visits.offer
            home.commit(layout)
            visits.quiet = lambda: True
            rest(1900)
            advance(10)
            assert not home.trip
            visits.quiet = lambda: False
            until(lambda: home.trip)
            sm.on_event("drag_start")
            assert not home.trip and not visits.offer
            sm.on_event("drag_end")
            rest(1900)
            visits.next_invite = 0
            until(lambda: visits.line)
            pet.focus.restore({"deadline":pet.focus.now()+300},pet.focus.now())
            advance(5)
            assert not visits.offer and not bubble.isVisible()
            pet.focus.cancel()
            life.intimacy = 86
            assert life.visit_delay == 1200 and life.bond == "心有灵犀"
            pet.actions["panel"]()
            grab(panel, "panel")
            panel.hide()
            # A long absence must not erase a settled habit or create extra visits.
            from datetime import date, timedelta
            from yuanyuan.life.journal import KEY, Journal
            for kind, expected, feeling in (("shake", "paw", "想握握手"),
                                             ("pet", "cuddle", "想靠一靠"),
                                             ("play_ball", "bring", "想歇一歇")):
                days = {(date.today()-timedelta(days=i)).isoformat(): {kind: 1}
                        for i in range(14, 32)}
                life.save.set(KEY, {"days": days})
                life.journal = Journal(life.save)
                assert life.journal.preference is None and life.journal.favorite == kind
                for mood in (58, 22):
                    life.mood = mood
                    visits.last = None
                    visits.next_invite = 0
                    rest(1900)
                    until(lambda: visits.line)
                    assert visits.offer == ("cuddle" if mood < 45 and kind == "play_ball" else expected)
                    assert visits.next_invite > now + 3500
                    grab(pet, f"visit-{kind}-{mood}")
                    visits.cancel()
                    sm.force("idle")
                    pet.actions["panel"]()
                    assert panel._portrait[0] != "idle" and not panel.hero.isNull()
                    if mood == 58:
                        upbeat = panel.hero.toImage()
                    else:
                        assert panel.hero.toImage() != upbeat
                    grab(panel, f"panel-{kind}-{mood}")
                    panel.hide()
                assert life.feeling == feeling
                life.journal.set_enabled(False)
                assert life.feeling == "想被抱抱"
                panel.refresh()
                assert panel._portrait == ("idle", 0)
            print("通过：两周后仍记得三种互动、低落时不邀玩、暂停恢复与限频")
            pet.actions["corner"]()
            dlg = next(w for w in qt.topLevelWidgets() if isinstance(w, CornerDialog) and w.isVisible())
            grab(dlg, "settings")
            dlg.checks["visits"].click()
            dlg.checks["welcome"].click()
            dlg.apply.click()
            stored = Layout.read(life.save)
            assert not stored.visits and not stored.welcome
            print("通过：开关保存、免打扰、拖动、专注取消、关系等级")
        qt.aboutToQuit.emit()
        return 0

    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
        # Native window startup may cross the accelerated one-second decay tick.
        # Keep interaction rewards exact while advancing the animation clock.
        assert app.main(["--smoke", "60", "--fast-life", "0"]) == 0



if __name__ == "__main__":
    # Windows keeps Qt's single-instance lock open until the application process exits.
    if os.environ.get("YY_VISITS_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, **{EDITION.env("PROFILE"): folder}, YY_VISITS_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
