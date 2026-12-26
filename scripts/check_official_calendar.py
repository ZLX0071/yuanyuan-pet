"""官方日历离线回归。使用模拟目录、通知结构和临时 SQLite，不发网络请求。"""
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox
from yuanyuan.engine.reminder_dialog import ReminderDialog
from yuanyuan.engine.work_calendar_dialog import WorkCalendarDialog
from yuanyuan.life.save import Save
from yuanyuan.sense import china_calendar as china, official_calendar as official
from yuanyuan.sense.inbox import ReminderInbox
from yuanyuan.sense.reminders import ReminderScheduler

app = QApplication([])
URL = "https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm"
ISSUED = "2026-11-05"
TITLE = official.title(2027)
ROW = dict(TITLE=TITLE, URL=URL, DOCRELPUBTIME=ISSUED)
NUMBER = "国办发明电〔2026〕10号"
# 仅模拟通知的字段与日期语法。日期数值取自已有内置日历。
PAGE = f"""<title>{TITLE}</title>发文机关：国务院办公厅<p>{NUMBER}</p>
<div id="UCAP-CONTENT"><div><b>{TITLE}</b>{NUMBER}具体安排通知如下。
一、元旦：1月1日（周五）至3日（周日）放假，共3天。
二、春节：2月5日（周五）至13日（周六）放假调休，共9天。
1月31日（周日）、2月14日（周日）上班。
三、清明节：4月3日（周六）至5日（周一）放假，共3天。
四、劳动节：5月1日（周六）至5日（周三）放假调休，共5天。5月8日（周六）上班。
五、端午节：6月9日（周三）放假，共1天。
六、中秋节：9月15日（周三）放假，共1天。
七、国庆节：10月1日（周五）至7日（周四）放假调休，共7天。
9月26日（周日）、10月9日（周六）上班。
节假日期间，测试。国务院办公厅 2026年11月5日</div></div>"""


class SourceTests(unittest.TestCase):
    def test_valid_notice(self):
        with patch.object(official, "fetch", side_effect=[json.dumps([ROW]), PAGE]) as fetch:
            days, source = official.check("2027")
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [official.INDEX, URL])
        self.assertEqual(days, china.annual(2027))
        self.assertTrue(official.valid_source("2027", source))

    def test_bad_catalog(self):
        for url in (URL.replace("https:", "http:"), URL.replace("www.gov.cn", "example.org"),
                    URL + "?other", URL.replace("202611", "202511"), URL + "#part"):
            with patch.object(official, "fetch", return_value=json.dumps([dict(ROW, URL=url)])) as read:
                with self.assertRaises(official.InvalidNotice):
                    official.check(2027)
                self.assertEqual(read.call_count, 1)
        for rows in ([], [ROW, ROW], [dict(ROW, DOCRELPUBTIME="bad")], [None]):
            with self.assertRaises(official.InvalidNotice):
                official.lookup(json.dumps(rows), 2027)
        with self.assertRaises(official.NotPublished):
            official.lookup(json.dumps([ROW]), 2028)

    def test_bad_notice(self):
        for original, changed in ((NUMBER, "测试"), ("发文机关：国务院办公厅", "未知"),
                                  ("UCAP-CONTENT", "错误"), ("2027年", "2028年"),
                                  ("共9天", "共8天"), ("周六", "周一"),
                                  ("2月14日", "2月29日"), ("二、春节", "二、元旦"),
                                  ("2月14日", "1月31日"), ("9月15日", "9月16日"),
                                  ("2026年11月5日", "2026年11月1日")):
            with self.subTest(original=original), self.assertRaises(ValueError):
                official.parse_article(PAGE.replace(original, changed), 2027, URL, ISSUED)

    def test_transport(self):
        with self.assertRaises(official.InvalidNotice):
            official.NoRedirect().redirect_request(None)
        with patch.object(official.urllib.request, "build_opener") as opener:
            response = MagicMock(status=200)
            opener.return_value.open.return_value.__enter__.return_value = response
            response.geturl.return_value = URL
            for data in (b"", b"x" * 512001, b"\xff"):
                response.read.return_value = data
                with self.assertRaises(ValueError):
                    official.fetch(URL)
            response.geturl.return_value = "https://example.org"
            response.read.return_value = b"test"
            with self.assertRaises(ValueError):
                official.fetch(URL)


class CalendarUI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Save(Path(folder.name) / "test.db")
        self.addCleanup(self.db.close)
        self.now = dt.datetime(2026, 12, 1).timestamp()
        self.box = self.reload()
        self.before = {"years": {"2027": {"2027-01-01": False}}, "exceptions": {"2027-02-15": False}}
        self.box.update_work(self.before, self.now)
        rule = dict(start="2027-02-05T09:00:00", step=1, days=list(range(5)), calendar="CN")
        self.key = self.box.change_repeat("新增", self.now, text="私有内容", rule=rule)
        self.special = self.box.change_repeat("新增", self.now, text="单条", rule=dict(
            rule, exceptions={"2027-02-05": True}))
        self.parent = ReminderDialog(self.box, [], lambda: None, lambda: self.now)
        self.addCleanup(self.parent.close)
        self.w = WorkCalendarDialog(self.parent, self.box, lambda: self.now)
        self.addCleanup(self.w.close)
        self.w.select_year("2027")
        self.w.show()

    def reload(self):
        return ReminderInbox(self.db, ReminderScheduler(None, self.now), None)

    def run_check(self, effects):
        with patch.object(official, "fetch", side_effect=effects) as read:
            self.w.check.click()
            for _ in range(80):
                if not self.w.poll.isActive():
                    break
                QTest.qWait(25)
            self.assertFalse(self.w.poll.isActive())
            self.assertTrue(self.w.check.isEnabled())
            return read.call_count

    def test_preview_confirm_restart_undo(self):
        self.assertEqual(self.run_check([json.dumps([ROW]), PAGE]), 2)
        self.assertEqual(set(self.w.changes), {self.key})
        self.assertIn("02-14", self.w.preview.toPlainText())
        self.assertEqual(self.reload().work, self.before)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            self.w.submit.click()
        self.assertEqual(self.box.work, self.before)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            with patch.object(self.db, "set_many", side_effect=sqlite3.OperationalError("busy")):
                self.w.submit.click()
                self.assertEqual(self.box.work, self.before)
            self.w.submit.click()
        box = self.reload()
        self.assertEqual(box.work["exceptions"], self.before["exceptions"])
        self.assertEqual(box.work["sources"]["2027"]["url"], URL)
        self.assertEqual(dt.datetime.fromtimestamp(box.items[self.key]["at"]).day, 14)
        self.assertEqual(dt.datetime.fromtimestamp(box.items[self.special]["at"]).day, 5)
        self.assertEqual(box.undo(self.now), (1, 0))
        self.assertEqual(self.reload().work, self.before)

    def test_offline_invalid_and_no_update(self):
        for effects in ([OSError("offline")], ["not-json"], [json.dumps([ROW]), "bad"]):
            self.run_check(effects)
            self.assertEqual(self.w.work, self.before)
            self.assertFalse(self.w.submit.isEnabled())
        self.w.select_year("2028")
        self.run_check([json.dumps([ROW])])
        self.assertIn("暂未找到", self.w.status.text())
        self.w.select_year("2027")
        self.run_check([json.dumps([ROW]), PAGE])
        self.run_check([json.dumps([ROW]), PAGE])
        self.assertTrue(self.w.submit.isEnabled())
        self.assertEqual(self.reload().work, self.before)
        self.w.reject()
        self.assertEqual(self.box.work, self.before)

    def test_timeout_and_local_warning(self):
        with patch.object(official, "check_background", return_value=None):
            self.w.check.click()
            self.w.deadline = 0
            self.w.receive()
        self.assertIn("超时", self.w.status.text())
        self.assertEqual(self.w.work, self.before)
        self.now = dt.datetime(2027, 9, 30).timestamp()
        self.parent.refresh()
        self.assertTrue(self.parent.coverage.isHidden())
        self.now += 86400
        self.parent.refresh()
        self.assertFalse(self.parent.coverage.isHidden())
        self.assertIn("2028", self.parent.coverage.text())
        self.assertEqual(self.box.missing_work_year(dt.date(2028, 1, 1)), "2028")

    def auto_cycle(self, responses, quiet=False):
        u = self.box.updates
        with patch.object(official, "fetch", side_effect=responses) as read:
            self.assertEqual(u.tick(self.now, self.box.work, quiet), [])
            self.assertIsNotNone(u.results)
            for _ in range(100):
                QTest.qWait(10)
                years = u.tick(self.now, self.box.work, quiet)
                if u.results is None:
                    break
            self.assertIsNone(u.results)
            self.assertEqual(read.call_count, len(responses))
            return years

    def test_auto_disabled_cancel_inflight_and_failed_toggle(self):
        u = self.box.updates
        with patch("threading.Thread.start") as start:
            self.assertFalse(u.enabled)
            u.tick(self.now, self.before)
            start.assert_not_called()
            with patch.object(self.db, "set", side_effect=sqlite3.OperationalError()):
                self.w.auto.click()
            self.assertFalse(self.w.auto.isChecked())
            self.w.auto.click()
            self.assertTrue(self.reload().updates.enabled)
            u.tick(self.now, self.before)
            u.tick(self.now + 1, self.before)
            start.assert_called_once()
            old = u.results
            self.w.auto.click()
            self.assertTrue(u.stop.is_set())
            old.put(({}, False))
            u.tick(self.now + 2, self.before)
            self.assertFalse(self.reload().updates.enabled)
            self.assertFalse(u.state)

    def test_auto_cached_preview_and_undo(self):
        self.w.auto.click()
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), ["2027"])
        self.parent.refresh()
        self.assertIn("变更预览", self.parent.coverage.text())
        box = self.reload()
        self.assertEqual(box.work, self.before)
        dialog = WorkCalendarDialog(self.parent, box, lambda: self.now)
        self.addCleanup(dialog.close)
        with patch.object(official, "fetch", side_effect=AssertionError):
            dialog.cached.click()
            self.assertEqual(set(dialog.changes), {self.key})
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
                dialog.submit.click()
            self.assertEqual(self.reload().work, self.before)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                dialog.submit.click()
        box = self.reload()
        self.assertEqual(box.work["exceptions"], self.before["exceptions"])
        self.assertEqual(box.work["years"]["2027"], china.annual(2027))
        self.assertFalse(box.updates.pending(box.work, dt.date.fromtimestamp(self.now)))
        self.assertEqual(box.undo(self.now), (1, 0))
        self.assertEqual(self.reload().work, self.before)
        self.assertEqual(self.reload().updates.tick(self.now + 20, self.before), [])

    def test_auto_quiet_duplicate_and_changed_dates(self):
        responses = [json.dumps([ROW]), PAGE]
        self.w.auto.click()
        self.assertEqual(self.auto_cycle(responses, quiet=True), [])
        self.box = self.reload()
        self.assertEqual(self.box.updates.tick(self.now + 10, self.before), ["2027"])
        self.assertEqual(self.reload().updates.tick(self.now + 20, self.before), [])
        self.now += 86400
        self.assertEqual(self.auto_cycle(responses), [])
        self.now += 86400
        self.assertEqual(self.auto_cycle([responses[0], PAGE.replace("1月31日（周日）", "1月30日（周六）")]), ["2027"])

    def test_auto_backoff_resume_and_no_notice(self):
        self.w.auto.click()
        for delay in (3600, 21600, 86400, 86400):
            self.assertEqual(self.auto_cycle([OSError("offline")]), [])
            self.box = self.reload()
            u = self.box.updates
            self.assertIn("重试", u.status())
            self.now += delay
            self.assertEqual(u.state["next"], self.now)
            with patch("threading.Thread.start") as start:
                u.tick(self.now - 1, self.before)
                start.assert_not_called()
        self.now += 9 * 86400
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), ["2027"])
        self.assertEqual(u.state["failures"], 0)
        self.assertEqual(u.state["next"], self.now + 86400)
        self.now = dt.datetime(2027, 2, 1).timestamp()
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), [])
        self.assertEqual(u.state["next"], self.now + 7 * 86400)
        self.assertNotIn("2028", u.state["cache"])

    def test_auto_invalid_response_or_corrupt_cache(self):
        self.w.auto.click()
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), "bad"]), [])
        self.assertEqual(self.box.updates.state["failures"], 1)
        self.now += 3600
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), ["2027"])
        self.now += 86400
        self.assertEqual(self.auto_cycle([OSError()]), [])
        self.assertTrue(self.reload().updates.pending(self.before, dt.date.fromtimestamp(self.now)))
        from yuanyuan.sense.calendar_updates import KEY
        raw = self.db.get(KEY)
        raw["cache"]["2027"]["source"]["url"] = "https://example.org"
        self.db.set(KEY, raw)
        self.assertFalse(self.reload().updates.enabled)
        self.assertEqual(self.reload().work, self.before)

    def test_auto_timeout_and_stale_preview(self):
        self.w.auto.click()
        u = self.box.updates
        with patch("threading.Thread.start"):
            u.tick(self.now, self.before)
            u.deadline = 0
            u.tick(self.now, self.before)
            self.assertTrue(u.stop.is_set())
            self.assertEqual(u.state["next"], self.now + 3600)
        self.now += 3600
        self.auto_cycle([json.dumps([ROW]), PAGE])
        self.w.preview_updates()
        self.now += 86400
        changed = PAGE.replace("1月31日（周日）", "1月30日（周六）")
        self.auto_cycle([json.dumps([ROW]), changed])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.w.submit.click()
        self.assertIn("新版", self.w.status.text())
        self.assertEqual(self.box.work, self.before)
        self.run_check([json.dumps([ROW]), PAGE])
        self.assertEqual(u.state["cache"]["2027"]["dates"], china.annual(2027))

    def test_auto_same_as_local_and_write_failure(self):
        self.w.auto.click()
        self.box.update_work({"years": {}, "exceptions": {}}, self.now)
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), [])
        self.assertFalse(self.reload().updates.pending(self.box.work, dt.date.fromtimestamp(self.now)))
        self.now += 86400
        u = self.box.updates
        with patch.object(self.db, "set_many", side_effect=sqlite3.OperationalError()):
            self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), [])
        self.assertIn("未保存", u.status())
        self.assertEqual(u.retry_after, self.now + 3600)

    def test_manual_snooze_persists_offline_and_notifies_once(self):
        self.run_check([json.dumps([ROW]), PAGE])
        self.w.later.menu().actions()[0].trigger()
        self.assertEqual(self.w.work, self.before)
        self.assertFalse(self.w.submit.isEnabled())
        self.assertFalse(self.w.restore.isHidden())
        self.assertFalse(self.reload().updates.enabled)
        self.parent.refresh()
        self.assertTrue(self.parent.coverage.isHidden())
        with patch("threading.Thread.start") as network:
            box = self.reload()
            self.assertFalse(box.updates.tick(self.now + 3599, self.before))
            self.assertFalse(box.updates.tick(self.now + 3600, self.before, quiet=True))
            self.assertEqual(self.reload().updates.tick(self.now + 3700, self.before), ["2027"])
            self.assertFalse(self.reload().updates.tick(self.now + 3800, self.before))
            network.assert_not_called()

    def test_snooze_manual_recheck_and_toggle(self):
        self.run_check([json.dumps([ROW]), PAGE])
        self.w.later.menu().actions()[1].trigger()
        due = dt.datetime(2026, 12, 2, 9).timestamp()
        self.assertEqual(self.reload().updates.state["cache"]["2027"]["until"], due)
        self.run_check([json.dumps([ROW]), PAGE])
        self.w.auto.click()
        self.w.auto.click()
        u = self.reload().updates
        self.assertFalse(u.enabled)
        self.assertFalse(u.visible(self.before, due - 1))
        self.assertEqual(u.tick(due, self.before), ["2027"])

    def test_ignore_same_then_changed_dates(self):
        self.w.auto.click()
        self.auto_cycle([json.dumps([ROW]), PAGE])
        self.w.preview_updates()
        self.w.ignore.click()
        self.assertEqual(self.w.work, self.before)
        self.now += 86400
        self.box = self.reload()
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), PAGE]), [])
        self.assertFalse(self.box.updates.visible(self.before, self.now))
        self.now += 86400
        changed = PAGE.replace("1月31日（周日）", "1月30日（周六）")
        self.assertEqual(self.auto_cycle([json.dumps([ROW]), changed]), ["2027"])
        self.assertIn("2027", self.box.updates.visible(self.before, self.now))
        self.assertEqual(self.reload().work, self.before)

    def test_restore_and_history_privacy(self):
        from yuanyuan.engine.calendar_history_dialog import CalendarHistoryDialog
        self.run_check([OSError("offline")])
        self.run_check([json.dumps([ROW]), PAGE])
        self.w.ignore.click()
        u = self.reload().updates
        self.assertFalse(u.visible(self.before, self.now))
        self.assertNotIn("私有内容", str(u.events))
        dialog = CalendarHistoryDialog(self.w, self.box, self.now)
        self.addCleanup(dialog.close)
        dialog.filter.setCurrentIndex(1)
        self.assertIn("连接中国政府网失败", dialog.listing.toPlainText())
        self.assertNotIn("已忽略", dialog.listing.toPlainText())
        dialog.filter.setCurrentIndex(3)
        self.assertIn("已忽略", dialog.listing.toPlainText())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog.clear.click()
        self.assertFalse(self.reload().updates.events)
        self.assertFalse(self.reload().updates.visible(self.before, self.now))
        self.w.restore.click()
        self.assertIn("2027", self.reload().updates.visible(self.before, self.now))
        self.assertEqual(self.reload().updates.tick(self.now, self.before), [])
        self.box.clear_history(False)
        self.w.preview_updates()
        self.w.ignore.click()
        self.assertTrue(self.box.updates.events)
        self.assertFalse(self.reload().updates.events)
        self.assertFalse(self.reload().updates.visible(self.before, self.now))

    def test_decision_and_application_failure_atomic(self):
        self.run_check([json.dumps([ROW]), PAGE])
        events = self.box.updates.events
        with patch.object(self.db, "set_many", side_effect=sqlite3.OperationalError()):
            self.w.ignore.click()
            self.assertIn("未能保存", self.w.status.text())
            self.assertTrue(self.w.submit.isEnabled())
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                self.w.submit.click()
        self.assertEqual(self.box.updates.events, events)
        self.assertEqual(self.reload().updates.events, events)
        self.assertEqual(self.reload().work, self.before)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.w.submit.click()
        box = self.reload()
        self.assertEqual(box.updates.events[-1][1], "应用更新")
        box.undo(self.now)
        self.assertEqual(self.reload().updates.events[-1][1], "撤销更新")
        self.assertEqual(self.reload().work, self.before)

    def test_calendar_log_limit_and_corrupt_entry(self):
        from yuanyuan.sense.calendar_updates import LIMIT, LOG
        for i in range(LIMIT + 2):
            self.box.updates.record(self.now + i, "手动检查", str(i))
        self.assertEqual(len(self.reload().updates.events), LIMIT)
        self.assertEqual(self.reload().updates.events[0][-1], "2")
        self.db.set(LOG, [[None, None, None], {}, [-1, "手动检查", "异常"]])
        self.assertEqual(self.reload().updates.events, [])

    def test_two_years_defer_one_and_apply_other(self):
        u = self.box.updates
        dates = china.annual(2026)
        dates.pop("2026-01-04")
        source = {"url": "https://www.gov.cn/zhengce/zhengceku/202511/content_7047091.htm",
                  "issued": "2025-11-04", "number": "国办发明电〔2025〕7号"}
        u.reviewed("2026", dates, source, self.now, self.before)
        self.run_check([json.dumps([ROW]), PAGE])
        self.w.preview_updates()
        self.assertEqual(set(self.w.pending_official()), {"2026", "2027"})
        self.w.select_year("2026")
        self.w.later.menu().actions()[2].trigger()
        self.assertEqual(self.w.pending_official(), ["2027"])
        self.assertNotIn("2026", self.w.work["years"])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.w.submit.click()
        box = self.reload()
        self.assertEqual(box.work["years"], {"2027": china.annual(2027)})
        self.assertFalse(box.updates.visible(box.work, self.now))
        self.assertEqual(box.updates.tick(self.now + 3 * 86400, box.work), ["2026"])
        self.assertEqual(box.undo(self.now), (1, 0))
        self.assertEqual(self.reload().work, self.before)

    def test_legacy_cache_without_decision_and_history(self):
        from yuanyuan.sense.calendar_updates import KEY, LOG
        self.w.auto.click()
        self.auto_cycle([json.dumps([ROW]), PAGE])
        raw = self.db.get(KEY)
        raw["cache"]["2027"].pop("until", None)
        self.db.set_many({KEY: raw, LOG: None})
        box = self.reload()
        self.assertTrue(box.updates.enabled)
        self.assertFalse(box.updates.events)
        self.assertIn("2027", box.updates.visible(box.work, self.now))
        self.assertFalse(box.updates.tick(self.now, box.work))
        raw["cache"]["2027"]["until"] = "corrupt"
        self.db.set(KEY, raw)
        self.assertFalse(self.reload().updates.enabled)
        self.assertEqual(self.reload().work, self.before)


if __name__ == "__main__":
    unittest.main()
