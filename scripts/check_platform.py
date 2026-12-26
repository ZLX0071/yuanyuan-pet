"""平台兼容与设置面板回归。使用临时表单和模拟时钟，不连接服务或写入用户设置。"""
import os
import queue
import sys
import time
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from yuanyuan.autostart import get_autostart
from yuanyuan.sense.events import SenseAggregator
from yuanyuan.sense.hooks import ForegroundPoller, start_hooks
from yuanyuan.sense.reminders import ReminderScheduler


def check_mac() -> None:
    assert not get_autostart()
    assert ForegroundPoller().poll() == (None, False)
    native = start_hooks(queue.Queue())
    assert set(native) == {"last_move"} and "pynput" not in sys.modules
    assert 0 < native["last_move"]() <= time.monotonic()

    with patch("ctypes.CDLL") as lib, patch("time.monotonic", side_effect=[100, 106, 108, 109]):
        idle = lib.return_value.CGEventSourceSecondsSinceLastEventType
        idle.side_effect = [6, 7.999, 0.3]
        read = start_hooks(queue.Queue())["last_move"]
        assert [read(), read(), read()] == [100, 100, 108.7]
    agg = SenseAggregator(t0=100, idle_s=5, work_s=7, break_gap_s=5)
    assert agg.poll(106) == ["long_idle"]
    assert agg.poll(108) == []
    agg.feed("move", 108.7)
    assert agg.poll(109) == ["user_return"]
    print("✓ Mac 系统空闲时长、离开与返回、无键鼠监听")


def check_settings() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtCore import QThreadPool
    from PyQt6.QtWidgets import QApplication, QMessageBox, QPushButton
    from yuanyuan.settings_dialog import SettingsDialog

    app = QApplication([])
    if sys.platform == "darwin":
        poller = ForegroundPoller()
        assert poller._fullscreen is not None
        assert isinstance(poller.is_fullscreen(None), bool)
    ctx = {
        "ai_cfg": lambda: None, "reminders": ReminderScheduler(None),
        "get_dnd": dict, "get_schedule": dict, "get_scale": lambda: 0.42,
        "pack_states": ["drag", "idle", "sleep", "eat"], "get_focus_min": lambda: 25,
        "get_autostart": lambda: False, "now": lambda: 10,
    }
    for key in ("save_ai_cfg", "set_focus_min", "apply_scale", "save_dnd",
                "save_schedule", "set_autostart"):
        ctx[key] = Mock()
    dialog = SettingsDialog(ctx)
    dialog.show()
    app.processEvents()
    assert dialog.tabs.count() == 3 and dialog.height() < 700
    dialog.tabs.setCurrentIndex(2)
    with patch("yuanyuan.ai.provider.Provider") as provider, patch.object(QMessageBox, "information") as info:
        provider.return_value.chat.return_value = ("OK", 1)
        dialog.ed_key.setText("test")
        dialog.ed_base.setText("https://example.invalid")
        dialog.ed_model.setText("test")
        dialog.btn_test.click()
        assert not dialog.btn_test.isEnabled()
        assert QThreadPool.globalInstance().waitForDone(2000)
        app.processEvents()
        assert dialog.btn_test.isEnabled()
        info.assert_called_once()
        for field in (dialog.ed_key, dialog.ed_base, dialog.ed_model):
            field.clear()
    dialog.tabs.setCurrentIndex(1)
    actions = {b.text(): b for b in dialog.findChildren(QPushButton)}
    actions["填入示例"].click()
    table = dialog.table_sched
    assert table.cellWidget(0, 1).currentData() == "idle"
    assert table.cellWidget(0, 1).findData("drag") == -1
    with patch.object(QMessageBox, "warning") as warn:
        for t, d in (("27:20", "2"), ("07:20", "不是数字"), ("07:20", "nan")):
            table.item(0, 0).setText(t)
            table.item(0, 3).setText(d)
            actions["保存并应用"].click()
        assert warn.call_count == 3
        ctx["save_dnd"].assert_not_called()
    table.item(0, 3).setText("2.5")
    dialog.rem_widgets["water"][1].setValue(35)
    actions["保存并应用"].click()
    assert dialog.result() == 1
    assert ctx["save_schedule"].call_args.args[0]["entries"][0]["duration_s"] == 2.5
    assert ctx["reminders"].items["water"]["next"] == 2110
    ctx["save_ai_cfg"].assert_not_called()
    ctx["set_autostart"].assert_not_called()
    with patch("yuanyuan.settings_dialog.sys") as platform, patch.object(QMessageBox, "warning") as warning:
        platform.platform = "win32"
        ctx["get_autostart"] = Mock(side_effect=PermissionError())
        denied = SettingsDialog(ctx)
        denied.show()
        app.processEvents()
        assert not denied.cb_autostart.isEnabled()
        denied._save()
        assert denied.result() == 1
        ctx["set_autostart"].assert_not_called()
        ctx["get_autostart"] = lambda: False
        retry = SettingsDialog(ctx)
        retry.show()
        app.processEvents()
        ctx["persist_settings"] = Mock()
        retry.sp_focus.setValue(45)
        retry.rem_widgets["water"][1].setValue(60)
        retry.cb_autostart.click()
        ctx["set_autostart"].side_effect = PermissionError()
        retry._save()
        ctx["persist_settings"].assert_called_once()
        ctx["set_focus_min"].assert_called_with(45)
        assert ctx["reminders"].items["water"]["next"] == 3610
        assert retry.result() == 0 and retry.isVisible()
        assert "其他设置已保存" in warning.call_args.args[2]
        ctx["set_autostart"].side_effect = None
        retry._save()
        assert retry.result() == 1
        ctx["set_autostart"].assert_called_with(True)
        ctx["set_autostart"].reset_mock()
        ctx["get_autostart"] = lambda: "other"
        stale = SettingsDialog(ctx)
        stale.show()
        app.processEvents()
        assert stale.repair_startup.isVisible() and stale.cb_autostart.isChecked()
        stale.repair_startup.click()
        stale.reject()
        ctx["set_autostart"].assert_not_called()
        keep = SettingsDialog(ctx)
        keep._save()
        ctx["set_autostart"].assert_not_called()
        repair = SettingsDialog(ctx)
        repair.repair_startup.click()
        repair._save()
        ctx["set_autostart"].assert_called_once_with(True)
        ctx["set_autostart"].reset_mock()
        disable = SettingsDialog(ctx)
        disable.cb_autostart.click()
        assert not disable.repair_startup.isEnabled()
        disable._save()
        ctx["set_autostart"].assert_called_once_with(False)
        ctx["get_autostart"] = lambda: False
        print("✓ 登录启动状态、读取受限、写入重试、取消、切换目录和关闭")
    ctx["ai_cfg"] = lambda: {"environment": True, "model": "deepseek-v4.1-flash",
                              "api_key": "mock", "base_url": "https://example.invalid/v1"}
    managed = SettingsDialog(ctx)
    managed.tabs.setCurrentIndex(2)
    managed.show()
    app.processEvents()
    assert not managed.ed_key.text() and managed.ed_base.isReadOnly()
    with patch("yuanyuan.ai.provider.Provider") as provider, patch.object(QMessageBox, "information"):
        provider.return_value.chat.return_value = ("OK", 1)
        managed.btn_test.click()
        assert QThreadPool.globalInstance().waitForDone(2000)
        app.processEvents()
        assert provider.call_args.args[0]["api_key"] == "mock"
    managed._save()
    assert managed.result() == 1
    ctx["save_ai_cfg"].assert_not_called()
    ctx["ai_cfg"] = lambda: {"environment": True}
    disabled = SettingsDialog(ctx)
    assert not disabled.btn_test.isEnabled() and disabled.ed_key.isReadOnly()
    from yuanyuan.engine.notes_dialog import NotesDialog
    notes = [{"text": "<测试>", "id": str(i)} for i in range(40)]
    window = NotesDialog({"get_notes": lambda: notes, "on_delete": Mock(), "on_done": Mock()})
    window.show()
    app.processEvents()
    assert window.scroll.verticalScrollBar().maximum() > 0
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        window._act("on_delete", "0")
    window.ctx["on_delete"].assert_not_called()
    window._act("on_done", "1")
    window.ctx["on_done"].assert_called_once_with("1")
    notes.clear()
    window.refresh()
    assert "0" in window.heading.text()
    print("✓ 设置分栏、作息示例及校验、提醒保存、未配置 AI 时不启动服务")


if __name__ == "__main__":
    if sys.platform == "darwin":
        check_mac()
    check_settings()
