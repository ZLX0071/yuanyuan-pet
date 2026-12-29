"""Real Qt actions with an isolated profile. Inspect serialized requests without network."""
from datetime import date, timedelta
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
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
    from yuanyuan.life.journal import Journal, KEY
    from yuanyuan.life.recall import shared_hint

    calls = []
    release = threading.Event()
    replay_gate = threading.Event()

    def transport(req, **kwargs):
        messages = json.loads(req.data)["messages"]
        calls.append(messages)
        text = messages[-1]["content"]
        if text == "慢一点":
            assert release.wait(8)
        if text == "还想再玩":
            assert replay_gate.wait(8)
        if text == "断网":
            raise OSError("private_gateway_text")
        reply = "我也想起昨天那颗球了，今天再抛一次给我好吗？" if text == "一起再玩一会儿吧" else "收到" + text
        if text == "你好呀":
            reply += " 来玩球吧！<action>bring</action>"
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": reply}}],
                                      "usage": {"total_tokens": 2}}).encode())

    def drive():
        qt = QApplication.instance()

        def find(kind):
            return next(w for w in qt.topLevelWidgets() if isinstance(w, kind))

        def until(condition):
            for _ in range(150):
                QTest.qWait(30)
                if condition():
                    return
            raise AssertionError("聊天没有按预期完成")

        panel = find(app.CompanionPanel)
        pet, life = panel.window, panel.life
        save = life.save
        chat = find(app.ChatWindow)
        view = chat.view.toPlainText
        send = chat.send_requested.emit
        yesterday = (date.today()-timedelta(days=1)).isoformat()
        older = (date.today()-timedelta(days=2)).isoformat()
        seed = {yesterday: {"play_ball": 5, "focus_done": 13, "feed": 7, "shake": 1},
                older: {"play_ball": 2, "pet": 1}}
        # 近期爱玩球，但更长时间的相处形成了乖巧的说话方式。
        older_days = {(date.today()-timedelta(days=i)).isoformat(): {"shake": 987, "private": "私密"}
                      for i in range(14, 35)}
        seed.update(older_days)
        save.set(KEY, {"days": seed})
        life.journal = Journal(save)
        hint = shared_hint(life.journal)
        tone = shared_hint(Journal({KEY: {"days": older_days}}))
        assert tone == "闲聊语气：乖巧，认真接话。"
        assert hint == "昨天我们一起玩了球。我最近最喜欢和你玩球。\n" + tone

        def grab(name):
            QTest.qWait(50)
            if len(sys.argv) > 1:
                assert chat.grab().save(str(Path(sys.argv[1]) / (name+".png")))

        pet.actions["chat"]()
        visits = pet.corner.visits
        visits.quiet = lambda: False
        chat.reactions_btn.click()
        chat.edit.setText("草稿")
        chat.yesterday_btn.click()
        chat.preference_btn.click()
        assert "5次" in view() and "球" in view() and chat.edit.text() == "草稿"
        chat.edit.clear()
        grab("local")
        assert life.journal.pin(older, True)
        send("我们的纪念册")
        assert "追着跑的小球" in view() and "年" in view() and "月" in view()
        assert shared_hint(life.journal) == hint
        grab("keepsake")
        assert not calls and not save.get("chat_history")
        assert not visits.chatting
        chat.reactions_btn.click()
        save.set("memory_facts", ["旧摘要"])
        send("你好呀")
        until(lambda: "收到你好呀" in view())
        assert len(calls) == 1 and "旧摘要" in str(calls)
        assert all(part not in str(calls) for part in hint.splitlines())
        assert "bring" in view() and not visits.chatting
        ordinary = save.get("chat_history")
        assert len(ordinary) == 2
        chat.details_btn.click()
        assert chat.preview.toPlainText() == hint and "example.invalid" in chat.destination.toPlainText()
        grab("preview")
        chat.resize(348, 484)
        grab("narrow")
        assert chat.preview.verticalScrollBar().maximum() == 0
        assert chat.preview.horizontalScrollBar().maximum() == 0
        assert chat.share_btn.isVisible() and chat.view.height() > 0
        chat.resize(388, 552)
        chat.share_btn.click()
        assert "分享中" in chat.details_btn.text()
        chat.details_btn.click()
        pet.sm.force("idle")
        pet._physics.mode = "rest"
        pet.gait.route.clear()
        send("一起再玩一会儿吧")
        assert not visits.chatting and chat.stop_btn.isVisible()
        until(lambda: "昨天那颗球" in view())
        assert visits.chat.active == "bring"
        grab("chat")
        chat.stop_btn.click()
        assert not visits.chatting
        assert len(calls[-1]) == 2 and calls[-1][0]["content"].endswith(hint)
        assert "不邀玩" in calls[-1][0]["content"] and "987" not in str(calls[-1])
        assert all(v not in str(calls[-1]) for v in (yesterday, "5次", "专注", "喂", "旧摘要", "你好呀", "草稿"))
        for msg in ("再来", "我也喜欢", "提醒我带球"):
            send(msg)
        until(lambda: "收到提醒我带球" in view())
        assert [c[-1]["content"] for c in calls[-3:]] == ["再来", "我也喜欢", "提醒我带球"]
        assert len(calls) == 5 and len(calls[-1]) == 6
        assert "一起再玩一会儿吧" not in str(calls[-1])
        send("断网")
        until(lambda: "检查网络" in view())
        assert "private_gateway_text" not in view()
        chat.yesterday_btn.click()
        assert len(calls) == 6 and save.get("chat_history") == ordinary
        assert save.get("memory_facts") == ["旧摘要"] and not app.pending_notes(save)
        print("通过：本地问答、普通聊天、预览与请求一致、两轮隔离、禁止摘要及自动记事、断网")
        chat.details_btn.click()
        chat.share_btn.click()
        assert "仅本机" in chat.details_btn.text() and "昨天那颗球" not in view()
        send("普通聊天")
        until(lambda: "收到普通聊天" in view())
        assert all(part not in str(calls[-1]) for part in (*hint.splitlines(), "再来"))
        chat.share_btn.click()
        send("慢一点")
        until(lambda: len(calls) == 8)
        send("不要发送")
        pet.actions["journal"]()
        diary = find(app.JournalDialog)
        diary.toggle.click()
        assert not life.journal.enabled and not chat.share_btn.isEnabled()
        with patch.object(app.Bubble, "show_text") as bubble:
            chat.close()
            release.set()
            QTest.qWait(650)
            assert "慢一点" not in str(bubble.call_args_list)
        assert len(calls) == 8 and "慢一点" not in str(save.get("chat_history"))
        pet.actions["chat"]()
        send("昨天我们一起玩了什么？")
        assert "暂停" in view()
        diary.toggle.click()
        chat.details_btn.click()
        chat.share_btn.click()
        assert "分享中" in chat.details_btn.text()
        diary.cards[older].click()
        diary.remove.click()
        assert "仅本机" in chat.details_btn.text()
        chat.share_btn.click()
        chat.hide()
        pet.actions["chat"]()
        assert "仅本机" in chat.details_btn.text()
        chat.details_btn.click()
        chat.share_btn.click()
        gate, allow = threading.Event(), threading.Event()
        with patch("yuanyuan.ai.provider._validate_url", side_effect=lambda *_: (gate.set(), allow.wait(6))):
            send("解析中取消")
            until(gate.is_set)
            chat.share_btn.click()
            allow.set()
            QTest.qWait(350)
        assert len(calls) == 8
        def configure(dialog):
            dialog.ed_base.setText("https://second.invalid/v1")
            dialog.ed_model.setText("demo")
            dialog.ed_key.setText("test")
            dialog._save()
            return dialog.result()

        chat.share_btn.click()
        assert "临时对话" in chat.mode.text()
        chat.edit.setText("临时草稿")
        with patch.object(app, "set_autostart"), patch.object(app, "get_autostart", return_value=False), \
                patch.object(app.SettingsDialog, "exec", configure):
            pet.actions["settings"]()
        assert "仅本机" in chat.details_btn.text() and not chat.edit.text()
        assert "second.invalid" in chat.destination.toPlainText() and len(calls) == 8
        diary.clear.click()
        diary.remove.click()
        assert not chat.preview.toPlainText() and not chat.share_btn.isEnabled()
        chat.yesterday_btn.click()
        assert "没有" in view() and len(calls) == 8
        print("通过：暂停、删除、关闭、撤销排队和域名解析中的请求、丢弃迟到回复")
        diary.reject()
        send("我今天有点累")
        assert visits.chat.active == "cuddle"
        until(lambda: "收到我今天有点累" in view())
        assert len(calls) == 9 and "叼球" not in str(calls[-1])
        chat.stop_btn.click()
        save.set(KEY, {"days": {yesterday: {"shake": 2}}})
        life.journal = Journal(save)
        until(chat.share_btn.isEnabled)
        chat.share_btn.click()
        send("还想再玩")
        until(lambda: len(calls) == 10)
        assert visits.chat.pending and chat.stop_btn.isVisible()
        send("停一下")
        replay_gate.set()
        until(lambda: "收到还想再玩" in view())
        assert not visits.chatting and not visits.chat.pending and len(calls) == 10
        assert not app.pending_notes(save)
        print("通过：模型指令无效、用户发起的临时对话与普通对话动作、停止后迟到不执行")
        chat.share_btn.click()
        save.set(KEY, {"days": older_days})
        life.journal = Journal(save)
        until(lambda: chat.preview.toPlainText() == tone)
        assert chat.share_btn.isVisible() and len(calls) == 10
        grab("tone")
        chat.share_btn.click()
        assert "分享中" in chat.details_btn.text() and len(calls) == 10
        send("你好")
        until(lambda: "收到你好" in view())
        assert len(calls) == 11 and calls[-1][0]["content"].endswith(tone)
        assert not any(word in str(calls[-1]) for word in ("987", "昨天", "握手", "私密", "旧摘要"))
        chat.edit.setText("未授权草稿")
        save.set(KEY, {"days": {day: {"pet": 987} for day in older_days}})
        life.journal = Journal(save)
        send("提示已变更")
        assert "仅本机" in chat.details_btn.text() and "亲昵" in chat.preview.toPlainText()
        assert not chat.edit.text() and "没有发送" in view() and len(calls) == 11
        assert "闲聊语气" not in str(save.get("chat_history"))
        print("通过：仅语气也能预览与授权，普通聊天不附加语气，语气变化不沿用旧授权")
        qt.aboutToQuit.emit()
        return 0

    cfg = dict(DEFAULT_CONFIG, api_key="test", model="test", base_url="https://example.invalid/v1")
    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False), \
            patch.object(app, "load_ai_config", return_value=cfg), \
            patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))]), \
            patch("urllib.request.OpenerDirector.open", side_effect=transport):
        assert app.main(["--smoke", "60"]) == 0


if __name__ == "__main__":
    if os.environ.get("YY_SHARED_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("YUANYUAN_")}
            env.update(**{EDITION.env("PROFILE"): folder}, YY_SHARED_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env, check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            for path in logs:
                content = path.read_text(encoding="utf-8")
                assert not any(v in content for v in ("Traceback", "一起再玩", "昨天那颗球", "private_gateway_text"))
