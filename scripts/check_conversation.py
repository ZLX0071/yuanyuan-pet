"""Drive the actual Qt chat with a gated, offline HTTP substitute."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import time
from unittest.mock import patch

from desktop_checks import EDITION
from check_stream import event, DONE


def exercise():
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QSystemTrayIcon
    from yuanyuan import app
    from yuanyuan.ai.provider import DEFAULT_CONFIG

    calls = []
    release, note, summary, cancelled, closing = [Event() for _ in range(5)]
    note_started, summary_started = Event(), Event()
    old_service = Event()

    class Stream(io.BytesIO):
        def __init__(self, first, gate, last):
            self.gate = gate
            self.first = len(event(first))
            super().__init__(event(first) + event(last) + DONE)

        def readline(self, size):
            if self.tell() == self.first:
                assert self.gate.wait(10)
            return super().readline(size)

    def transport(req, **kwargs):
        body = json.loads(req.data)
        messages = body["messages"]
        text = messages[-1]["content"]
        calls.append((req.host, text))
        if not body.get("stream"):
            if "提炼" in messages[0]["content"]:
                summary_started.set()
                assert summary.wait(10)
                answer = '["喜欢散步"]'
            else:
                note_started.set()
                assert note.wait(10)
                answer = '{"is_note":true,"text":"买苹果","due":null}'
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": answer}}],
                                          "usage": {"total_tokens": 7}}).encode())
        if text == "明天提醒我买苹果":
            return Stream("好呀，我在听。", release, "🍎\n一起去吧！")
        if text == "等一等":
            return Stream("第一段", cancelled, "不应出现")
        if text == "关窗测试":
            return Stream("关窗前", closing, "不应入库")
        if text == "切换测试":
            return Stream("旧服务开头", old_service, "旧服务尾部")
        if text == "断线测试":
            return io.BytesIO(event("不完整片段"))
        return io.BytesIO(event("<b>普通文本</b>") + DONE)

    def drive():
        qt = QApplication.instance()
        panel = next(w for w in qt.topLevelWidgets() if isinstance(w, app.CompanionPanel))
        panel.actions["chat"]()
        window = next(w for w in qt.topLevelWidgets() if isinstance(w, app.ChatWindow))
        view = window.view.toPlainText
        save = panel.life.save

        def until(condition):
            for _ in range(240):
                QTest.qWait(15)
                if condition():
                    return
            raise AssertionError("聊天事件未按时到达")

        def until_complete(condition):
            # A delta can already contain the entire answer before Qt processes done.
            until(lambda: not window.pending and condition())

        def send(text):
            window.edit.setText(text)
            QTest.keyClick(window.edit, Qt.Key.Key_Return)

        def grab(name):
            if len(sys.argv) > 1:
                assert window.grab().save(str(Path(sys.argv[1]) / (name + ".png")))

        old = [{"role": "user", "content": "历史消息"}] * 18
        save.set("chat_history", old)
        start = time.monotonic()
        send("明天提醒我买苹果")
        until(lambda: "我在听" in view())
        first = round((time.monotonic() - start) * 1000)
        assert window.cancel_btn.isVisible() and save.get("chat_history") == old
        window.resize(350, 480)
        QTest.qWait(60)
        assert window.edit.width() > 110 and window.view.height() > 40
        grab("stream")
        release.set()
        until_complete(lambda: note_started.is_set() and "一起去吧" in view())
        assert view().count("我在听") == 1 and not window.pending and not app.pending_notes(save)
        assert len(save.get("chat_history")) == 20
        send("下一轮")
        until_complete(lambda: "<b>普通文本</b>" in view())
        assert len(save.get("chat_history")) == 22 and not note.is_set()
        note.set()
        until(lambda: summary_started.is_set() and "记下啦" in view())
        assert len(app.pending_notes(save)) == 1
        send("摘要期间")
        until_complete(lambda: view().count("<b>普通文本</b>") == 2)
        summary.set()
        until(lambda: save.get("memory_facts") == ["喜欢散步"])
        rows = save.get("chat_history")
        assert len(rows) == 14 and rows[-2]["content"] == "摘要期间"
        assert not window.pending and not window.cancel_btn.isVisible()
        print("✓ 首段早于结束标志，模拟等待", first, "ms；提取和摘要阻塞期间均可继续对话，新记录保留")
        send("断线测试")
        until(lambda: "回复中断" in view())
        assert save.get("chat_history") == rows and "不完整片段" not in view()
        send("等一等")
        until(lambda: "第一段" in view())
        send("排队消息")
        window.edit.setText("未发草稿")
        window.cancel_btn.click()
        assert window.edit.text() == "未发草稿" and not window.pending
        assert "已停止回复" in view() and "第一段" not in view()
        send("立即继续")
        until_complete(lambda: view().count("<b>普通文本</b>") == 3)
        cancelled.set()
        QTest.qWait(90)
        assert "不应出现" not in view() and not any(t == "排队消息" for _, t in calls)
        assert len(save.get("chat_history")) == 16
        grab("stopped")
        send("关窗测试")
        until(lambda: "关窗前" in view())
        window.close()
        closing.set()
        QTest.qWait(100)
        panel.actions["chat"]()
        assert "关窗前" not in view() and "关窗测试" not in str(save.get("chat_history"))
        print("✓ 断流不入库、停止清队列、草稿保留、阻塞中重发、关窗不串话")
        send("切换测试")
        until(lambda: "旧服务开头" in view())

        def change(dialog):
            dialog.ed_base.setText("https://second.invalid/v1")
            dialog.ed_key.setText("test2")
            dialog._save()
            return dialog.result()

        with patch.object(app, "set_autostart"), patch.object(app, "get_autostart", return_value=False), \
                patch.object(app.SettingsDialog, "exec", change):
            panel.actions["settings"]()
        assert "回复已停止" in view() and not window.pending
        window.private_btn.click()
        send("私密代号，提醒我买花")
        window.private_btn.click()
        send("新会话")
        until(lambda: calls[-1] == ("second.invalid", "新会话") and not window.pending)
        old_service.set()
        QTest.qWait(100)
        assert "旧服务" not in view() and "切换测试" not in str(save.get("chat_history"))
        assert "私密代号" not in str(calls) and len(app.pending_notes(save)) == 1
        print("✓ 切换服务隔离迟到内容，本机倾诉不外发")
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
    if os.environ.get("YY_CONVERSATION_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("YUANYUAN_")}
            env[EDITION.env("PROFILE")] = folder
            env["YY_CONVERSATION_CHILD"] = "1"
            env.setdefault("QT_QPA_PLATFORM", "offscreen")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env, check=True, timeout=40)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf8") for p in logs)
