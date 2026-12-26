"""离线记事的真实控件、临时数据库与冲突回归。"""
import datetime as dt
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox, QPushButton
from yuanyuan.ai.notes import add_note, due_notes, local_note_reply, mark_reminded, pending_notes
from yuanyuan.engine.notes_dialog import NotesDialog, NoteEditor
from yuanyuan.life.save import Save
from yuanyuan.sense.inbox import ReminderInbox
from yuanyuan.sense.reminders import ReminderScheduler

app = QApplication([])


class Notes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Save(Path(tmp.name) / "db")
        self.addCleanup(self.db.close)
        self.now = dt.datetime(2026, 12, 26, 9, 0).timestamp()
        self.box = self.reload()
        self.d = NotesDialog(dict(get_notes=lambda: pending_notes(self.db), inbox=self.box,
                                  now=lambda: self.now))
        self.addCleanup(self.d.close)
        self.d.show()
        QTest.qWait(20)

    def reload(self):
        return ReminderInbox(self.db, ReminderScheduler(None, self.now), None)

    def create(self, text="买狗粮", due=None):
        self.box.change_note("新建记事", self.now, text=text, due=due)
        self.d._sync()
        return pending_notes(self.db)[-1]

    def click(self, text):
        next(b for b in self.d.scroll.widget().findChildren(QPushButton) if b.text() == text).click()

    def test_create_edit_complete_undo_chain(self):
        note = self.create()
        self.box.change_note("编辑记事", self.now, note, text="买飞盘", due="2026-12-27 10:00")
        changed = pending_notes(self.db)[0]
        self.box.change_note("完成", self.now, changed)
        self.assertEqual(self.reload().completed()[0][2], "买飞盘")
        for expected in ([changed], [note], []):
            self.assertEqual(self.reload().undo(self.now), (1, 0))
            self.assertEqual(pending_notes(self.db), expected)

    def test_untimed_history_reopen(self):
        note = self.create()
        self.click("完成")
        box = self.reload()
        self.assertEqual(box.reopen({box.completed()[0][0]}), (1, 0))
        self.assertEqual(pending_notes(self.db), [note])
        self.assertFalse(due_notes(self.db, dt.datetime.fromtimestamp(self.now)))

    def test_untimed_snooze_and_undo(self):
        note = self.create()
        self.click("10 分钟后提醒")
        self.assertEqual(self.reload().rows()[0][3], self.now + 600)
        self.assertEqual(self.reload().undo(self.now), (1, 0))
        self.assertEqual(pending_notes(self.db), [note])

    def test_stale_editor_preserves_new_arrivals(self):
        original = self.create(due="2026-12-26 09:01")
        editor = NoteEditor(self.d, original)
        self.addCleanup(editor.close)
        editor.show()
        editor.text.setPlainText("草稿")
        mark_reminded(self.db, original["id"], keep_pending=True)
        local_note_reply(self.db, "记一下 另一件事")
        editor.submit.click()
        self.assertTrue(editor.isVisible())
        self.assertIn("变化", editor.hint.text())
        self.assertEqual([n["text"] for n in pending_notes(self.db)], ["买狗粮", "另一件事"])
        self.assertEqual(self.box.undo(self.now), (0, 1))

    def test_backend_failure_keeps_draft(self):
        editor = NoteEditor(self.d, None)
        self.addCleanup(editor.close)
        editor.show()
        editor.text.setPlainText("  ")
        self.assertFalse(editor.submit.isEnabled())
        editor.text.setPlainText("写" * 501)
        self.assertFalse(editor.submit.isEnabled())
        editor.text.setPlainText("买苹果")
        with patch.object(self.db, "set_many", side_effect=sqlite3.OperationalError()):
            editor.submit.click()
        self.assertEqual(editor.text.toPlainText(), "买苹果")
        self.assertFalse(self.box.history)
        self.assertFalse(pending_notes(self.db))
        editor.submit.click()
        self.assertEqual(pending_notes(self.db)[0]["text"], "买苹果")

    def test_modal_preset_custom_cancel_and_reschedule(self):
        def fill():
            editor = app.activeModalWidget()
            editor.text.setPlainText("带狗散步")
            editor.preset(0)
            QTimer.singleShot(40, lambda: app.activeModalWidget().reject())
            editor.custom()
            editor.submit.click()
        QTimer.singleShot(50, fill)
        self.d.create.click()
        before = pending_notes(self.db)[0]
        self.assertEqual(before["due"], "2026-12-27 09:00")
        def pick():
            dialog = app.activeModalWidget()
            dialog.presets[30].click()
            dialog.submit.click()
        QTimer.singleShot(50, pick)
        self.click("改期…")
        self.assertEqual(pending_notes(self.db)[0]["due"], "2026-12-26 09:30:00")
        self.d.undo_button.click()
        self.assertEqual(pending_notes(self.db), [before])

    def test_editor_expired_time_no_save(self):
        editor = NoteEditor(self.d, None)
        self.addCleanup(editor.close)
        editor.text.setPlainText("核对时间")
        editor.preset(10)
        self.now += 601
        editor.accept()
        self.assertIn("已过", editor.hint.text())
        self.assertFalse(pending_notes(self.db))
        editor.preset(None)
        editor.accept()
        self.assertIsNone(pending_notes(self.db)[0]["due"])

    def test_filters_rollover_search_paging(self):
        self.create("读书", "2026-12-27 09:00")
        self.d.tabs.setCurrentIndex(3)
        self.assertIn("1", self.d.heading.text())
        self.now += 15*3600
        self.d._sync()
        self.assertIn("0", self.d.heading.text())
        self.d.tabs.setCurrentIndex(2)
        self.assertIn("1", self.d.heading.text())
        self.now += 9*3600
        self.d._sync()
        self.assertIn("0", self.d.heading.text())
        for i in range(42):
            add_note(self.db, dict(text=f"Project {i}", id=str(i), due=None))
        self.d.tabs.setCurrentIndex(4)
        self.d.more.click()
        self.assertEqual(self.d.page, 1)
        self.d.search.setText("project 38")
        self.assertEqual(self.d.page, 0)
        self.assertIn("1", self.d.heading.text())
        self.click("完成")
        self.assertEqual(self.box.completed()[0][2], "Project 38")

    def test_legacy_due_only_has_stable_identity(self):
        self.db.set("notes", [dict(due="2026-01-01T09:00:00+08:00", extra=42)])
        self.reload()
        note = due_notes(self.db, dt.datetime.fromtimestamp(self.now))[0]
        self.assertEqual(note["text"], "未命名记事")
        self.assertEqual(note["extra"], 42)
        self.assertTrue(note["id"])
        self.reload()
        self.assertEqual(pending_notes(self.db), [note])

    def test_legacy_data_and_cancel_timer(self):
        raw = dict(id="n", text="<b>不渲染</b>", due="2026-12-27T09:00:00Z", extra={"x": 1})
        self.db.set("notes", [None, raw, {"id": "bad", "text": "日期异常", "due": "bad"}])
        self.d._sync()
        self.assertEqual(len(pending_notes(self.db)), 2)
        self.box.change_note("编辑记事", self.now, raw, text=raw["text"], due=None)
        self.assertEqual(pending_notes(self.db)[0]["extra"], raw["extra"])
        self.assertEqual(self.reload().undo(self.now), (1, 0))
        self.assertEqual(self.db.get("notes")[1], raw)

    def test_delete_cleans_only_related_history(self):
        recent = ["提醒摘要"]
        self.d.ctx["clear_recent"] = recent.clear
        first = self.create("要保留")
        second = self.create("仅临时")
        self.box.change_note("编辑记事", self.now, second, text="临时二")
        self.d._sync()
        self.d.search.setText("临时二")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            self.click("删除")
        self.assertEqual(len(pending_notes(self.db)), 2)
        self.assertTrue(recent)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.click("删除")
        self.assertFalse(recent)
        self.assertEqual(pending_notes(self.db), [first])
        self.assertNotIn("临时", str(self.db.get(self.box.JOURNAL)))
        self.assertEqual(self.reload().undo(self.now), (1, 0))

    def test_private_session(self):
        self.box.clear_history(False)
        self.create()
        self.click("完成")
        self.assertTrue(self.box.history)
        self.assertEqual(self.reload().completed(), [])
        self.assertFalse(self.reload().history)

    def test_agenda_sorted_deduplicated_and_reversible(self):
        from yuanyuan.engine.reminder_dialog import ReminderDialog
        self.create()
        self.create("取快递", "2026-12-26 18:00")
        self.create("午饭", "2026-12-26 12:00")
        self.box.change_repeat("新增", self.now, text="晨会",
                               rule=dict(start="2026-12-26T09:30:00", step=1, days=list(range(7))))
        self.assertEqual(len(self.box.rows()), 1)
        d = ReminderDialog(self.box, [], lambda: None, lambda: self.now)
        self.addCleanup(d.close)
        d.show()
        d.tabs.setCurrentIndex(5)
        self.assertFalse(d.toolbar.isVisible())
        self.assertEqual([r[2] for r in d.matches], ["晨会", "午饭", "取快递"])
        d.search.setText("午饭")
        def choose():
            dialog = app.activeModalWidget()
            dialog.presets[10].click()
            dialog.submit.click()
        QTimer.singleShot(50, choose)
        d.schedule({d.matches[0][0]})
        self.assertEqual(len(self.box.upcoming()), 3)
        self.assertEqual(self.box.upcoming()[0][3], self.now + 600)
        self.assertEqual(len(self.box.rows()), 2)
        self.assertEqual(self.reload().undo(self.now), (1, 0))
        self.assertEqual(len(self.reload().rows()), 1)
        self.assertEqual(self.reload().upcoming()[1][2], "午饭")

    def test_future_only_and_expiry_during_reschedule(self):
        from yuanyuan.engine.reminder_dialog import ReminderDialog
        note = self.create("赶车", "2026-12-26 09:01")
        d = ReminderDialog(self.box, [], lambda: None, lambda: self.now)
        self.addCleanup(d.close)
        self.assertEqual(d.tabs.currentIndex(), 5)
        def expire():
            mark_reminded(self.db, note["id"], keep_pending=True)
            dialog = app.activeModalWidget()
            dialog.presets[10].click()
            dialog.submit.click()
        QTimer.singleShot(50, expire)
        d.schedule({d.matches[0][0]})
        self.assertIn("已变化", d.hint.text())
        self.assertFalse(self.box.upcoming())
        self.assertFalse(self.box.rows()[0][4])


if __name__ == "__main__":
    unittest.main()
