"""计时与 ICS 边界回归，全程使用模拟时间和临时日历。"""

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from yuanyuan.sense.calendar import CalendarWatch, _expand_rrule
from yuanyuan.sense.focus import FocusTimer
from yuanyuan.sense.reminders import ReminderScheduler, in_dnd


class TimerChecks(unittest.TestCase):
    def test_focus(self):
        timer = FocusTimer(2)
        timer.start(100)
        self.assertEqual(timer.remaining_s(101.99), 1)
        self.assertEqual(timer.remaining_s(110), 0)
        self.assertTrue(timer.poll(110))
        self.assertFalse(timer.poll(111))
        self.assertEqual(FocusTimer("nan").duration, 1500)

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
