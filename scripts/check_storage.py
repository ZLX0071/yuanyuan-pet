"""隔离验证 SQLite 崩溃恢复、磁盘满、只读、备份和损坏处理。"""
from contextlib import closing
import json
import os
from types import SimpleNamespace
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.life.save import InvalidArchive, Save


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="存档 测试")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "pet-缘缘.db"

    def test_pack_identity_and_legacy_backup(self):
        from yuanyuan.life.pack_storage import archive_path
        pets = self.folder / "pets"
        def install(key, name):
            folder = pets / key
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "manifest.json").write_text(json.dumps({"meta": {"name": name}}))
            return folder

        def path(folder):
            return archive_path(self.folder, folder, pets)

        silk, classic, other = [install(key, "缘缘") for key in ("yuanyuan-silk", "yuanyuan", "custom")]
        old = install("luna", "月亮")
        first, second = [install(key, "重名") for key in ("one", "two")]
        legacy = self.folder / "pet-月亮.db"
        ambiguous = self.folder / "pet-重名.db"
        for file in (self.path, legacy, ambiguous):
            with closing(Save(file)) as db:
                db.set("notes", ["旧记事"])
        before = ambiguous.read_bytes()
        with patch("os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            path(silk)
        self.assertEqual(path(silk), self.path)
        external = self.folder / "other/yuanyuan-silk"
        external.mkdir(parents=True)
        self.assertEqual(len({path(p) for p in (silk, classic, other, external, first, second)}), 6)
        for folder in (classic, other, external, first, second):
            with closing(Save(path(folder), recover=False)) as db:
                self.assertIsNone(db.get("notes"))
                db.set("notes", [folder.name])
        self.assertEqual(ambiguous.read_bytes(), before)
        with closing(Save(path(install("custom", "另一只")), recover=False)) as db:
            self.assertEqual(db.get("notes"), ["custom"])
        self.assertEqual(path(install("luna", "改名")), legacy)
        self.assertNotEqual(path(install("new", "月亮")), legacy)
        with closing(Save(path(old), recover=False)) as db:
            backup = db.export(self.folder)
        legacy.write_bytes(b"broken")
        with self.assertRaises(sqlite3.DatabaseError):
            Save(path(old), recover=False)
        Save.restore(path(old), backup)
        with closing(Save(path(old), recover=False)) as db:
            self.assertEqual(db.get("notes"), ["旧记事"])
        index = self.folder / "pack-archives.json"
        for content in ("{", '{"archives":{"x":"pet-缘缘.db"}}', '{"archives":{"x":"pet-../a.db"}}'):
            index.write_text(content, encoding="utf8")
            with self.assertRaises(OSError):
                path(silk)
            self.assertEqual(index.read_text(encoding="utf8"), content)

    def test_read_error_is_not_missing(self):
        with closing(Save(self.path)) as db:
            db.set("notes", ["私人测试"])
            db._conn.set_authorizer(lambda *args: sqlite3.SQLITE_DENY)
            with self.assertRaises(sqlite3.DatabaseError):
                db.get("notes", [])

    def test_real_disk_limit_and_readonly(self):
        with closing(Save(self.path)) as db:
            db.set("notes", ["原内容"])
            pages = db._conn.execute("PRAGMA page_count").fetchone()[0]
            db._conn.execute(f"PRAGMA max_page_count={pages}")
            with self.assertRaises(sqlite3.OperationalError):
                db.set_many({"notes": [], "large": "x" * 500000})
            self.assertEqual(db.get("notes"), ["原内容"])
            self.assertIn("空间", db.problem)
            db._conn.execute("PRAGMA max_page_count=10000")
            db._conn.execute("PRAGMA query_only=ON")
            with self.assertRaises(sqlite3.OperationalError):
                db.probe()
            self.assertIn("只读", db.problem)
            db._conn.execute("PRAGMA query_only=OFF")
            db.probe()
            self.assertFalse(db.problem)
        with closing(Save(self.path)) as db:
            self.assertEqual(db.get("notes"), ["原内容"])
            self.assertIsNone(db.get("large"))

    def test_interrupted_transaction(self):
        with closing(Save(self.path)) as db:
            db.set_many({"notes": ["已提交"], "focus_session": {"remaining": 300}})
        script = """
import sqlite3, os, sys
conn = sqlite3.connect(sys.argv[1])
conn.execute('PRAGMA cache_size=2')
conn.execute('BEGIN IMMEDIATE')
conn.execute("UPDATE kv SET value='[]' WHERE key='notes'")
conn.execute("INSERT INTO kv VALUES ('scratch', zeroblob(400000))")
os._exit(27)
"""
        child = subprocess.run([sys.executable, "-c", script, self.path], timeout=15)
        self.assertEqual(child.returncode, 27)
        with closing(Save(self.path, recover=False)) as db:
            self.assertEqual(db.get("notes"), ["已提交"])
            self.assertEqual(db.get("focus_session"), {"remaining": 300})
            self.assertIsNone(db.get("scratch"))

    def test_snapshot_recovery(self):
        with closing(Save(self.path)) as db:
            db.set("notes", ["原内容"])
            backup = db.export(self.folder)
            db.set("notes", ["已修改"])
            self.assertNotEqual(backup, db.export(self.folder))
        self.path.write_bytes(b"broken archive" * 100)
        original = self.path.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            Save(self.path, recover=False)
        self.assertEqual(self.path.read_bytes(), original)
        with self.assertRaises(ValueError):
            Save.restore(self.path, self.path)
        with patch("os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            Save.restore(self.path, backup)
        self.assertEqual(self.path.read_bytes(), original)
        old = Save.restore(self.path, backup)
        self.assertEqual(old.read_bytes(), original)
        with closing(Save(self.path, recover=False)) as db:
            self.assertEqual(db.get("notes"), ["原内容"])
        self.assertEqual(list(backup.parent.iterdir()), [backup])

    def test_startup_readonly(self):
        from yuanyuan.engine.storage_dialog import open_save
        with closing(Save(self.path)) as db:
            db.set("notes", ["只读存档"])
        original = self.path.read_bytes()
        self.path.chmod(0o444)
        try:
            if os.access(self.path, os.W_OK):
                self.skipTest("当前进程可写只读文件")
            with self.assertRaises(sqlite3.OperationalError):
                open_save(self.path, smoke=True)
            self.assertEqual(self.path.read_bytes(), original)
        finally:
            self.path.chmod(0o600)
        with closing(open_save(self.path, smoke=True)) as db:
            self.assertEqual(db.get("notes"), ["只读存档"])

    def test_reject_wrong_or_partial_archive(self):
        with closing(Save(self.path)) as db:
            db.set("notes", ["示例"])
            backup = db.export(self.folder)
        old = self.path.read_bytes()
        journal = Path(str(backup) + "-journal")
        journal.touch()
        with self.assertRaises(ValueError):
            Save.restore(self.path, backup)
        journal.unlink()
        backup.write_bytes(b"truncated" * 50)
        with self.assertRaises(sqlite3.DatabaseError):
            Save.restore(self.path, backup)
        self.assertEqual(self.path.read_bytes(), old)

    def test_invalid_archive_never_replaces_current_file(self):
        from yuanyuan.engine.storage_dialog import open_save
        backup = self.folder / "备份" / self.path.name
        backup.parent.mkdir()
        original = b"damaged original" * 100
        self.path.write_bytes(original)
        schema = "key TEXT PRIMARY KEY, value TEXT"
        for name, columns, rows in (
            ("缺少主键", "key TEXT, value TEXT", [("notes", "[]")]),
            ("重复键", "key TEXT, value TEXT", [("notes", "[]"), ("notes", "[1]")]),
            ("复合主键", "key TEXT, value TEXT, PRIMARY KEY(key, value)", [("notes", "[]")]),
            ("列类型错误", "key TEXT PRIMARY KEY, value BLOB", [("notes", "[]")]),
            ("连续天数异常", schema, [("streak", '"invalid"')]),
            ("连续天数溢出", schema, [("streak", "1e999")]),
        ):
            with self.subTest(case=name):
                backup.unlink(missing_ok=True)
                with closing(sqlite3.connect(backup)) as conn, conn:
                    conn.execute(f"CREATE TABLE kv ({columns})")
                    conn.executemany("INSERT INTO kv VALUES (?, ?)", rows)
                before = backup.read_bytes()
                with self.assertRaises(InvalidArchive):
                    Save.restore(self.path, backup)
                self.assertEqual(self.path.read_bytes(), original)
                self.assertFalse(list(self.folder.glob("*.corrupt-*")))
                with self.assertRaises(InvalidArchive):
                    with closing(open_save(backup, smoke=True)):
                        pass
                self.assertEqual(backup.read_bytes(), before)

    def test_restore_needs_saved_progress(self):
        backup = self.folder / "备份" / self.path.name
        backup.parent.mkdir()
        original = b"damaged original" * 100
        self.path.write_bytes(original)
        for fields in ({}, {"session_open": True, "storage_checked_ns": 123}):
            with self.subTest(fields=fields):
                with closing(Save(backup)) as db:
                    db.set_many(fields)
                with self.assertRaises(InvalidArchive):
                    Save.restore(self.path, backup)
                self.assertEqual(self.path.read_bytes(), original)

    def test_legacy_restore_without_metadata(self):
        self.path.write_bytes(b"damaged original" * 100)
        backup = self.folder / "旧版" / self.path.name
        backup.parent.mkdir()
        with closing(sqlite3.connect(backup)) as conn, conn:
            conn.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT)")
            conn.executemany("INSERT INTO kv VALUES (?, ?)", [("streak", '"12"'), ("extension", "42")])
        Save.restore(self.path, backup)
        with closing(Save(self.path, recover=False)) as db:
            db.probe()
            self.assertEqual(db.get("streak"), "12")
            self.assertEqual(db.get("extension"), 42)

    def test_locked(self):
        with closing(Save(self.path)) as db, closing(sqlite3.connect(self.path)) as other:
            db.set("safe", 2)
            other.execute("BEGIN EXCLUSIVE")
            with self.assertRaises(sqlite3.OperationalError):
                db.get("safe", 0)
            self.assertIn("占用", db.problem)
            other.rollback()
            self.assertEqual(db.get("safe"), 2)

    def test_storage_dialog(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
        from yuanyuan.engine.storage_dialog import StorageDialog, space_warning, open_save
        app = QApplication.instance() or QApplication([])
        with patch("shutil.disk_usage", return_value=SimpleNamespace(free=1024)):
            self.assertIn("空间", space_warning(self.folder))
        with closing(Save(self.path)) as db:
            db.set("notes", ["私密示例"])
            ui = StorageDialog(self.folder, save=db, interrupted=True)
            ui.show()
            app.processEvents()
            self.assertTrue(ui.backup.isVisible())
            with patch.object(QFileDialog, "getExistingDirectory", return_value=""):
                ui.backup.click()
                self.assertFalse(list(self.folder.glob("Yuanyuan-*")))
            with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.folder)):
                ui.backup.click()
                self.assertIn("已校验", ui.status.text())
            db._conn.execute("PRAGMA query_only=ON")
            ui.retry.click()
            self.assertIn("只读", ui.status.text())
            db._conn.execute("PRAGMA query_only=OFF")
            ui.retry.click()
            self.assertIn("通过", ui.status.text())
            ui.close()
        backup, = self.folder.glob("Yuanyuan-*/*.db")
        self.path.write_bytes(b"invalid" * 300)
        dialog = StorageDialog(self.folder, error=InvalidArchive(), damaged=self.path)
        dialog.show()
        app.processEvents()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(backup), "")), \
                patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel) as ask, \
                patch.object(QMessageBox, "information"):
            dialog.restore.click()
            self.assertEqual(self.path.read_bytes(), b"invalid" * 300)
            ask.return_value = QMessageBox.StandardButton.Yes
            good = backup.read_bytes()
            with closing(sqlite3.connect(backup)) as conn, conn:
                conn.execute("INSERT INTO kv VALUES ('streak', '[1]')")
            dialog.restore.click()
            self.assertIn("原存档未替换", dialog.status.text())
            self.assertEqual(self.path.read_bytes(), b"invalid" * 300)
            self.assertFalse(dialog.result())
            backup.write_bytes(good)
            dialog.restore.click()
            self.assertTrue(dialog.result())
        with closing(open_save(self.path, smoke=True)) as db:
            self.assertEqual(db.get("notes"), ["私密示例"])

    def test_bad_row(self):
        with closing(Save(self.path)) as db:
            db.set("notes", [])
            with db._conn:
                db._conn.execute("UPDATE kv SET value='{'")
        with self.assertRaises(sqlite3.DatabaseError):
            Save(self.path, recover=False)
        self.assertFalse(list(self.folder.glob("*.corrupt-*")))


if __name__ == "__main__":
    unittest.main()
