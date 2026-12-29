"""本地记事和 AI 错误路径。仅临时数据库、模拟 DNS 与 HTTP。"""
import datetime as dt
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.profile import EDITION

from yuanyuan.ai import memory, notes
from yuanyuan.ai.provider import AIError, Provider, load_ai_config
from yuanyuan.life.save import Save


class Offline(unittest.TestCase):
    now = dt.datetime(2026, 12, 31, 23, 55, 30)

    def test_snooze_and_legacy_notes(self):
        self.save.set("notes", [
            dict(id="old", text="已归档", reminded=True),
            dict(id="n", text="喂狗", due=self.now.isoformat(), reminded=False, extra=42)])
        notes.mark_reminded(self.save, "n", keep_pending=True)
        self.assertEqual([i["id"] for i in notes.pending_notes(self.save)], ["n"])
        self.assertFalse(notes.due_notes(self.save, self.now))
        self.assertFalse(notes.snooze_note(self.save, "missing", self.now))
        self.assertTrue(notes.snooze_note(self.save, "n", self.now))
        db = Save(self.save.path)
        self.addCleanup(db.close)
        self.assertFalse(notes.due_notes(db, self.now + dt.timedelta(seconds=599)))
        due = notes.due_notes(db, self.now + dt.timedelta(minutes=10))
        self.assertEqual([n["extra"] for n in due], [42])
        notes.delete_note(db, "n")
        self.assertFalse(notes.pending_notes(db))
        self.assertEqual(db.get("notes")[0]["id"], "old")

    def test_preserve_storage_on_failure(self):
        from yuanyuan.config import save_section
        from sqlite3 import OperationalError
        self.path.write_bytes(b"\xff")
        with self.assertRaises(OSError):
            save_section(self.path, "ui", {})
        self.assertEqual(self.path.read_bytes(), b"\xff")
        self.path.unlink()
        save_section(self.path, "ai", {"api_key": "fake"})
        original = self.path.read_bytes()
        with patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            save_section(self.path, "ui", {"scale": 1})
        self.assertEqual(self.path.read_bytes(), original)
        with patch("sqlite3.connect", side_effect=OperationalError("database is locked")), \
                patch.object(Save, "_quarantine") as quarantine, self.assertRaises(OperationalError):
            Save(self.save.path)
        quarantine.assert_not_called()

    def setUp(self):
        env = patch.dict("os.environ", {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.json"
        self.save = Save(Path(tmp.name) / "test.db")
        self.addCleanup(self.save.close)
        dns = patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))])
        dns.start()
        self.addCleanup(dns.stop)
        opener = patch("urllib.request.build_opener")
        self.open = opener.start().return_value.open
        self.addCleanup(opener.stop)

    def test_reminders(self):
        for body in ("买狗粮", "10分钟后 喝水", "明天 09：30 开会", "2027-01-02 09:30 出发"):
            self.assertIn("本机", notes.local_note_reply(self.save, "记一下 " + body, self.now))
        due = self.now + dt.timedelta(minutes=10)
        self.assertFalse(notes.due_notes(self.save, due - dt.timedelta(seconds=1)))
        item, = notes.due_notes(self.save, due)
        self.assertEqual(item["text"], "喝水")
        notes.mark_reminded(self.save, item["id"])
        self.assertFalse(notes.due_notes(self.save, due))
        self.assertEqual(notes.due_notes(self.save, dt.datetime(2027, 1, 1, 9, 30))[0]["text"], "开会")
        self.open.assert_not_called()

    def test_bad_times(self):
        for body in ("", "0分钟后 喝水", "明天 25:00 开会", "今天 09:00 开会", "1小时后"):
            notes.local_note_reply(self.save, "记一下 " + body, self.now)
        self.assertFalse(notes.pending_notes(self.save))

    def test_offset(self):
        notes.add_note(self.save, {"due": "2026-01-01T09:00:00+08:00"})
        self.assertEqual(len(notes.due_notes(self.save, self.now)), 1)

    def test_environment(self):
        self.path.write_text('{"ai":{"api_key":"old","base_url":"https://other.invalid"}}')
        with patch.dict("os.environ", {EDITION.env("AI_API_KEY"): "mock"}):
            with self.assertRaises(AIError):
                load_ai_config(self.path)
            with patch.dict("os.environ", {EDITION.env("AI_BASE_URL"): "http://test.invalid/v1"}):
                with self.assertRaises(AIError):
                    load_ai_config(self.path)
            with patch.dict("os.environ", {EDITION.env("AI_BASE_URL"): "https://test.invalid/v1"}):
                cfg = load_ai_config(self.path)
                self.assertEqual(cfg["model"], "deepseek-v4.1-flash")
                self.open.return_value = io.BytesIO(
                    b'{"choices":[{"message":{"content":"OK"}}],"usage":{"total_tokens":9}}')
                self.assertEqual(Provider(cfg).chat([]), ("OK", 9))
                req = self.open.call_args.args[0]
                self.assertEqual(req.full_url, "https://test.invalid/v1/chat/completions")
                self.assertEqual(req.get_header("Authorization"), "Bearer mock")
                self.assertNotIn(b"mock", req.data)
        with patch.dict("os.environ", {EDITION.env("AI_API_KEY"): ""}):
            self.assertIsNone(load_ai_config(self.path))

    def test_trusted_gateway(self):
        host = "gateway.example.invalid"
        env = {EDITION.env("AI_API_KEY"): "dummy", EDITION.env("AI_TRUSTED_HOST"): host,
               EDITION.env("AI_BASE_URL"): f"https://{host}/v1"}
        def dns(ip):
            return [(0, 0, 0, "", (ip, 443))]
        with patch.dict("os.environ", env), patch("socket.getaddrinfo") as lookup:
            for ip in ("10.1.1.4", "192.168.1.1", "172.16.2.4"):
                lookup.return_value = dns(ip)
                client = Provider(load_ai_config(self.path))
                self.open.return_value = io.BytesIO(b'{"choices":[{"message":{"content":"OK"}}]}')
                self.assertEqual(client.chat([])[0], "OK")
            for changes in ({EDITION.env("AI_TRUSTED_HOST"): "other.invalid"},
                            {EDITION.env("AI_TRUSTED_HOST"): ""},
                            {EDITION.env("AI_BASE_URL"): f"https://{host}:8443/v1"},
                            {EDITION.env("AI_BASE_URL"): f"http://{host}/v1"},
                            {EDITION.env("AI_BASE_URL"): "https://localhost",
                             EDITION.env("AI_TRUSTED_HOST"): "localhost"}):
                with patch.dict("os.environ", changes), self.assertRaises(AIError):
                    load_ai_config(self.path)
            for ip in ("127.0.0.1", "169.254.169.254", "0.0.0.0", "::1", "fd00::1", "100.64.0.1"):
                lookup.return_value = dns("172.16.1.1") + dns(ip)
                with self.assertRaises(AIError):
                    client.chat([])
        self.path.write_text('{"ai":{"environment":true,"api_key":"dummy",'
                             '"base_url":"https://gateway.example.invalid/v1"}}')
        with patch.dict("os.environ", {EDITION.env("AI_TRUSTED_HOST"): host}), \
                patch("socket.getaddrinfo", return_value=dns("10.1.1.4")), self.assertRaises(AIError):
            load_ai_config(self.path)

    def test_config(self):
        for data in (b"[]", b'{"ai":1}', b"\xff"):
            self.path.write_bytes(data)
            self.assertIsNone(load_ai_config(self.path))
        for url in ("http://example.org/v1", "https://example.org:abc", "https://test@example.org", None):
            with self.assertRaises(AIError):
                Provider({"api_key": "dummy", "base_url": url})

    def test_private_errors(self):
        client = Provider({"api_key": "dummy"})
        for raw in (b"private", b'{"private":true}', b'{"choices":[{"message":{"content":[]}}]}'):
            self.open.return_value = io.BytesIO(raw)
            with self.assertRaises(AIError) as exc:
                client.chat([])
            self.assertNotIn("private", str(exc.exception))
        self.open.side_effect = HTTPError("", 401, "private", {}, io.BytesIO(b"private"))
        with self.assertRaisesRegex(AIError, "401$"):
            client.chat([])

    def test_memory(self):
        self.save.set("chat_history", [{"role": "user", "content": "test"}] * 20)
        provider = Mock()
        provider.chat.return_value = ('["private"]', 1)
        with redirect_stdout(io.StringIO()) as log:
            self.assertEqual(memory.maintain(self.save, provider), ["private"])
        self.assertNotIn("private", log.getvalue())


if __name__ == "__main__":
    unittest.main()
