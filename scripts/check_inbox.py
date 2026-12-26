"""提醒中心筛选、跨页批量操作、撤销和写入故障。只用临时 SQLite。"""
import datetime as dt
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QKeySequence
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog, QPushButton
from yuanyuan.ai.notes import add_note, mark_many_reminded
from yuanyuan.engine.reminder_dialog import PAGE_SIZE, ReminderDialog
from yuanyuan.engine.schedule_dialog import ScheduleDialog
from yuanyuan.engine.repeat_dialog import RepeatDialog
from yuanyuan.engine.work_calendar_dialog import WorkCalendarDialog
from yuanyuan.sense import recurrence, china_calendar as china
from yuanyuan.life.save import Save
from yuanyuan.sense.calendar import CalendarWatch
from yuanyuan.sense.inbox import ReminderInbox
from yuanyuan.sense.reminders import ReminderScheduler

app = QApplication([])


class InboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.save = Save(self.folder / "test.db")
        self.addCleanup(self.save.close)
        self.now = dt.datetime(2026, 1, 1, 10, 0).timestamp()
        self.notes = [dict(id=str(i), text=f"项目 Review {i}", due="2026-01-01 09:10",
                           reminded=True, awaiting_done=True, extra=i) for i in range(75)]
        self.notes += [dict(id="future", text="尚未到期", due="2099-01-01 00:00", reminded=False)]
        self.save.set("notes", self.notes)
        self.r = ReminderScheduler(None, self.now)
        self.watch = CalendarWatch(self.folder)
        self.box = ReminderInbox(self.save, self.r, self.watch)
        self.box.record({"deadline": self.now, "count": 1}, [("water", "")], [("test", self.now)])
        self.box.respond("rest", True, self.now)
        self.changed = Mock()
        self.dialog = self.open()

    def test_polling_lifetime(self):
        self.assertTrue(self.dialog.timer.isActive())
        self.dialog.close()
        self.assertFalse(self.dialog.timer.isActive())
        self.dialog.show()
        self.assertTrue(self.dialog.timer.isActive())
        self.dialog.hide()
        self.assertFalse(self.dialog.timer.isActive())

    def open(self):
        dialog = ReminderDialog(self.box, [], self.changed, lambda: self.now)
        self.addCleanup(dialog.close)
        dialog.show()
        QTest.qWait(30)
        return dialog

    def test_filter_scope_and_pages(self):
        d = self.dialog
        self.assertEqual(len(d.matches), 78)
        d.select_page.click()
        self.assertEqual(len(d.selected), PAGE_SIZE)
        d.forward.click()
        self.assertFalse(d.selected)
        d.category.setCurrentIndex(d.category.findData("note"))
        self.assertEqual(len(d.matches), 75)
        d.select_all.click()
        self.assertEqual(len(d.selected), 75)
        d.search.setText("review 09:10 项目")
        self.assertFalse(d.selected)
        d.select_all.click()
        add_note(self.save, dict(id="new", text="项目 review 新", due="2026-01-01 09:10",
                                 reminded=True, awaiting_done=True))
        d.refresh()
        self.assertEqual(len(d.selected), 75)
        self.assertNotIn("note:new", d.selected)
        d.done.click()
        self.assertEqual([n["id"] for n in self.save.get("notes")], ["future", "new"])
        self.assertEqual(len(self.box.items), 4)
        d.close()
        reopened = self.open()
        reopened.undo_button.click()
        self.assertEqual(self.save.get("notes")[:-1], self.notes)
        self.assertEqual(self.save.get("notes")[-1]["id"], "new")
        self.assertEqual(self.changed.call_count, 2)
        self.assertEqual(len(reopened.matches), 79)

    def test_single_and_bulk_snooze(self):
        d = self.dialog
        d.search.setText("Review 74")
        card = d.checks["note:74"].parentWidget()
        next(b for b in card.findChildren(QPushButton) if b.text() == "完成").click()
        self.assertFalse(d.matches)
        d.undo_button.click()
        self.assertEqual(self.save.get("notes"), self.notes)
        d.reset_filters()
        d.select_all.click()
        d.delay.click()
        self.assertEqual(sum(r[4] for r in self.box.rows()), 79)
        d.tabs.setCurrentIndex(1)
        self.assertFalse(d.selected)
        self.assertEqual(self.r.items["water"]["next"], self.now + 600)
        d.undo_button.click()
        self.assertEqual(d.tabs.currentIndex(), 0)
        self.assertEqual(self.r.items["water"]["next"], self.now + 2700)
        self.assertEqual(self.save.get("notes"), self.notes)
        self.assertEqual(sum(r[4] for r in self.box.rows()), 1)
        d.search.setText("不会命中")
        self.assertFalse(d.done.isEnabled())
        d.tabs.setCurrentIndex(3)
        self.assertFalse(d.toolbar.isVisible())

    def test_write_failure_and_undo_conflict(self):
        d = self.dialog
        d.select_all.click()
        initial = self.box.rows()
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("test")):
            d.done.click()
        self.assertEqual(self.box.rows(), initial)
        self.assertFalse(self.box.history)
        self.assertTrue(d.selected)
        d.delay.click()
        mark_many_reminded(self.save, {"1"}, keep_pending=True)
        self.box.respond("water", False, self.now + 5)
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("test")):
            d.undo_button.click()
        self.assertTrue(self.box.history)
        d.undo_button.click()
        self.assertIn("2 条已变化", d.hint.text())
        self.assertFalse(self.box.history)
        self.assertNotIn("water", self.box.items)
        self.assertEqual(self.save.get("notes")[1]["due"], "2026-01-01 10:10:00")

    def test_keyboard_and_reopen(self):
        d = self.dialog
        d.raise_()
        d.activateWindow()
        d.tabs.setCurrentIndex(3)
        self.assertTrue(QTest.qWaitForWindowActive(d, 2500))
        QTest.keySequence(d, QKeySequence(QKeySequence.StandardKey.Find))
        self.assertEqual(d.tabs.currentIndex(), 0)
        self.assertTrue(d.search.hasFocus())
        d.checks["note:0"].click()
        d.done.click()
        self.assertEqual(len(self.box.history), 1)
        d.undo_button.setFocus()
        QTest.keySequence(d, QKeySequence(QKeySequence.StandardKey.Undo))
        self.assertFalse(self.box.history)
        self.assertEqual(self.save.get("notes"), self.notes)

    def test_restart_and_history_limit(self):
        for i in range(11):
            self.box.apply_many([f"note:{i}"], False, self.now)
        self.assertEqual(len(self.box.history), 10)
        self.box.undo()
        db = Save(self.save.path)
        self.addCleanup(db.close)
        restored = ReminderInbox(db, self.r, self.watch)
        self.assertEqual(restored.rows(), self.box.rows())
        self.assertEqual(len(restored.history), 9)
        self.assertEqual(db.get("notes"), self.notes[10:])

    def test_custom_batch_and_restart(self):
        d = self.dialog
        d.select_all.click()
        original = self.box.rows()
        def tomorrow():
            dialog = app.activeModalWidget()
            dialog.presets[0].click()
            dialog.submit.click()
        QTimer.singleShot(50, tomorrow)
        d.plan.click()
        target = dt.datetime(2026, 1, 2, 9).timestamp()
        self.assertIn("78 条", d.hint.text())
        box = self.reload_box()
        self.assertEqual(box.reminders.items["water"]["next"], target)
        self.assertEqual(sum(r[4] and r[3] == target for r in box.rows()), 78)
        self.assertEqual(box.wake(target - 1), [])
        self.assertEqual(box.undo(), (78, 0))
        self.assertEqual(self.reload_box().rows(), original)
        self.assertEqual(self.save.get("notes"), self.notes)

    def test_custom_single_and_undo_to_previous_plan(self):
        d = self.dialog
        d.tabs.setCurrentIndex(1)
        original = self.box.rows()
        card = d.checks["rest"].parentWidget()
        plan = next(b for b in card.findChildren(QPushButton) if b.text() == "改期…")
        target = dt.datetime(2027, 1, 3, 12, 37)
        def pick():
            dialog = app.activeModalWidget()
            dialog.date.setDate(target.date())
            dialog.time.setTime(target.time())
            dialog.submit.click()
        QTimer.singleShot(50, pick)
        plan.click()
        self.assertEqual(d.matches[0][3], target.timestamp())
        self.assertEqual(self.box.apply_many(["rest"], True, self.now, target=target.timestamp()), 0)
        self.assertEqual(len(self.box.history), 1)
        box = self.reload_box()
        box.apply_many(["rest"], True, self.now, target=self.now + 60)
        self.assertEqual(self.reload_box().undo(), (1, 0))
        box = self.reload_box()
        self.assertEqual(box.reminders.items["rest"]["next"], target.timestamp())
        self.assertEqual(box.undo(), (1, 0))
        self.assertEqual(self.reload_box().rows(), original)

    def test_invalid_clock_and_cancel(self):
        self.now = dt.datetime(2026, 12, 31, 23, 55, 47).timestamp()
        d = self.dialog
        dialog = ScheduleDialog(d, d.matches[:1], lambda: self.now)
        self.addCleanup(dialog.close)
        for minutes in (10, 30, 60, 120):
            dialog.presets[minutes].click()
            self.assertEqual(dialog.target, self.now + 60 * minutes)
        dialog.presets[0].click()
        self.assertEqual(dialog.target, dt.datetime(2027, 1, 1, 9).timestamp())
        self.now = dialog.target
        dialog.accept()
        self.assertFalse(dialog.result())
        self.assertFalse(dialog.submit.isEnabled())
        self.assertIn("未来", dialog.preview.text())
        d.checks["note:0"].click()
        QTimer.singleShot(50, lambda: app.activeModalWidget().reject())
        d.plan.click()
        self.assertEqual(d.selected, {"note:0"})
        self.assertFalse(self.box.records)
        for invalid in (self.now, self.now - 1, True, "invalid", float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                self.box.apply_many(d.selected, True, self.now, target=invalid)
        self.assertEqual(self.save.get("notes"), self.notes)

    def test_stale_batch_and_storage_error(self):
        d = self.dialog
        d.select_all.click()
        def change():
            self.box.apply_many({"note:1"}, True, self.now)
            app.activeModalWidget().submit.click()
        QTimer.singleShot(50, change)
        d.plan.click()
        self.assertIn("未改期", d.hint.text())
        self.assertEqual(len(d.selected), 77)
        before = self.box.rows()
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("full")):
            QTimer.singleShot(50, lambda: app.activeModalWidget().submit.click())
            d.plan.click()
        self.assertIn("未能保存", d.hint.text())
        self.assertEqual(before, self.reload_box().rows())
        self.assertEqual(len(self.box.records), 1)

    def test_repeat_rules_and_calendar_boundaries(self):
        def stamp(value):
            return dt.datetime.fromisoformat(value).timestamp()

        for start, days, step, expected in (
            ("2026-01-01 09:00", [], 1, "2026-01-02 09:00"),
            ("2026-01-01 09:00", [], 3, "2026-01-04 09:00"),
            ("2026-01-03 09:00", list(range(5)), 1, "2026-01-05 09:00"),
            ("2026-01-01 09:00", [3], 1, "2026-01-08 09:00"),
            ("2026-01-01 09:00", [0, 2], 2, "2026-01-12 09:00"),
            ("2028-02-29 09:00", [], 1, "2028-02-29 09:00"),
        ):
            rule = dict(start=start, step=step, days=days)
            self.assertEqual(recurrence.occurrence(rule, self.now), stamp(expected))
            self.assertEqual(recurrence.occurrence(rule, stamp(expected), previous=True), stamp(expected))
        rule = dict(start="2026-01-01 09:00", step=1, days=list(range(5)))
        self.assertEqual(recurrence.occurrence(rule, stamp("2026-01-02 09:00")), stamp("2026-01-05 09:00"))
        for invalid in (dict(rule, days=[-1]), dict(rule, step=0), dict(rule, start="bad"), {}):
            with self.assertRaises(ValueError):
                self.box.change_repeat("新增", self.now, text="测试", rule=invalid)
        self.assertFalse(self.box.records)

    def test_repeat_late_wake_snooze_skip_and_complete(self):
        def stamp(value):
            return dt.datetime.fromisoformat(value).timestamp()

        rule = dict(start="2026-01-01 11:00", step=1, days=[])
        key = self.box.change_repeat("新增", self.now, text="遛狗", rule=rule)
        box = self.reload_box()
        self.assertEqual(box.wake(stamp("2026-01-01 10:59")), [])
        late = stamp("2026-01-10 11:01")
        self.assertEqual(box.wake(late), [key])
        self.assertEqual(box.items[key]["at"], stamp("2026-01-10 11:00"))
        box.persist()
        box = self.reload_box()
        self.assertEqual(box.wake(late), [])
        target = stamp("2026-01-12 15:30")
        box.apply_many([key], True, late, target=target)
        box = self.reload_box()
        self.assertFalse(box.wake(target - 1))
        box.change_repeat("跳过", late, key=key)
        self.assertEqual(box.items[key]["at"], stamp("2026-01-11 11:00"))
        self.assertFalse(box.completed())
        box = self.reload_box()
        self.assertEqual(box.undo(), (1, 0))
        self.assertEqual(box.items[key]["at"], target)
        self.assertEqual(box.wake(target), [key])
        box.persist()
        self.assertEqual(box.undo(), (0, 1))
        box.apply_many([key, "note:1"], False, target)
        self.assertEqual(box.items[key]["at"], stamp("2026-01-13 11:00"))
        box = self.reload_box()
        self.assertEqual(len(box.completed()), 2)
        self.assertEqual(box.undo(), (2, 0))
        self.assertFalse(box.items[key]["later"])
        self.assertEqual(self.save.get("notes"), self.notes)
        self.assertEqual(box.wake(stamp("2026-01-14 11:00")), [key])
        self.assertEqual(box.items[key]["at"], stamp("2026-01-14 11:00"))

    def test_repeat_edit_stop_and_privacy(self):
        rule = dict(start="2026-01-01 11:00", step=1, days=[4])
        key = self.box.change_repeat("新增", self.now, text="测试事项", rule=rule)
        initial = self.box.items[key]
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("full")):
            with self.assertRaises(sqlite3.OperationalError):
                self.box.change_repeat("停止", self.now, key=key)
        self.assertEqual(self.box.items[key], initial)
        self.box.change_repeat("修改", self.now, key=key, text="测试修改", rule=dict(rule, step=2))
        self.box.change_repeat("停止", self.now, key=key)
        box = self.reload_box()
        self.assertNotIn(key, box.items)
        self.assertEqual(box.undo(), (1, 0))
        self.assertEqual(box.items[key]["text"], "测试修改")
        self.assertEqual(self.reload_box().undo(), (1, 0))
        box = self.reload_box()
        self.assertEqual(box.items[key], initial)
        self.assertEqual(box.undo(), (1, 0))
        self.assertNotIn(key, self.reload_box().items)
        box.clear_history(False)
        key = box.change_repeat("新增", self.now, text="只保留计划", rule=rule)
        self.assertFalse(self.reload_box().history)
        self.assertIn(key, self.reload_box().items)
        self.save.set(box.KEY, {key: dict(initial, rule={"step": -1})})
        self.assertNotIn(key, self.reload_box().items)

    def test_repeat_ui(self):
        d = self.dialog
        editor = RepeatDialog(d, lambda: self.now)
        self.addCleanup(editor.close)
        self.assertFalse(editor.submit.isEnabled())
        editor.text.setText("准备周报")
        editor.mode.setCurrentIndex(2)
        for b in editor.days:
            b.setChecked(False)
        self.assertFalse(editor.submit.isEnabled())
        editor.days[4].click()
        self.assertIn("2026年01月02日", editor.preview.text())
        self.assertTrue(editor.submit.isEnabled())

        def create():
            form = app.activeModalWidget()
            form.text.setText("准备周报")
            form.mode.setCurrentIndex(3)
            form.unit.setCurrentIndex(1)
            form.step.setValue(2)
            for i, b in enumerate(form.days):
                b.setChecked(i in (2, 4))
            form.submit.click()
        QTimer.singleShot(60, create)
        d.add_repeat.click()
        self.assertEqual(d.tabs.currentIndex(), 4)
        key = d.matches[0][0]
        original = self.box.items[key]
        self.assertEqual(original["rule"]["days"], [2, 4])
        self.assertEqual(original["rule"]["step"], 2)

        def click(label):
            card = d.checks[key].parentWidget()
            next(b for b in card.findChildren(QPushButton) if b.text() == label).click()
        click("跳过本次")
        self.assertGreater(self.box.items[key]["at"], original["at"])
        self.assertIn("撤销跳过", d.undo_button.text())
        d.undo_button.click()
        self.assertEqual(self.box.items[key], original)
        QTimer.singleShot(60, lambda: app.activeModalWidget().submit.click())
        click("本次改期")
        self.assertEqual(self.box.items[key], original)
        with patch.object(d, "confirm", return_value=False):
            click("停止")
        self.assertIn(key, self.box.items)
        with patch.object(d, "confirm", return_value=True):
            click("停止")
        self.assertFalse(d.matches)
        d.undo_button.click()
        self.assertEqual(d.matches[0][0], key)

    def test_mainland_offline_calendar(self):
        rule = dict(start="2026-01-01T09:00:00", step=1, days=list(range(5)), calendar="CN")
        holidays = ("0101-0103 0215-0223 0404-0406 0501-0505 0619-0621 0925-0927 1001-1007",
                    "0101-0103 0205-0213 0403-0405 0501-0505 0609-0609 0915-0915 1001-1007")
        work = ("0104 0214 0228 0509 0920 1010", "0131 0214 0508 0926 1009")
        expected = []
        for year, breaks, extra in zip((2026, 2027), holidays, work):
            for n in range(365):
                value = dt.datetime(year, 1, 1, 9) + dt.timedelta(days=n)
                code = value.strftime("%m%d")
                off = any(r[:4] <= code <= r[5:] for r in breaks.split())
                if code in extra.split() or (value.weekday() < 5 and not off):
                    expected.append(value.timestamp())
        tick = dt.datetime(2025, 12, 31, 9).timestamp()
        for stamp in expected:
            self.assertEqual(recurrence.occurrence(rule, tick), stamp)
            self.assertEqual(recurrence.occurrence(rule, stamp, previous=True), stamp)
            tick = stamp
        self.assertEqual(recurrence.occurrence(rule, tick), dt.datetime(2028, 1, 3, 9).timestamp())
        self.assertEqual(recurrence.date_label(rule, dt.date(2028, 1, 3)), "仅按星期")
        for bad in ({"2026-02-29": True}, {"2026-01-02": 1}, {"x": "no"}, [], None):
            self.assertFalse(recurrence.valid_rule(dict(rule, exceptions=bad)))
        self.assertFalse(recurrence.valid_rule(dict(rule, calendar="other")))

    def test_custom_dates_legacy_and_regular(self):
        rule = dict(start="2026-01-01T09:00:00", step=1, days=list(range(5)))
        self.assertEqual(recurrence.occurrence(rule, self.now), dt.datetime(2026, 1, 2, 9).timestamp())
        rule.update(calendar="CN", exceptions={"2026-01-03": True, "2026-01-04": False})
        extra = dt.datetime(2026, 1, 3, 9).timestamp()
        self.assertEqual(recurrence.occurrence(rule, self.now), extra)
        self.assertEqual(recurrence.occurrence(rule, extra), dt.datetime(2026, 1, 5, 9).timestamp())
        self.assertEqual(recurrence.occurrence(rule, extra + 86400, previous=True), extra)
        every = dict(start=rule["start"], step=3, days=[], exceptions=rule["exceptions"])
        self.assertEqual(recurrence.occurrence(every, self.now), extra)
        self.assertEqual(recurrence.occurrence(every, extra), dt.datetime(2026, 1, 7, 9).timestamp())
        self.assertEqual(recurrence.occurrence(every, extra + 86400, previous=True), extra)

    def test_calendar_edit_and_undo(self):
        rule = dict(start="2026-01-01T09:00:00", step=1, days=list(range(5)), calendar="CN")
        key = self.box.change_repeat("新增", self.now, rule=rule, text="测试")
        first = dt.datetime(2026, 1, 4, 9).timestamp()
        self.assertEqual(self.box.items[key]["slot"], first)
        self.box.apply_many([key], True, self.now, target=first + 1800)
        changed = dict(rule, exceptions={"2026-01-05": False})
        self.box.change_repeat("修改", self.now, key=key, rule=changed, text="测试")
        box = self.reload_box()
        self.assertEqual(box.items[key]["at"], first + 1800)
        box.change_repeat("跳过", self.now, key=key)
        self.assertEqual(box.items[key]["at"], dt.datetime(2026, 1, 6, 9).timestamp())
        self.assertEqual(self.reload_box().undo(), (1, 0))
        box = self.reload_box()
        self.assertEqual(box.undo(), (1, 0))
        self.assertEqual(box.items[key]["rule"], rule)
        self.assertEqual(box.items[key]["at"], first + 1800)
        self.assertEqual(box.undo(), (1, 0))
        self.assertEqual(box.items[key]["at"], first)

    def test_calendar_ui(self):
        d = self.dialog
        rule = dict(start="2026-01-01T09:00:00", step=1, days=list(range(5)))
        key = self.box.change_repeat("新增", self.now, rule=rule, text="旧计划")
        form = RepeatDialog(d, lambda: self.now, self.box.items[key])
        self.addCleanup(form.close)
        self.assertEqual(form.mode.currentIndex(), 4)
        self.assertNotIn("calendar", form.rule)
        form.mode.setCurrentIndex(1)
        self.assertIn("调休补班", form.preview.text())
        def choose():
            editor = app.activeModalWidget()
            editor.calendar.setSelectedDate(dt.date(2026, 1, 4))
            editor.actions[False].click()
            editor.calendar.setSelectedDate(dt.date(2026, 1, 2))
            editor.actions[True].click()
            editor.actions[None].click()
            editor.calendar.setSelectedDate(dt.date(2026, 1, 3))
            editor.actions[True].click()
            editor.accept()
        QTimer.singleShot(60, choose)
        form.edit_dates.click()
        self.assertEqual(form.rule["exceptions"], {"2026-01-04": False, "2026-01-03": True})
        self.assertIn("指定提醒", form.preview.text())
        self.assertNotIn("调休补班", form.preview.text())
        def cancel():
            editor = app.activeModalWidget()
            editor.actions[True].click()
            editor.reject()
        QTimer.singleShot(60, cancel)
        form.edit_dates.click()
        self.assertEqual(len(form.rule["exceptions"]), 2)
        form.reject()
        self.assertEqual(self.reload_box().items[key]["rule"], rule)

    def test_calendar_csv_validation_and_export(self):
        path = self.folder / "year.csv"
        header = "日期,类型\n"
        for data in (b"\xff\xfe", b"x" * 65537, b"", header.encode(), b"date,type\n",
                     *( (header + rows).encode() for rows in (
                        "2028-02-30,放假", "2028-2-01,放假", "2028-02-01,普通",
                        "2028-02-01,放假,备注", "2028-02-01,放假\n2028-02-01,补班",
                        "2028-02-01,放假\n2029-01-01,补班", '2028-02-01,"放假'))):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                china.read_year(path)
        path.write_bytes(china.year_csv({"2028-02-29": False, "2028-03-04": True}))
        self.assertEqual(china.read_year(path), ("2028", {"2028-02-29": False, "2028-03-04": True}))
        dialog = WorkCalendarDialog(self.dialog, self.box, lambda: self.now)
        self.addCleanup(dialog.close)
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            dialog.export()
        self.assertEqual(china.read_year(path), ("2026", china.annual(2026)))
        self.assertNotIn("Review", path.read_text())

    def test_work_precedence_and_undo(self):
        rule = dict(start="2028-01-03T09:00:00", step=1, days=list(range(5)), calendar="CN")
        fixed = {k: v for k, v in rule.items() if k != "calendar"}
        keys = [self.box.change_repeat("新增", self.now, text="事项", rule=r)
                for r in (rule, fixed, dict(rule, exceptions={"2028-01-03": True}),
                          dict(rule, exceptions={"2028-01-04": False}))]
        work = {"years": {"2028": {"2028-01-03": False, "2028-01-04": False}},
                "exceptions": {"2028-01-04": True}}
        def days(box):
            return [dt.datetime.fromtimestamp(box.items[k]["at"]).day for k in keys]
        self.assertEqual(self.box.update_work(work, self.now), 2)
        box = self.reload_box()
        self.assertEqual(days(box), [4, 3, 3, 5])
        self.assertEqual(box.work, work)
        self.assertEqual(box.update_work(work, self.now), 0)
        self.assertEqual(box.history[-1].action, "日历")
        self.assertEqual(box.undo(self.now), (1, 0))
        box = self.reload_box()
        self.assertEqual(days(box), [3] * 4)
        self.assertEqual(box.work["years"], {})
        self.assertEqual(box.history[-1].action, "新增")

    def test_calendar_preserve_snooze_pending_skip(self):
        rule = dict(start="2026-01-01T09:00:00", step=1, days=list(range(5)), calendar="CN")
        pending, later, skipped, normal = [self.box.change_repeat("新增", self.now, text="事项", rule=rule)
                                           for _ in range(4)]
        self.box.items[pending]["later"] = False
        self.box.apply_many([later], True, self.now, target=self.now + 600)
        self.box.change_repeat("跳过", self.now, key=skipped)
        original = self.box.items.copy()
        changed = {"years": {"2026": {"2026-01-04": True}}, "exceptions": {}}
        self.assertEqual(self.box.update_work(changed, self.now), 2)
        self.assertEqual(self.box.items[pending], original[pending])
        self.assertEqual(self.box.items[later], original[later])
        self.assertEqual(self.box.items[normal]["slot"], dt.datetime(2026, 1, 2, 9).timestamp())
        self.assertEqual(self.box.undo(self.now), (1, 0))
        self.assertEqual(self.box.items, original)
        self.box.update_work({"years": {}, "exceptions": {"2026-01-08": False}}, self.now)
        self.assertEqual(self.box.items, original)

    def test_calendar_undo_keeps_skipped_day(self):
        rule = dict(start="2026-01-01T09:00:00", step=1, days=list(range(5)), calendar="CN")
        key = self.box.change_repeat("新增", self.now, text="已跳过", rule=rule)
        self.box.change_repeat("跳过", self.now, key=key)
        original = self.box.items[key]
        self.assertEqual(dt.datetime.fromtimestamp(original["at"]).day, 5)
        self.box.update_work({"years": {}, "exceptions": {"2026-01-04": False}}, self.now)
        self.assertEqual(self.reload_box().undo(self.now), (1, 0))
        self.assertEqual(self.reload_box().items[key], original)

    def test_calendar_atomicity_and_private_mode(self):
        original = self.box.work
        work = {"years": {}, "exceptions": {"2026-01-04": False}}
        for bad in (None, {"years": {}}, dict(work, exceptions={"bad": True}),
                    dict(work, years={"2028": {"2026-01-01": True}})):
            with self.assertRaises(ValueError):
                self.box.update_work(bad, self.now)
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("full")):
            with self.assertRaises(sqlite3.OperationalError):
                self.box.update_work(work, self.now)
        self.assertEqual(self.box.work, original)
        self.assertFalse(self.box.history)
        self.box.update_work(work, self.now)
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("busy")):
            with self.assertRaises(sqlite3.OperationalError):
                self.box.undo(self.now)
        self.assertEqual(self.box.work, work)
        self.assertEqual(self.reload_box().history[-1].action, "日历")
        self.box.clear_history(False)
        self.box.update_work(original, self.now)
        self.assertTrue(self.box.history)
        self.assertEqual(self.reload_box().work, original)
        self.assertFalse(self.reload_box().history)

    def test_calendar_import_dialog_range(self):
        path = self.folder / "year.csv"
        path.write_bytes(china.year_csv({"2028-01-03": False}))
        d = WorkCalendarDialog(self.dialog, self.box, lambda: self.now)
        self.addCleanup(d.close)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            d.import_file()
            path.write_text("错误", encoding="utf-8")
            d.import_file()
        self.assertIn("首行", d.status.text())
        self.assertEqual(d.work["years"]["2028"], {"2028-01-03": False})
        def select_range():
            cal = app.activeModalWidget()
            cal.calendar.setSelectedDate(dt.date(2028, 1, 4))
            cal.end.setDate(dt.date(2028, 1, 6))
            cal.actions[False].click()
            cal.accept()
        QTimer.singleShot(60, select_range)
        d.edit_dates()
        self.assertEqual(len(d.work["exceptions"]), 3)
        self.assertFalse(self.box.work["exceptions"])
        d.remove_year()
        self.assertNotIn("2028", d.work["years"])
        d.reject()
        self.assertFalse(self.reload_box().work["exceptions"])

    def reload_box(self):
        db = Save(self.save.path)
        self.addCleanup(db.close)
        scheduler = ReminderScheduler(None, self.now)
        scheduler.restore(db.get("reminders"), self.now)
        return ReminderInbox(db, scheduler, self.watch)

    def test_restart_mixed_and_partial_restore(self):
        keys = {"note:2", "note:7", "water", "calendar:test", f"focus:{self.now}"}
        self.box.apply_many(keys, True, self.now)
        self.assertNotIn("项目 Review", str(self.save.get(self.box.JOURNAL)))
        box = self.reload_box()
        self.assertEqual(box.undo(), (5, 0))
        self.assertEqual(self.notes, self.save.get("notes"))
        box.apply_many(keys, False, self.now)
        box = self.reload_box()
        self.assertEqual(len(box.completed()), 5)
        selected = {r[0] for r in box.completed() if r[1] == "note"}
        self.assertEqual(box.reopen(selected), (2, 0))
        self.assertEqual(box.reopen(selected), (0, 0))
        self.assertEqual(self.reload_box().undo(), (3, 0))
        self.assertEqual(self.notes, self.save.get("notes"))
        self.assertFalse(self.reload_box().completed())

    def test_archive_purge_and_failure(self):
        d = self.dialog
        d.recent.append("项目 Review 74")
        d.select_all.click()
        d.delay.click()
        d.tabs.setCurrentIndex(1)
        d.select_all.click()
        d.done.click()
        d.tabs.setCurrentIndex(2)
        self.assertEqual(len(d.matches), 79)
        d.search.setText("Review 74 10:00")
        d.select_page.click()
        self.assertEqual(len(d.selected), 1)
        with patch.object(d, "confirm", return_value=False):
            d.delay.click()
        self.assertEqual(len(self.box.completed()), 79)
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("full")), \
                patch.object(d, "confirm", return_value=True):
            d.delay.click()
            d.done.click()
        self.assertTrue(d.selected)
        self.assertEqual(len(self.box.completed()), 79)
        self.assertTrue(d.recent)
        with patch.object(d, "confirm", return_value=True):
            d.delay.click()
        self.assertFalse(d.log.toPlainText())
        self.assertNotIn("note:74", str(self.save.get(self.box.JOURNAL)))
        box = self.reload_box()
        self.assertEqual(box.undo(), (78, 0))
        self.assertEqual(box.undo(), (77, 0))
        self.assertNotIn("项目 Review 74", str(self.save.get("notes")))

    def test_privacy_dialog(self):
        d = self.dialog
        d.checks["note:1"].click()
        d.done.click()
        for label, expected in (("返回", True), ("仅本次运行", False), ("开启本地保存", True)):
            def choose():
                box = app.activeModalWidget()
                if box and hasattr(box, "buttons"):
                    for button in box.buttons():
                        if button.text() == label:
                            button.click()
                            return
                    box.reject()

            QTimer.singleShot(80, choose)
            with patch.object(d, "confirm", return_value=True):
                d.manage()
            self.assertEqual(self.reload_box().keep_history, expected)
        self.assertFalse(self.box.history)

    def test_private_and_clear(self):
        self.box.apply_many({"note:0"}, False, self.now)
        self.box.apply_many({"note:1"}, True, self.now)
        rows = self.box.rows()
        with patch.object(self.save, "set_many", side_effect=sqlite3.OperationalError("busy")):
            with self.assertRaises(sqlite3.OperationalError):
                self.box.clear_history(False)
        self.assertTrue(self.box.keep_history)
        self.assertEqual(len(self.box.history), 2)
        self.box.clear_history(False)
        self.assertFalse(self.box.history)
        self.assertEqual(rows, self.reload_box().rows())
        box = self.reload_box()
        self.assertFalse(box.keep_history)
        box.apply_many({"note:2"}, False, self.now)
        self.assertTrue(box.completed())
        self.assertFalse(self.reload_box().records)
        box.enable_history()
        self.assertEqual(len(self.reload_box().completed()), 1)
        box.clear_history(True)
        self.assertFalse(self.reload_box().records)
        self.assertTrue(self.reload_box().keep_history)

    def test_habit_conflict_and_retention(self):
        self.box.apply_many({"water", "note:2"}, False, self.now)
        self.box.record(None, [("water", "")], [])
        self.box.persist()
        add_note(self.save, dict(id="2", text="新内容", due="2026-01-01 10:00", reminded=False))
        box = self.reload_box()
        self.assertEqual(box.undo(), (0, 2))
        self.assertEqual(box.reopen({r[0] for r in box.completed()}), (0, 2))
        self.assertEqual(len(box.completed()), 2)
        for i in range(3, 35):
            box.apply_many({f"note:{i}"}, False, self.now + i)
        box = self.reload_box()
        self.assertEqual(len(box.history), 10)
        self.assertEqual(len(box.completed()), 30)
        self.assertEqual(box.completed()[0][2], "项目 Review 34")
        self.assertEqual(box.reopen({box.completed()[-1][0]}), (1, 0))
        raw = self.save.get(box.JOURNAL)
        raw["records"] += [None, {}, dict(raw["records"][0], before=None)]
        self.save.set(box.JOURNAL, raw)
        self.assertEqual(len(self.reload_box().completed()), 29)


if __name__ == "__main__":
    unittest.main()
