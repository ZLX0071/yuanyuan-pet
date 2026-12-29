"""多个独立 Qt 进程复用临时存档。模拟跨夜休眠、全屏和系统通知。"""
import datetime as dt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
BASE = dt.datetime(2026, 1, 1, 23, 20).timestamp()
STEPS = {"start": 0, "pause": 5, "wake": 10, "deliver": 46, "repeat": 47, "expired": 80, "final": 81, "history": 82, "reopened": 83,
         "reschedule": 84, "before_due": 85, "due": 87, "after_due": 88,
         "series": 89, "series_due": 90, "series_undo": 91}
STEPS.update(quiet_start=640, quiet_release=820, quiet_again=821)
for phase, day in (("cn_setup", "2025-12-31 08:59"), ("cn_holiday", "2026-01-01 10:00"),
                   ("cn_makeup", "2026-01-04 09:00"), ("cn_undo", "2026-01-04 09:01"),
                   ("cn_import", "2026-01-04 09:02"), ("cn_update", "2026-01-04 09:03"),
                   ("cn_global", "2026-01-04 09:04"), ("cn_restore", "2026-01-04 09:05")):
    STEPS[phase] = (dt.datetime.fromisoformat(day).timestamp() - BASE) / 60


def child(step):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QDialog, QSystemTrayIcon, QTextEdit, QPushButton, QLabel
    from yuanyuan import app as yy

    original = QApplication.exec
    now = BASE + STEPS[step] * 60
    errors = []
    complete = []

    def exercise():
        nonlocal now
        try:
            panel = next(w for w in QApplication.topLevelWidgets() if isinstance(w, yy.CompanionPanel))
            save = panel.life.save
            focus = panel.focus
            actions = panel.window.actions
            def click_item(dialog, title, caption):
                scroll = dialog.lists[dialog.tabs.currentIndex()]
                label = next(w for w in scroll.widget().findChildren(QLabel) if w.text() == title)
                button = next(b for b in label.parentWidget().findChildren(QPushButton) if b.text() == caption)
                button.click()

            if step == "quiet_start":
                actions["toggle_silent"]()
                actions["reminder"]("water", False)
                actions["reminder"]("rest", False)
                (yy.PROJ_ROOT / "data" / "quiet.ics").write_text(
                    "BEGIN:VEVENT\nUID:quiet\nSUMMARY:内部会议\nDTSTART:20260102T103000\nEND:VEVENT", encoding="utf-8")
                for i in range(12):
                    yy.add_note(save, dict(id=f"q{i}", text=f"敏感事项{i}",
                                          due="2026-01-02 10:25", reminded=False))
                QTest.qWait(450)
                assert save.get("calendar_quiet_since") == now
                now += 7200
                QTest.qWait(400)
                assert not any(n.get("reminded") for n in save.get("notes"))
            elif step in ("quiet_release", "quiet_again"):
                assert panel.window.badge.text() == "13", panel.window.badge.text()
                assert not save.get("calendar_quiet_since")
                assert "内部会议" not in str(save.get("reminder_inbox"))
                if step == "quiet_release":
                    assert notify.call_count == 1 and "恢复提醒" in notify.call_args.args[1]
                    def retry(dialog):
                        assert "未能发出" in dialog.hint.text()
                        dialog.show()
                        QTest.qWait(40)
                        assert dialog.resend.isVisible() and dialog.resend.isEnabled()
                        notify.side_effect = None
                        actions["toggle_silent"]()
                        dialog.resend.click()
                        assert "解除后" in dialog.hint.text() and notify.call_count == 1
                        actions["toggle_silent"]()
                        dialog.resend.click()
                        assert "已请求" in dialog.hint.text() and notify.call_count == 2
                        assert len(dialog.previous) == 13
                        dialog.select_page.click()
                        dialog.done.click()
                        assert not dialog.resend.isEnabled()
                        dialog.undo_button.click()
                        assert dialog.resend.isEnabled()
                        return 0
                    with patch.object(QDialog, "exec", retry):
                        actions["recent"]()
                    QTest.qWait(600)
                    assert all("13 条" in c.args[1] for c in notify.call_args_list)
                    assert all(text not in str(notify.call_args_list) for text in ("内部会议", "敏感事项"))
            elif step.startswith("cn_"):
                def inspect_cn(dialog):
                    box = dialog.inbox
                    if step == "cn_setup":
                        actions["reminder"]("water", False)
                        actions["reminder"]("rest", False)
                        box.change_repeat("新增", now, text="离线工作日",
                                          rule=dict(start="2025-12-31T09:00:00", step=1,
                                                    days=list(range(5)), calendar="CN"))
                        return 0
                    if step in ("cn_import", "cn_update", "cn_global", "cn_restore"):
                        from PyQt6.QtWidgets import QFileDialog
                        from yuanyuan.engine.work_calendar_dialog import WorkCalendarDialog
                        def current_day():
                            return dt.datetime.fromtimestamp(box.rows()[0][3]).day
                        if step == "cn_import":
                            path = yy.PROJ_ROOT / "年度测试.csv"
                            path.write_text("日期,类型\n2026-01-05,放假\n2026-01-10,补班\n", encoding="utf-8")
                            editor = WorkCalendarDialog(dialog, box, lambda: now)
                            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
                                editor.import_file()
                            assert current_day() == 5
                            editor.submit.click()
                            assert current_day() == 6
                        elif step == "cn_update":
                            assert current_day() == 6
                            box.update_work(dict(box.work, exceptions={"2026-01-06": False}), now)
                            assert current_day() == 7
                        elif step == "cn_global":
                            assert current_day() == 7
                            dialog.undo_button.click()
                            assert current_day() == 6
                        else:
                            assert current_day() == 6
                            dialog.undo_button.click()
                            assert current_day() == 5 and not box.work["years"]
                        return 0
                    assert panel.window.badge.text() == "1" or step == "cn_undo"
                    [row] = box.rows()
                    if step == "cn_holiday":
                        assert not row[4] and dt.datetime.fromtimestamp(row[3]).day == 31
                    elif step == "cn_makeup":
                        assert not row[4] and row[3] == now
                        click_item(dialog, "离线工作日", "完成")
                        old = box.items[row[0]]
                        rule = dict(old["rule"], exceptions={"2026-01-05": False})
                        box.change_repeat("修改", now, key=row[0], rule=rule, text=old["text"])
                        assert dt.datetime.fromtimestamp(box.rows()[0][3]).day == 6
                    else:
                        assert dt.datetime.fromtimestamp(row[3]).day == 6
                        dialog.undo_button.click()
                        assert dt.datetime.fromtimestamp(box.rows()[0][3]).day == 5
                    return 0

                with patch.object(QDialog, "exec", inspect_cn):
                    actions["recent"]()
            elif step == "start":
                actions["respond"]("water", True)
                actions["toggle_focus"]()
                assert save.get("focus_session")["deadline"] == BASE + 1500
                yy.add_note(save, dict(id="test", text="离线记事", due="2026-01-01 23:55", reminded=False))
                (yy.PROJ_ROOT / "data" / "sample.ics").write_text(
                    "BEGIN:VEVENT\nUID:test\nSUMMARY:复盘\nDTSTART:20260101T235000\n"
                    "RRULE:FREQ=DAILY\nEND:VEVENT", encoding="utf-8")
            elif step == "pause":
                assert focus.running and focus.clock(now) == "20:00"
                actions["pause_focus"]()
                assert save.get("focus_session") == {"remaining": 1200}
            elif step == "wake":
                assert focus.paused and focus.clock(now) == "20:00"
                assert save.get("reminders")["water"]["next_at"] == BASE + 600
                actions["pause_focus"]()
                assert focus.end == BASE + 1800
                now = BASE + 46 * 60  # 事件循环挂起，单调时钟仅前进数毫秒
                QTest.qWait(600)
                assert not focus.on and save.get("pomodoro_20260101") == 1
                assert save.get("focus_notice") == {"deadline": BASE + 1800, "count": 1}
                assert not save.get("notes")[0]["reminded"]
            elif step == "deliver":
                assert not focus.on and not save.get("focus_notice")
                assert save.get("reminders")["water"]["next_at"] == now + 2700
                assert save.get("notes")[0]["awaiting_done"]
                assert "复盘" not in str(save.get("calendar_seen"))
                message = notify.call_args.args[1]
                assert "离线记事" not in message and "复盘" not in message and "4 条" in message
                assert panel.window.badge.isVisible() and panel.window.badge.text() == "4"
                inspected = []

                def inspect(dialog):
                    dialog.show()
                    QTest.qWait(30)
                    contents = dialog.findChild(QTextEdit).toPlainText()
                    assert "复盘" in contents and "离线记事" in contents
                    assert len(dialog.previous) == 4
                    test = next(b for b in dialog.findChildren(QPushButton) if b.text() == "测试通知")
                    with patch.object(QSystemTrayIcon, "showMessage", side_effect=PermissionError):
                        test.click()
                        assert "权限" in dialog.hint.text()
                    assert len(dialog.previous) == 4
                    inspected.append(True)
                    dialog.close()
                    return 0

                with patch.object(QDialog, "exec", inspect):
                    panel.window.badge.click()
                assert inspected == [True]
            elif step == "history":
                def review(dialog):
                    assert not dialog.previous
                    assert "复盘" not in str(save.get(dialog.inbox.JOURNAL))
                    dialog.undo_button.click()
                    assert len(dialog.previous) == 1
                    dialog.tabs.setCurrentIndex(2)
                    assert len(dialog.matches) == 5
                    click_item(dialog, "离线记事", "恢复")
                    assert panel.window.badge.text() == "2"
                    return 0

                with patch.object(QDialog, "exec", review):
                    actions["recent"]()
            elif step == "reopened":
                assert panel.window.badge.text() == "2"
                assert save.get("notes")[0]["awaiting_done"]
                assert save.get("pomodoro_20260102") == 1
            elif step in ("reschedule", "before_due", "due", "after_due"):
                target = BASE + 87 * 60
                def inspect_plan(dialog):
                    if step == "reschedule":
                        dialog.select_page.click()
                        def choose():
                            picker = QApplication.activeModalWidget()
                            picker.set_time(dt.datetime.fromtimestamp(target))
                            picker.submit.click()
                        QTimer.singleShot(60, choose)
                        dialog.plan.click()
                    assert len(dialog.previous) == 2
                    early = step in ("reschedule", "before_due")
                    assert all(r[3] == target and r[4] == early for r in dialog.previous)
                    assert panel.window.badge.isVisible() == (not early)
                    return 0

                from yuanyuan.engine.reminder_dialog import ReminderDialog
                with patch.object(ReminderDialog, "exec", inspect_plan):
                    actions["recent"]()
                assert save.get("pomodoro_20260102") == 1
            elif step.startswith("series"):
                def series(dialog):
                    if step == "series":
                        def create():
                            form = QApplication.activeModalWidget()
                            form.text.setText("测试周期")
                            form.time.setTime(dt.datetime.fromtimestamp(BASE + 90 * 60).time())
                            form.submit.click()
                        QTimer.singleShot(60, create)
                        dialog.add_repeat.click()
                        assert dialog.tabs.currentIndex() == 4
                    elif step == "series_due":
                        assert panel.window.badge.text() == "3"
                        click_item(dialog, "测试周期", "跳过本次")
                        assert panel.window.badge.text() == "2"
                    else:
                        assert panel.window.badge.text() == "2"
                        assert "撤销跳过" in dialog.undo_button.text()
                        dialog.undo_button.click()
                        assert panel.window.badge.text() == "3"
                        click_item(dialog, "测试周期", "完成")
                        assert panel.window.badge.text() == "2"
                    [row] = [r for r in dialog.previous if r[1] == "repeat"]
                    assert row[4] and row[3] == BASE + 90 * 60 + (0 if step == "series" else 86400)
                    return 0

                from yuanyuan.engine.reminder_dialog import ReminderDialog
                with patch.object(ReminderDialog, "exec", series):
                    actions["recent"]()
            elif step == "repeat":
                assert save.get("pomodoro_20260101") == 1
                assert panel.window.badge.text() == "4"
                def handle(dialog):
                    assert not dialog.log.toPlainText()
                    dialog.select_page.click()
                    dialog.done.click()
                    assert not panel.window.badge.isVisible()
                    assert not save.get("notes") and not save.get("reminder_inbox")
                    dialog.undo_button.click()
                    assert panel.window.badge.text() == "4" and panel.window.badge.isVisible()
                    assert len(save.get("notes")) == 1
                    click_item(dialog, "喝杯水", "已喝水")
                    click_item(dialog, "完成了 1 轮专注", "知道了")
                    click_item(dialog, "复盘", "10 分钟后提醒")
                    click_item(dialog, "离线记事", "10 分钟后提醒")
                    assert len(dialog.previous) == 2 and all(r[4] for r in dialog.previous)
                    assert not panel.window.badge.isVisible()
                    return 0

                with patch.object(QDialog, "exec", handle):
                    actions["recent"]()
                actions["toggle_focus"]()
            else:
                assert not focus.on and not save.get("focus_session")
                assert save.get("pomodoro_20260102") == 1
                # 复盘和记事两条延后项、新完成的专注、久坐。无论系统是否展示都可处理。
                assert panel.window.badge.text() == "4"
                if step == "final":
                    def clear(dialog):
                        click_item(dialog, "复盘", "知道了")
                        click_item(dialog, "离线记事", "完成")
                        click_item(dialog, "起身活动一下", "已起身")
                        click_item(dialog, "完成了 1 轮专注", "知道了")
                        assert not dialog.previous and not panel.window.badge.isVisible()
                        assert not save.get("notes") and not save.get("reminder_inbox")
                        return 0

                    with patch.object(QDialog, "exec", clear):
                        actions["recent"]()
                assert save.get("pomodoro_20260101") == 1
            assert notify.call_count == (2 if step == "quiet_release" else int(step in ("deliver", "expired", "due", "series_due", "cn_makeup"))), notify.call_args_list
            complete.append(True)
        except BaseException:
            errors.append(traceback.format_exc())
        finally:
            QApplication.quit()

    def run(self):
        QTimer.singleShot(10 if step in ("quiet_start", "start", "pause", "wake", "history", "reopened") else 600, exercise)
        QTimer.singleShot(8000, self.quit)
        return original()

    with patch.object(yy.FocusTimer, "now", staticmethod(lambda: now)), \
            patch.object(yy.ForegroundPoller, "is_fullscreen", return_value=step == "wake"), \
            patch.object(yy, "start_hooks", return_value=None), \
            patch.object(QSystemTrayIcon, "showMessage") as notify, \
            patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("禁止联网")), \
            patch.object(QApplication, "exec", run):
        # deliver 模拟系统接受但用户没看到，expired 模拟通知请求显式失败。
        if step in ("expired", "quiet_release"):
            notify.side_effect = PermissionError("测试通知权限不足")
        code = yy.main([])
    if code or errors or not complete:
        sys.__stderr__.write("".join(errors))
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if not os.environ.get(EDITION.env("PROFILE")) or not os.environ.get("YY_TEST_CHILD"):
            raise SystemExit("请直接运行脚本创建临时存档")
        raise SystemExit(child(sys.argv[1]))
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, **{EDITION.env("PROFILE"): tmp}, YY_TEST_CHILD="1")
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        for k in list(env):
            if k.startswith(("YUANYUAN_AI_", "YUANYUAN_RC_AI_")):
                del env[k]
        for name in STEPS:
            if name == "quiet_start":
                env[EDITION.env("PROFILE")] = str(Path(tmp, "quiet"))
            if name == "cn_setup":
                env[EDITION.env("PROFILE")] = str(Path(tmp, "cn"))
            result = subprocess.run([sys.executable, __file__, name], env=env, capture_output=True, timeout=30)
            if result.returncode:
                sys.stderr.buffer.write(result.stdout + result.stderr)
                raise SystemExit(f"{name} 未通过")
            print(f"✓ {name}", flush=True)
        for f in Path(tmp).rglob("*.log"):
            log = f.read_text(encoding="utf-8")
            assert not any(t in log for t in ("Traceback", "内部会议", "敏感事项"))
