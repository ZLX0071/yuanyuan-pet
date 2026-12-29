"""Real chat, pet and furniture windows under a simulated clock."""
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

        from datetime import date, timedelta
        from yuanyuan.life.journal import Journal, KEY as JOURNAL
        from yuanyuan.engine.chat_reactions import KEY
        save = life.save
        yesterday = (date.today()-timedelta(days=1)).isoformat()
        save.set(JOURNAL, {"days": {yesterday: {"play_ball": 2, "shake": 1}}})
        life.journal = Journal(save)
        chat = visits.chat.window
        pet.actions["chat"]()
        chat.move(geo.left()+30, geo.top()+20)
        from desktop_checks import wait_life_tick
        wait_life_tick(life, frozen=True)
        pet._anim_timer.stop()
        sm.force("idle")
        pet.gait.route.clear()
        pet.move(geo.center().x(), geo.bottom()+1-pet.height())
        send = chat.send_requested.emit
        assert chat.reactions_btn.property("on")
        before = life.as_dict()
        with patch("time.monotonic", lambda: now):
            menu = qt.findChild(QSystemTrayIcon).contextMenu()
            daily = next(a.menu() for a in menu.actions() if a.text() == "日常动作")
            for title, expression in (("靠着陪你", "quiet"), ("探头迎你", "curious"), ("开心撒欢", "joy")):
                next(a for a in daily.actions() if a.text() == title).trigger()
                assert sm.expression == expression
                sm.note_interaction()
            send("缘缘，你好！")
            assert sm.expression == "curious" and chat.stop_btn.isVisible() and not home.trip
            advance(35)
            chat.stop_btn.click()
            assert not sm.expression and not visits.chatting
            send("我今天很开心！")
            assert sm.expression == "joy" and not visits.offer
            advance(125)
            assert not sm.expression and not chat.stop_btn.isVisible()
            send("你好")
            assert not sm.gesturing and "刚刚" in chat.reaction_status.text()
            now += 26
            for phrase in ("同事很开心", "翻译：你好", "我很开心吗？", "“我回来了”"):
                send(phrase)
                assert not sm.expression
            send("我回来了")
            assert sm.expression == "curious"
            visits.quiet = lambda: True
            advance(2)
            assert not sm.expression and not visits.chatting
            visits.quiet = lambda: False
            assert life.as_dict() == before
            print("通过：问候、开心、原地收尾、停止、交替限频、引语与免打扰")
            send("你还记得昨天玩过的球吗？")
            assert "2次球" in chat.view.toPlainText()
            assert home.trip == PICKUP and chat.stop_btn.isVisible()
            visits.observe(None, now)
            until(lambda: home.trip == "bring")
            advance(3)
            assert visits.carrying and not home.toy_visible
            grab(pet, "carrying")
            until(lambda: visits.line)
            assert visits.offer == "bring" and not bubble.isVisible()
            assert "一起玩球" in chat.reaction_status.text()
            if geo.width() > chat.width()+pet.width()+100:
                assert not chat.frameGeometry().intersects(pet.frameGeometry())
            grab(chat, "ball")
            grab(pet, "ready")
            assert life.as_dict() == before
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
            assert pet.ball.isVisible() and not visits.chatting and not chat.stop_btn.isVisible()
            assert "一起跑" in chat.reaction_status.text()
            assert life.intimacy == 50 and life.mood == 97
            assert life.journal.replies[date.today().isoformat()] == 1
            assert not visits.accept()
            advance(200)
            bubble.hide()
            send("来玩球吧")
            assert not visits.chatting
            print("通过：昨日回忆、取球、避让窗口、叼球、点按追球、计分与限频")
            send("我今天有点累")
            until(lambda: visits.line)
            assert visits.offer == "cuddle" and sm._gesture == "comfort" and sm.expression == "quiet"
            advance(9)
            assert "陪你歇" in chat.view.toPlainText()
            grab(chat, "comfort")
            grab(pet, "nuzzle")
            chat.stop_btn.click()
            assert not visits.chatting and not sm.gesturing and not visits.offer
            before = life.as_dict()
            send("来握个手吧")
            until(lambda: visits.line)
            assert visits.offer == "paw" and sm._gesture == "thanks"
            advance(350)
            assert not visits.chatting and life.as_dict() == before
            now += 27
            send("来玩球吧")
            assert visits.chatting
            send("今天好累")
            until(lambda: visits.line)
            assert visits.offer == "cuddle" and not visits.carrying
            send("先停一下")
            assert not visits.chatting and not chat.stop_btn.isVisible()
            print("通过：安慰、递爪、超时、情绪优先、按钮和文字停止")
            now += 30
            pet.focus.restore({"deadline": pet.focus.now()+300}, pet.focus.now())
            send("我今天有点累")
            assert not visits.chatting and "专注" in chat.reaction_status.text()
            pet.focus.cancel()
            for setting in (replace(layout, visits=False), replace(layout, mode="off"),
                            replace(layout, toy=False), replace(layout, autoplay=False)):
                home.commit(setting)
                send("来玩球吧")
                assert not visits.chatting
            home.commit(layout)
            pet.set_roaming(False)
            send("来握个手")
            assert not visits.chatting
            pet.set_roaming(True)
            visits.quiet = lambda: True
            send("来玩球吧")
            assert not visits.chatting
            visits.quiet = lambda: False
            life.mood = 25
            send("来玩球吧")
            assert not visits.chatting
            life.mood = 75
            life.hunger = 10
            send("来玩球吧")
            assert not visits.chatting
            life.hunger = 80
            send("来玩球吧")
            assert visits.chatting
            sm.on_event("drag_start")
            pet._tick()
            assert not visits.chatting
            sm.on_event("drag_end")
            sm.force("idle")
            now += 31
            send("来玩球吧")
            assert visits.chatting
            chat.close()
            assert not visits.chatting and not home.trip
            pet.actions["chat"]()
            now += 30
            send("来玩球吧")
            assert visits.chatting
            pet.focus.restore({"deadline": pet.focus.now()+300}, pet.focus.now())
            advance(3)
            assert not visits.chatting and not home.trip
            pet.focus.cancel()
            print("通过：专注阻止和中断、免打扰、生活角设置、低心情、饥饿、拖动和关闭")
            chat.reactions_btn.click()
            assert save.get(KEY) is False
            send("我今天很开心")
            assert not sm.gesturing and not visits.chatting
            now += 30
            send("今天有点累")
            assert not visits.chatting and "陪你歇" in chat.view.toPlainText()
            chat.reactions_btn.click()
            assert save.get(KEY) is True
            send("来玩球吧")
            assert visits.chatting
            with patch.object(save, "set", side_effect=OSError("readonly")):
                chat.reactions_btn.click()
            assert not visits.chatting and not chat.reactions_btn.property("on")
            assert "未保存" in chat.reaction_status.text()
            assert not save.get("chat_history") and not app.pending_notes(save)
            print("通过：开关持久化、只读失败仍停止、本地不留聊天记录")
            from yuanyuan.life.chat_cues import offline_line
            chat.reactions_btn.click()
            chat.reactions_btn.click()
            assert not chat.reactions_btn.property("on") and save.get(KEY) is False
            for style in ("pet", "play_ball", "shake"):
                days = {(date.today()-timedelta(days=i)).isoformat(): {style: 1}
                        for i in range(14, 32)}
                save.set(JOURNAL, {"days": days})
                life.journal = Journal(save)
                chat.view.clear()
                for text, intent in (("我回来了", "greet"), ("我很开心", "celebrate"),
                                     ("来握个手", "paw"), ("今天有点累", "cuddle"),
                                     ("先停一下", "stop")):
                    send(text)
                    if intent == "celebrate":
                        grab(chat, "offline-" + style)
                    assert chat.view.toPlainText().endswith(offline_line(intent, life.journal)), (style, text)
                assert not visits.chatting and not save.get("chat_history")
                life.journal.set_enabled(False)
                assert not life.journal.enabled
                send("你好")
                assert chat.view.toPlainText().endswith(offline_line("greet"))
            print("通过：离线窗口三种性格、安慰和停止优先、关闭动作不改变语气、暂停恢复默认")
        qt.aboutToQuit.emit()
        return 0

    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
        # Native window startup may cross the accelerated one-second decay tick.
        # Keep interaction rewards exact while advancing the animation clock.
        assert app.main(["--smoke", "60", "--fast-life", "0"]) == 0



if __name__ == "__main__":
    # Windows keeps Qt's single-instance lock open until the application process exits.
    if os.environ.get("YY_ACTION_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("YUANYUAN_")}
            env.update(**{EDITION.env("PROFILE"): folder}, YY_ACTION_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
