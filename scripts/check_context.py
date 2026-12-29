"""Real Qt actions with an isolated profile. Inspect serialized requests without network."""
from datetime import date, timedelta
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
    from yuanyuan.life.journal import Journal, KEY
    from yuanyuan.life.recall import shared_hint

    calls = []
    from yuanyuan.engine.workshop import Workshop, EXAMPLES, encode
    from yuanyuan.engine.wardrobe import Wardrobe
    from yuanyuan.engine.outfit import Outfit
    from check_listening import STORY
    from PyQt6.QtCore import Qt

    def transport(req, **kwargs):
        calls.append(json.loads(req.data)["messages"])
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "我听到你说的那件事啦。"}}],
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
        save.set(KEY, {"days": seed})
        life.journal = Journal(save)
        hint = shared_hint(life.journal)
        assert "球" in hint

        def grab(name):
            QTest.qWait(50)
            if len(sys.argv) > 1:
                assert chat.grab().save(str(Path(sys.argv[1]) / (name+".png")))

        def grab_widget(w, name):
            QTest.qWait(60)
            if len(sys.argv)>1:
                assert w.grab().save(str(Path(sys.argv[1]) / (name+".png")))

        pet.actions["panel"]()
        grab_widget(panel, "panel")
        panel.buttons["wardrobe"].click()
        QTest.qWait(100)
        wardrobe = find(Wardrobe)
        wardrobe.looks["meadow"].click()
        wardrobe.favorite.click()
        first = wardrobe.draft
        wardrobe.apply.click()
        assert Outfit.read(save) == first
        pet.actions["panel"]()
        QTest.qWait(40)
        panel.more.click()
        assert panel.buttons["workshop"].isVisible()
        panel.buttons["workshop"].click()
        QTest.qWait(100)
        workshop = find(Workshop)
        assert workshop.isVisible()
        workshop.mine.click()
        assert workshop.draft == first
        target = EXAMPLES[2][1]
        workshop.entry.setText(encode(target))
        workshop.check.click()
        assert workshop.draft == target and Outfit.read(save) == first
        workshop.apply.click()
        assert Outfit.read(save) == target
        tray = qt.findChild(QSystemTrayIcon)
        daily = next(a.menu() for a in tray.contextMenu().actions() if a.text() == "衣橱与生活")
        next(a for a in daily.actions() if a.text() == "社区工坊…").trigger()
        assert any(isinstance(w, Workshop) and w.isVisible() for w in qt.topLevelWidgets())
        pet.actions["toggle_silent"]()
        assert not any(isinstance(w, Workshop) and w.isVisible() for w in qt.topLevelWidgets())
        pet.actions["toggle_silent"]()
        print("通过：面板试穿收藏、工坊确认换装、托盘和静默隐藏")
        visits = pet.corner.visits
        visits.quiet = lambda: False
        pet.sm.force("idle")
        pet._physics.mode = "rest"
        pet.actions["chat"]()
        QTest.qWait(80)
        assert chat.private_btn.isVisible()
        save.set("memory_facts", ["历史摘要"])
        old = [{"role":"user","content":"旧聊天"}]
        save.set("chat_history", old)
        chat.private_btn.click()
        chat.edit.setText("本地工作代号甲。")
        QTest.keyClick(chat.edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        assert not calls and "\n" in chat.edit.text()
        chat.edit.insertPlainText(STORY)
        grab("draft")
        QTest.keyClick(chat.edit, Qt.Key.Key_Return)
        assert "工作代号甲" in view() and "昨天" in view() and "球" in view()
        assert visits.chat.active == "cuddle" and chat.stop_btn.isVisible()
        grab("comfort")
        send("还是有点难过")
        assert "还在听" in view()
        send("我确实不开心，但请别过来，我想一个人静静")
        assert not visits.chatting
        send("记一下 机密会议信息")
        assert not app.pending_notes(save)
        assert not calls and save.get("chat_history") == old and save.get("memory_facts") == ["历史摘要"]
        assert not chat.details_btn.isVisible()
        chat.edit.setText("机密草稿")
        chat.private_btn.click()
        assert not chat.edit.text() and "旧聊天" in view() and "工作代号甲" not in view()
        chat.private_btn.click()
        send("我把投标材料改了三遍")
        send("还是没通过，心里堵得慌。")
        assert "费了心思" in view()
        chat.edit.setText("机密草稿")
        chat.close()
        assert not chat.edit.text() and not view() and not calls
        print("通过：换行、长段倾诉、昨日互动、本地无外发和无记事、两轮承接及退出清空")
        pet.actions["chat"]()
        assert not chat.private_btn.isChecked()
        send("今天开会被批评，我真的很委屈。")
        until(lambda:"我听到" in view())
        assert len(calls)==1 and "历史摘要" in str(calls) and "旧聊天" in str(calls)
        assert "工作代号甲" not in str(calls) and hint not in str(calls)
        assert not app.pending_notes(save)
        grab("normal")
        chat.details_btn.click()
        chat.share_btn.click()
        assert "分享中" in chat.details_btn.text()
        chat.private_btn.click()
        assert "分享中" not in chat.details_btn.text()
        chat.private_btn.click()
        assert "分享中" not in chat.details_btn.text() and "AI 对话" in chat.mode.text()
        chat.private_btn.click()
        send("本地工作代号乙，今天开会真的好累")
        chat.resize(350, 480)
        grab("narrow")
        pet.actions["toggle_silent"]()
        assert not chat.edit.text() and not view() and len(calls)==1
        assert "工作代号" not in str(save.get("chat_history"))
        print("通过：普通 AI 原有历史隔离、倾诉不提取待办、临时分享切到本机、静默清除")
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
    if os.environ.get("YY_CONTEXT_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if not k.startswith("YUANYUAN_")}
            env.update(**{EDITION.env("PROFILE"): folder}, YY_CONTEXT_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env, check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            for path in logs:
                content = path.read_text(encoding="utf-8")
                assert not any(v in content for v in ("Traceback", "工作代号", "机密草稿", "机密会议信息"))
