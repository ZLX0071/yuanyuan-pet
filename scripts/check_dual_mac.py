"""Run against a freshly prepared dual Mac tree. No network or Keychain access."""
from contextlib import closing
import json
import os
import shutil
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from prepare_dual_mac import endpoint


def profiles_and_locks(root, folder):
    from yuanyuan.local_profiles import LocalProfiles
    from yuanyuan.instance import InstanceLocks
    from yuanyuan.profile import EDITION

    assert EDITION.dual
    community = folder / "YuanyuanPetCommunity"
    pair = LocalProfiles(community, [])
    assert pair.active == community
    for profile in (community, pair.personal):
        (profile / "data").mkdir(parents=True)
    shutil.copytree(root / "pets" / pair.curly.name, pair.curly)
    assert LocalProfiles(community, []).active == pair.personal
    pair.remember()
    assert LocalProfiles(community, []).active == community
    assert LocalProfiles(community, ["--pack", str(pair.curly)]).active == pair.personal
    assert LocalProfiles(community, ["--pack=" + str(pair.corgi)]).active == community
    pair.choice.write_bytes(b"\xff")
    assert LocalProfiles(community, []).active == pair.personal
    with patch("yuanyuan.ai.work_service.work_config") as work:
        assert pair.ai_config(pair.corgi, 0) is None
        assert pair.ai_config(pair.curly, 0) is None
        work.assert_not_called()

    personal = InstanceLocks(pair.personal, pair.personal)
    dual = InstanceLocks(community, pair.personal)
    other = InstanceLocks(community, community)
    assert personal.acquire() is None
    assert dual.acquire()[0] == pair.personal / "data"
    assert other.acquire() is None  # partial acquisition rolled back
    personal.release()
    other.release()
    assert dual.acquire() is None
    assert personal.acquire()[0] == pair.personal / "data"
    for profile in (community, pair.personal):
        (profile / "data" / f".recall-{os.getpid()}").touch()
        assert dual.requested() and not dual.requested()
    dual.release()
    return pair


def single_turn_chat(pair, cfg):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QPushButton, QSystemTrayIcon
    from yuanyuan import app
    from yuanyuan.local_profiles import LocalProfiles
    original = QApplication.exec
    history = [{"role": "user", "content": "PRIVATE_HISTORY"}] * 20
    seen = []

    def run(qapp):
        def send():
            panel = next(w for w in qapp.topLevelWidgets() if isinstance(w, app.CompanionPanel))
            chat = next(w for w in qapp.topLevelWidgets() if isinstance(w, app.ChatWindow))
            buttons = {b.text(): b for b in panel.findChildren(QPushButton)}
            seen.append((panel.window.pack.name, buttons["缘缘 · 白色卷毛"].isEnabled(),
                         buttons["杏仁 · 柯基"].isEnabled()))
            assert panel.window.gait.STRIDE["walk"] > 160 and app.rig.active.LABEL == "奶油卷毛"
            panel.life.save.set_many({"memory_facts": ["PRIVATE_FACT"], "chat_history": history})
            panel.actions["chat"]()
            chat.send_requested.emit("今天阳光很好")
        QTimer.singleShot(80, send)
        return original()

    with patch.object(app, "PROJ_ROOT", pair.community), \
            patch.object(LocalProfiles, "ai_config", return_value=cfg), \
            patch.object(app.Provider, "chat", return_value=("你好呀", 3)) as outgoing, \
            patch("yuanyuan.ai.conversation.extract_note") as extract, \
            patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(QApplication, "exec", run):
        assert app.main(["--pack", str(pair.curly), "--smoke", "1.1"]) == 0
        assert seen == [("缘缘", False, True)], seen
        outgoing.assert_called_once()
        extract.assert_not_called()
        messages = outgoing.call_args.args[0]
        assert len(messages) == 2 and messages[-1]["content"] == "今天阳光很好"
        assert "PRIVATE_" not in repr(messages)
        db = pair.personal / "data/pet-缘缘.db"
        assert db.is_file()
        from yuanyuan.life.save import Save
        with closing(Save(db)) as save:
            assert save.get("chat_history") == history
            assert save.get("memory_facts") == ["PRIVATE_FACT"]
        assert not (pair.community / "data/pet-缘缘.db").exists()


def main(root):
    sys.path.insert(0, str(root / "src"))
    from yuanyuan.ai import provider as api, work_service as service
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "test.json"
        good = dict(base_url="https://chat.example.invalid/v1", model="test", address="10.0.0.8")
        for bad in (dict(api_key="dummy"), dict(base_url="http://example.invalid"),
                    dict(address="127.0.0.1"), dict(address="8.8.8.8")):
            config.write_text(json.dumps({**good, **bad}))
            try:
                endpoint(config)
            except ValueError:
                continue
            raise AssertionError(bad.keys())
        config.write_text(json.dumps(good))
        url, model, addr = endpoint(config)
        pair = profiles_and_locks(root, Path(folder).resolve())
        with patch.object(service, "WORK_URL", url), patch.object(service, "WORK_ADDRESS", addr), \
                patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("禁止联网")):
            conn = service._OfficeConnection("chat.example.invalid")
            assert conn.host == "chat.example.invalid" and conn._context.check_hostname
            with patch("socket.create_connection") as dial:
                conn._connect_direct((conn.host, 443), 3, None)
                dial.assert_called_once_with((addr, 443), 3, None)
            cfg = dict(api.DEFAULT_CONFIG, keychain=True, api_key="dummy", base_url=url, model=model)
            client = api.Provider(cfg)
            assert not any(isinstance(h, api.urllib.request.ProxyHandler) for h in client._opener.handlers)
            assert any(isinstance(h, api._NoRedirect) for h in client._opener.handlers)
            client.cfg["base_url"] = "https://other.example.invalid"
            try:
                client.chat([])
            except api.AIError:
                pass
            else:
                raise AssertionError("changed destination")
            single_turn_chat(pair, cfg)
    print("dual Mac endpoint, single-turn privacy, profile and lock tests passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
