"""计时与 ICS 边界回归，全程使用模拟时间和临时日历。"""

from contextlib import closing
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from yuanyuan.life.save import Save
from yuanyuan.sense.calendar import CalendarWatch, _expand_rrule
from yuanyuan.sense.focus import FocusTimer
from yuanyuan.sense.inbox import ReminderInbox
from yuanyuan.sense.reminders import ReminderScheduler, in_dnd


class TimerChecks(unittest.TestCase):
    def test_quiet_calendar_window(self):
        with tempfile.TemporaryDirectory() as tmp, closing(Save(Path(tmp) / "test.db")) as db:
            folder = Path(tmp)
            start = datetime(2026, 3, 1, 9)
            (folder / "quiet.ics").write_text("".join(
                f"BEGIN:VEVENT\nUID:{i}\nSUMMARY:私密{i}\nDTSTART:{stamp}\nEND:VEVENT\n"
                for i, stamp in enumerate(("20260227T100000", "20260301T091000",
                                            "20260301T094000", "20260301T100000"))), encoding="utf-8")
            watch = CalendarWatch(folder, save=db)
            self.assertEqual(len(watch.scan(start)), 1)
            watch.delivered()
            watch.defer(start.timestamp())
            watch.defer((start + timedelta(hours=1)).timestamp())
            watch = CalendarWatch(folder, save=db)
            end = start + timedelta(hours=3)
            watch.refresh(end.timestamp())
            self.assertEqual([t for t, _ in watch.scan(end)], ["私密2", "私密3"])
            watch.delivered()
            self.assertNotIn("私密", str(db.get("calendar_seen")))
            self.assertFalse(db.get("calendar_quiet_since"))
            self.assertFalse(CalendarWatch(folder, save=db).scan(end))
            db.set("calendar_quiet_since", "invalid")
            self.assertFalse(CalendarWatch(folder, save=db).scan(end))

    def test_quiet_cutoff_and_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 7, 20, 12)
            calendar = Path(tmp) / "sample.ics"

            def write(cancel):
                calendar.write_text("".join(
                    f"BEGIN:VEVENT\nUID:{i}\nSUMMARY:case{i}\n"
                    f"DTSTART:{now - timedelta(seconds=delta):%Y%m%dT%H%M%S}\n"
                    f"STATUS:{'CANCELLED' if cancel and i == 2 else 'CONFIRMED'}\nEND:VEVENT\n"
                    for i, delta in enumerate((86401, 86400, 1200, 3600, -900, -901))
                ), encoding="utf-8")

            write(False)
            watch = CalendarWatch(Path(tmp))
            watch.defer(now.timestamp() - 172800)
            watch.refresh(now.timestamp() - 15)
            write(True)
            self.assertEqual([t for t, _ in watch.scan(now)], ["case1", "case3", "case4"])

    def test_batch_write_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            db = Save(folder / "test.db")
            try:
                end = datetime(2026, 3, 4, 12)
                wall = end.timestamp()
                (folder / "test.ics").write_text(
                    "BEGIN:VEVENT\nUID:x\nSUMMARY:私密日历\nDTSTART:20260304T100000\nEND:VEVENT",
                    encoding="utf-8")
                notes = [dict(id="a", text="测试", due="2026-03-04 10:00", reminded=False)]
                notice = {"deadline": wall - 60, "count": 1}
                db.set_many({"notes": notes, "focus_notice": notice})
                watch = CalendarWatch(folder, save=db)
                watch.defer(wall - 26 * 3600)
                timers = ReminderScheduler(None, wall - 3000)
                box = ReminderInbox(db, timers, watch)
                self.assertTrue(watch.scan(end))
                with patch.object(db, "set_many", side_effect=OSError("磁盘满")), self.assertRaises(OSError):
                    box.collect_due(wall, notice, timers.due(wall), notes)
                self.assertEqual(box.rows(), [])
                self.assertEqual(db.get("notes"), notes)
                self.assertEqual(db.get("focus_notice"), notice)
                self.assertTrue(watch.scan(end))
                self.assertTrue(timers.due(wall))
                box.collect_due(wall, notice, timers.due(wall), notes)
                self.assertEqual(len(box.rows()), 4)
                self.assertFalse(db.get("focus_notice"))
                self.assertFalse(watch.scan(end))
                self.assertFalse(timers.due(wall))
                self.assertFalse(CalendarWatch(folder, save=db).scan(end))
            finally:
                db.close()

    def test_focus(self):
        timer = FocusTimer(2)
        timer.start(100)
        self.assertEqual(timer.remaining_s(101.99), 1)
        self.assertEqual(timer.remaining_s(110), 0)
        self.assertTrue(timer.poll(110))
        self.assertFalse(timer.poll(111))
        self.assertEqual(FocusTimer("nan").duration, 1500)

    def test_inbox_persistence(self):
        now = datetime(2026, 1, 1, 12).timestamp()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            save = Save(folder / "pet.db")
            try:
                reminders = ReminderScheduler(None, now)
                watch = CalendarWatch(folder)
                save.set("reminder_inbox", {"rest": {"at": -30}, "water": {"at": "bad"}})
                box = ReminderInbox(save, reminders, watch)
                self.assertEqual(box.rows(), [])
                box.record({"deadline": now, "count": 1}, [("water", "喝水")], [])
                box.respond("water", True, now)
                box.respond("water", True, now + 5)
                self.assertEqual(reminders.items["water"]["next"], now + 1200)
                key = f"focus:{now}"
                box.respond(key, True, now)
                box = ReminderInbox(save, reminders, watch)
                self.assertEqual(len(box.rows()), 2)
                self.assertFalse(box.wake(now + 599))
                self.assertEqual(box.wake(now + 600), [key])
                self.assertFalse(box.wake(now + 610))
                box.respond(key, False, now + 620)
                reminders.set_enabled("water", False)
                box.persist()
                self.assertFalse(ReminderInbox(save, reminders, watch).rows())
            finally:
                save.close()

    def test_private_calendar_inbox(self):
        start = datetime(2026, 1, 1, 12)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "meet.ics"
            path.write_text("BEGIN:VEVENT\nSUMMARY:私人日程\nDTSTART:20260101T120000\nEND:VEVENT", encoding="utf8")
            save = Save(folder / "pet.db")
            try:
                watch = CalendarWatch(folder)
                watch.scan(start)
                box = ReminderInbox(save, ReminderScheduler(None), watch)
                box.record(None, [], watch.batch)
                box.persist()
                self.assertEqual(box.rows()[0][2], "私人日程")
                self.assertNotIn("私人日程", str(save.get(box.KEY)))
                path.unlink()
                watch.refresh(start.timestamp() + 360)
                self.assertEqual(box.rows()[0][2], "日历事项")
            finally:
                save.close()

    def test_recovery_boundaries(self):
        now = datetime(2026, 1, 1, 12).timestamp()
        timer = FocusTimer()
        for broken in (None, [], {"remaining": "0"}, {"deadline": True},
                       {"deadline": float("nan")}, {"deadline": now + 1e10}):
            timer.restore(broken, now)
            self.assertFalse(timer.on)
        reminders = ReminderScheduler(None, now)
        reminders.restore({"water": {"next_at": float("inf")}, "rest": []}, now)
        self.assertEqual(reminders.items["water"]["next"], now + 2700)
        reminders.set_enabled("water", False)
        reminders.restore({"water": {"next_at": now - 8}}, now)
        self.assertIsNone(reminders.snapshot()["water"]["next_at"])

    def test_durable_completion(self):
        from unittest.mock import patch
        import sqlite3
        now = datetime(2026, 1, 1, 12).timestamp()
        with tempfile.TemporaryDirectory() as tmp:
            save = Save(Path(tmp) / "pet.db")
            try:
                timer = FocusTimer(30)
                timer.start(now)
                save.set("focus_session", timer.snapshot())
                with patch.object(save, "set_many", side_effect=sqlite3.OperationalError), \
                        self.assertRaises(sqlite3.OperationalError):
                    timer.finish_due(save, now + 31)
                self.assertTrue(timer.running)
                self.assertEqual(save.get("focus_session"), timer.snapshot())
                timer.finish_due(save, now + 32)
                self.assertIsNone(timer.finish_due(save, now + 33))
                timer.start(now + 34)
                timer.finish_due(save, now + 64)
                self.assertEqual(save.get("pomodoro_20260101"), 2)
                self.assertEqual(save.get("focus_notice")["count"], 2)
                self.assertFalse(save.get("focus_session"))
            finally:
                save.close()

    def test_missed_calendar_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test.ics").write_text(
                "BEGIN:VEVENT\nSUMMARY:会议\nDTSTART:20261001T090000\nEND:VEVENT",
                encoding="utf-8")
            start = datetime(2026, 10, 1, 9)
            self.assertEqual(CalendarWatch(folder).scan(start + timedelta(minutes=30)), [("会议", start)])
            self.assertEqual(CalendarWatch(folder).scan(start + timedelta(minutes=30, seconds=1)), [])

    def test_pause_resume(self):
        timer = FocusTimer(60)
        self.assertFalse(timer.pause(0))
        timer.start(10)
        self.assertTrue(timer.pause(12.75))
        self.assertFalse(timer.pause(13))
        self.assertTrue(timer.on and timer.paused and not timer.running)
        timer.duration = 300
        self.assertEqual(timer.clock(500), "00:58")
        self.assertFalse(timer.poll(500))
        self.assertTrue(timer.resume(500))
        self.assertFalse(timer.resume(501))
        self.assertFalse(timer.poll(557.24))
        self.assertFalse(timer.pause(557.25))
        self.assertTrue(timer.poll(557.25))
        self.assertFalse(timer.poll(558))
        timer.start(600)
        self.assertEqual(timer.clock(600), "05:00")
        timer.pause(630)
        timer.cancel()
        self.assertFalse(timer.resume(700))
        self.assertFalse(timer.on)

    def test_habit_response(self):
        r = ReminderScheduler(None)
        self.assertFalse(r.respond("missing", 0, snooze=True))
        self.assertTrue(r.respond("water", 60, snooze=True))
        self.assertFalse(r.due(659))
        self.assertEqual(r.due(660)[0][0], "water")
        self.assertTrue(r.respond("water", 662, snooze=False))
        self.assertEqual(r.items["water"]["next"], 662 + 45 * 60)
        self.assertEqual(r.items["rest"]["next"], 3600)
        r.set_enabled("rest", False)
        self.assertFalse(r.respond("rest", 700, snooze=True))

    def test_reminders(self):
        reminders = ReminderScheduler({"reminders": {"water": {"every_min": 1}}})
        self.assertEqual(reminders.due(59), [])
        self.assertEqual(len(reminders.due(60)), 1)
        self.assertEqual(len(reminders.due(61)), 1)
        reminders.set_enabled("water", False)
        self.assertEqual(reminders.due(62), [])
        reminders.set_enabled("water", True, now=63)
        self.assertEqual(reminders.due(122), [])
        self.assertEqual(len(reminders.due(123)), 1)

    def test_bad_config(self):
        for value in (0, -1, 1e30, None, "nan", "inf", "abc"):
            r = ReminderScheduler({"reminders": {"water": {"every_min": value, "message": []}}})
            self.assertEqual(r.due(0), [])
            self.assertEqual(r.due(2700), ReminderScheduler(None).due(2700))
        self.assertFalse(in_dnd({"enabled": True, "start": "08:00+08:00"}, datetime.now()))

    def test_calendar(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            for uid, extra in enumerate(("RRULE:FREQ=DAILY;INTERVAL=x", "STATUS:CANCELLED",
                                         "RRULE:FREQ=DAILY;COUNT=1")):
                events.append(f"BEGIN:VEVENT\nUID:{uid}\nSUMMARY:会议 {uid}\n"
                              f"DTSTART:20260107T090000\n{extra}\nEND:VEVENT")
            (Path(tmp) / "test.ics").write_text("\n".join(events), encoding="utf-8")
            watch = CalendarWatch(Path(tmp))
            now = datetime(2026, 1, 7, 8, 45)
            self.assertEqual(watch.scan(now), [("会议 2", now.replace(hour=9, minute=0))])
            self.assertEqual(watch.scan(now), [])
            self.assertEqual(watch.scan(now + timedelta(days=1)), [])

    def test_recurrence(self):
        start = datetime(2026, 1, 7, 9)  # 周三
        weekly = "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=3"
        self.assertEqual(_expand_rrule(weekly, start, start + timedelta(days=1), 40),
                         [start + timedelta(days=d) for d in (12, 14)])
        daily = "FREQ=DAILY;INTERVAL=2;UNTIL=20260109T090000"
        self.assertEqual(_expand_rrule(daily, start, start), [start, start + timedelta(days=2)])
        self.assertEqual(_expand_rrule("FREQ=DAILY;COUNT=2", datetime(1900, 1, 1), start), [])


if __name__ == "__main__":
    unittest.main()
