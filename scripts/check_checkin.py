"""Real Qt actions with an isolated profile. Inspect serialized requests without network."""
from datetime import datetime, timedelta
import io
import json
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
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon


def exercise():
    from yuanyuan import app
    from yuanyuan.ai.provider import DEFAULT_CONFIG
    from yuanyuan.life.checkin import CheckIn, INVITE, KEY
    from yuanyuan.life.save import Save
    calls = []
    now = datetime(2031, 12, 31, 23, 55)
    def clock():
        return now

    plan = "我明天要给客户汇报，有点紧张"
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder)/"isolated.db"
        save = Save(db)
        care = CheckIn(save, clock)
        care.incoming(plan)
        assert care.offer and save.get(KEY) is None
        now += timedelta(minutes=6)
        assert not care.confirm()
        care.incoming(plan)
        assert care.confirm()
        now += timedelta(days=1)
        save.close()
        save = Save(db)
        care = CheckIn(save, clock)
        assert not care.welcome()
        now = now.replace(hour=17)
        assert care.welcome() == INVITE and not CheckIn(save, clock).welcome()
        assert "汇报" in care.question() and not CheckIn(save, clock).question()
        assert care.answer("顺利")[-1]=="stop"
        care.incoming(plan)
        assert care.confirm()
        now += timedelta(days=1)
        with patch.object(save, "set", side_effect=OSError("full")):
            assert not care.welcome() and not care.question() and care.failed
        assert care.forget()
        care.incoming(plan)
        assert care.confirm()
        now += timedelta(days=1, hours=5)
        assert not care.welcome()
        now += timedelta(hours=2)
        assert CheckIn(save, clock).item is None and save.get(KEY) is None
        save.set(KEY, {"kind":[], "day":"bad", "shown":1})
        assert CheckIn(save, clock).item is None and save.get(KEY) is None
        save.close()
    print("通过：跨日确认失效、重启去重、读写失败、过期、异常记录")
    now = datetime(2031, 12, 31, 18)
    def transport(req, **kwargs):
        calls.append(json.loads(req.data)["messages"])
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "我听到你说的那件事啦。"}}],
                                      "usage": {"total_tokens": 2}}).encode())

    def drive():
        qt = QApplication.instance()

        def find(kind):
            return next(w for w in qt.topLevelWidgets() if isinstance(w, kind))

        nonlocal now
        panel = find(app.CompanionPanel)
        pet, life = panel.window, panel.life
        save = life.save
        chat = find(app.ChatWindow)
        view = chat.view.toPlainText
        send = chat.send_requested.emit
        visits = pet.corner.visits
        def grab(name):
            QTest.qWait(60)
            if len(sys.argv) > 1:
                assert chat.grab().save(str(Path(sys.argv[1])/(name+".png")))

        pet.actions["chat"]()
        chat.private_btn.click()
        send("同事明天要给客户汇报")
        assert not chat.care.isVisible()
        send(plan)
        assert chat.care.isVisible() and save.get(KEY) is None
        chat.care_no.click()
        assert not chat.care.isVisible() and not save.get(KEY)
        send(plan)
        chat.care_yes.click()
        send("改到下周了")
        assert not save.get(KEY)
        chat.view.clear()
        send(plan)
        grab("promise")
        chat.care_yes.click()
        assert save.get(KEY) == dict(day="2032-01-01", kind="report", shown=False)
        chat.close()
        assert not view()
        now += timedelta(days=1)
        original_quiet = visits.quiet
        visits.quiet = lambda: False
        visits.here = True
        pet.sm.roaming = True
        pet.sm.force("idle")
        pet._physics.mode = "rest"
        pet.gait.route.clear()
        bubble = find(app.Bubble)
        bubble.hide()
        import time
        def welcome():
            visits.offer="welcome"
            visits.expires=time.monotonic()+8
            visits.tick()
        visits.quiet = lambda: True
        welcome()
        assert not save.get(KEY)["shown"]
        visits.quiet = lambda: False
        pet.actions["toggle_focus"]()
        bubble.hide()
        welcome()
        assert not save.get(KEY)["shown"]
        pet.actions["toggle_focus"]()
        bubble.hide()
        visits.observe(610, time.monotonic()-1)
        visits.observe(1, time.monotonic())
        assert visits.welcome_until > time.monotonic()
        visits.welcome_until = 0
        welcome()
        assert visits.line == INVITE and save.get(KEY)["shown"] and "汇报" not in bubble._label.text()
        visits.stop()
        welcome()
        assert visits.line != INVITE
        visits.stop()
        pet.actions["chat"]()
        assert "汇报" not in view() and chat.care_yes.text()=="本机聊聊"
        grab("welcome")
        chat.care_yes.click()
        assert "今天的汇报" in view() and not save.get(KEY) and chat.private_btn.isChecked()
        send("不太顺利")
        assert "没能如愿" in view()
        grab("result")
        chat.close()
        pet.actions["chat"]()
        assert not chat.care.isVisible() and "汇报" not in view()
        assert not calls and not save.get("chat_history") and not app.pending_notes(save)
        send(plan)
        for _ in range(100):
            QTest.qWait(30)
            if "我听到" in view(): break
        assert len(calls)==1 and chat.care.isVisible() and "不太顺利" not in str(calls)
        chat.care_yes.click()
        now += timedelta(days=1)
        chat.close()
        pet.actions["chat"]()
        chat.care_no.click()
        assert not save.get(KEY)
        print("通过：本机约定、拒绝与取消、静默、无细节迎接、单次本机追问、普通联网隔离与跳过")
        from yuanyuan.life.aftercare import KEY as MOOD
        from yuanyuan.engine.continuity import INVITE as HELLO
        from yuanyuan.sense.presence import QuietCompany
        from PyQt6.QtCore import Qt
        visits.quiet = original_quiet
        chat.close()
        pet.actions["panel"]()
        panel.setFixedWidth(320)
        panel.buttons["quiet"].click()
        assert "提醒照常" in panel.status() and pet.actions["is_quiet"](), (panel.status(),pet.actions["is_quiet"]())
        assert panel.buttons["quiet"].geometry().right() < panel.width()
        if len(sys.argv) > 1:
            assert panel.grab().save(str(Path(sys.argv[1])/"still.png"))
        panel.buttons["quiet"].click()
        assert not pet.actions["is_quiet"]()
        panel.hide()
        pet.actions["chat"]()
        chat.resize(350, 480)
        chat.private_btn.click()
        chat.reactions_btn.click()
        send("同事说我最近压力很大")
        assert not chat.care.isVisible()
        send("我今天有点累")
        assert chat.care.isVisible() and "疲惫" in chat.care_text.text() and not save.get(MOOD)
        grab("ask")
        chat.care_no.click()
        send("我有点难过")
        assert not chat.care.isVisible()
        chat.close()
        pet.actions["chat"]()
        chat.private_btn.click()
        send("我最近压力很大")
        assert "压力" in chat.care_text.text()
        chat.care_yes.click()
        assert save.get(MOOD) == {"day": now.date().isoformat(), "kind":"stress", "shown":False}
        send("我在忙")
        assert pet.actions["is_quiet"]()
        grab("quiet")
        chat.close()
        now += timedelta(days=2)
        pet.sm.note_interaction()
        pet.sm.force("idle")
        pet.gait.route.clear()
        bubble.hide()
        visits.here = True
        welcome()
        assert not visits.line and not save.get(MOOD)["shown"]
        sm = pet.sm
        sm._last_interaction -= 10
        sm._last_auto -= 10
        sm._tick()
        assert sm.current == "dozy"
        assert not pet.focus.on
        pet.actions["chat"]()
        send("我忙完了")
        assert not pet.actions["is_quiet"]() and len(calls) == 1
        chat.close()
        sm.force("idle")
        pet.gait.route.clear()
        bubble.hide()
        visits.here = True
        with patch.object(app, "in_dnd", return_value=True):
            welcome()
            assert not visits.line and not save.get(MOOD)["shown"]
        welcome()
        assert visits.line == HELLO and "压力" not in bubble._label.text() and save.get(MOOD)["shown"]
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
        assert chat.isVisible() and chat.private_btn.isChecked() and "前天" in view() and "压力" in view()
        assert not save.get(MOOD) and not visits.offer
        send("还是那样")
        assert "缓过来" in view()
        grab("follow")
        chat.close()
        pet.actions["chat"]()
        assert "压力" not in view() and not chat.care.isVisible()
        chat.private_btn.click()
        send("我有点难过")
        chat.care_yes.click()
        assert save.get(MOOD)["kind"] == "blue"
        send("我已经好多了")
        assert not save.get(MOOD)
        chat.close()
        pet.actions["chat"]()
        chat.private_btn.click()
        send(plan)
        chat.care_yes.click()
        send("我今天有点累")
        assert chat.care_next.isVisible()
        chat.care_yes.click()
        assert save.get(KEY) and save.get(MOOD)
        chat.care_next.click()
        assert chat.care_no.text() == "取消约定"
        chat.care_no.click()
        assert not save.get(KEY) and save.get(MOOD)
        chat.close()
        pet.actions["journal"]()
        from yuanyuan.engine.journal_dialog import JournalDialog
        diary = find(JournalDialog)
        diary.toggle_memory()
        assert not save.get(MOOD) and not life.journal.enabled
        diary.hide()
        pet.actions["chat"]()
        chat.private_btn.click()
        send("我有点难过")
        assert not chat.care.isVisible()
        assert len(calls) == 1 and "难过" not in str(save.get("chat_history"))
        print("通过：本机倾诉、拒绝、桌面脱敏、点击转本机、安静陪伴、好转清除、双约定与暂停")
        work = QuietCompany()
        for t in range(60):
            work.observe(1, t)
        assert not work.active(59)
        work.observe(2, 60)
        assert work.active(60) and not work.active(90)
        work.observe(1, 340)
        assert not work.active(340)
        work.manual(True, 341)
        assert work.active(2140) and not work.active(2141)
        work.manual(False, 400)
        for t in range(401, 600):
            work.observe(None if t%5 == 0 else 0., t)
        assert not work.active(600)
        print("通过：持续活动、采样中断、自动安静恢复和手动半小时边界")
        qt.aboutToQuit.emit()
        return 0

    cfg = dict(DEFAULT_CONFIG, api_key="test", model="test", base_url="https://example.invalid/v1")
    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False), \
            patch.object(app, "in_dnd", return_value=False), patch.object(app, "load_ai_config", return_value=cfg), \
            patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))]), \
            patch("urllib.request.OpenerDirector.open", side_effect=transport):
        with patch.object(app, "CheckIn", lambda db: CheckIn(db, clock)):
            assert app.main(["--smoke", "60"]) == 0


if __name__ == "__main__":
    if os.environ.get("YY_CHECKIN_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("YUANYUAN_")}
            env.update(**{EDITION.env("PROFILE"): folder}, YY_CHECKIN_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env, check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            for path in logs:
                content = path.read_text(encoding="utf-8")
                assert not any(v in content for v in ("Traceback", "给客户汇报", "不太顺利", "我最近压力很大", "我今天有点累"))
