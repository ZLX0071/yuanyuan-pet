"""在临时存档内贯穿应用真实接线，默认离屏，Mac 可指定 QT_QPA_PLATFORM=cocoa。"""
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import traceback
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon
from yuanyuan import app as yy


def find(cls):
    return next(w for w in QApplication.topLevelWidgets() if isinstance(w, cls))


def check():
    panel = find(yy.CompanionPanel)
    pet = panel.window
    # 本套通过面板发出动作，原生鼠标拖动会中断回窝。只隔离测试宠物的指针输入。
    pet.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    life = panel.life
    tray = QApplication.instance().findChild(QSystemTrayIcon)
    menu = tray.contextMenu()
    menu.aboutToShow.emit()

    def visible_items():
        return [a for a in menu.actions() if not a.isSeparator() and a.isVisible()]

    primary = {a.text(): a for a in visible_items()}
    assert len(visible_items()) <= 15 and visible_items()[0].text() == "打开陪伴面板"
    assert {"跟缘缘说话", "设置", "切换宠物", "日常动作", "退出"} <= primary.keys()
    assert any(title.startswith("提醒中心") for title in primary)
    assert any(title.startswith("开始专注") for title in primary)
    expected = {
        "互动与玩耍": {"喂食", "摸摸头", "玩球", "手动抛球…", "握手", "洗澡"},
        "衣橱与生活": {"缘缘的衣橱…", "生活角…", "社区工坊…", "陪伴日记…", "相处方式…"},
        "数据与管理": {"本地存档与备份…", "普通 AI 对话记忆…", "导入宠物包…", "把这只宠物打包分享…", "检查正式版更新"},
        "提醒与记事": {"喝水提醒", "久坐提醒", "我的记事…"},
    }
    for title, labels in expected.items():
        group = primary[title].menu()
        assert labels <= {a.text() for a in group.actions() if a.isEnabled() and a.isVisible()}
    assert any(yy.PREVIEW in a.text() for a in primary["数据与管理"].menu().actions())
    if QApplication.platformName() == "offscreen":
        # Cocoa and Windows use their own tray popup. Exercise Qt keyboard navigation here.
        menu.popup(QApplication.primaryScreen().availableGeometry().topLeft())
        for title in expected:
            menu.setActiveAction(primary[title])
            QTest.keyClick(menu, Qt.Key.Key_Right)
            group = primary[title].menu()
            assert group.isVisible()
            QTest.keyClick(group, Qt.Key.Key_Escape)
            assert not group.isVisible() and menu.isVisible()
        QTest.keyClick(menu, Qt.Key.Key_Escape)
        assert not menu.isVisible()
    quiet = primary["安静陪我 30 分钟"]
    for label in ("恢复日常陪伴", "安静陪我 30 分钟"):
        quiet.trigger()
        menu.aboutToShow.emit()
        assert quiet.text() == label
    print("✓ 托盘常用入口、分组、版本和安静状态切换")
    next(a for a in menu.actions() if "跟缘缘说话" in a.text()).trigger()
    chat = find(yy.ChatWindow)
    assert chat.quick.isVisible()
    chat.edit.setText("10分钟后 检查 <测试> &amp;")
    from PyQt6.QtWidgets import QPushButton
    buttons = {b.text(): b for b in chat.quick.findChildren(QPushButton)}
    buttons["记一下"].click()
    QTest.keyClick(chat.edit, Qt.Key.Key_Return)
    buttons["我的记事"].click()
    assert "检查 <测试> &amp;" in chat.view.toPlainText()
    assert yy.pending_notes(life.save)[0]["due"]
    assert not life.save.get("chat_history")
    pet.actions["panel"]()
    assert "将到点" in panel.buttons["recent"].text()
    assert "检查" not in panel.buttons["recent"].toolTip()
    panel.hide()
    chat.edit.setText("不应公开的草稿")
    pet.actions["toggle_silent"]()
    assert not chat.isVisible() and chat.edit.text() == "不应公开的草稿"
    pet._screen_name = "test-removed-display"
    pet.move(-9900, -9900)
    menu.actions()[0].trigger()
    assert QApplication.primaryScreen().availableGeometry().contains(pet.geometry())
    assert not chat.isVisible()
    panel.hide()
    chat.edit.clear()
    chat.hide()
    switch = next(a.menu() for a in menu.actions() if "切换宠物" in a.text())
    switch.aboutToShow.emit()
    if EDITION.dual:
        assert [a.text() for a in switch.actions()] == [
            "杏仁 · 柯基（当前）", "", "bunny-blob", "demo-blob", "orange-blob"]
        assert switch.actions()[1].isSeparator() and not switch.actions()[0].isEnabled()
        assert pet.gait.STRIDE["walk"] < 100
    elif EDITION.community:
        assert [a.text() for a in switch.actions()] == [
            yy.PACK_LABELS.get(key, key) + ("（当前）" if key == yy.SILK_PACK else "")
            for key in ("bunny-blob", "demo-blob", "orange-blob", "yuanyuan-silk")]
        assert [a.isEnabled() for a in switch.actions()] == [True, True, True, False]
    else:
        assert len(switch.actions()) >= 6
    if len(QApplication.screens()) > 1:
        for screen in reversed(QApplication.screens()):
            pet.place_on(screen)
            pet.go_home()
            QTest.qWait(100)
            assert screen.availableGeometry().contains(pet.geometry())
            panel.present()
            QTest.qWait(100)
            print("GEOMETRY",screen.availableGeometry(),pet.frameGeometry(),panel.geometry(),panel.screen().name(),flush=True)
            assert screen.availableGeometry().contains(panel.geometry())
            panel.hide()
        print("✓ 在每块显示器上检查宠物、回窝和面板边界", len(QApplication.screens()))
    pet.go_home()
    assert pet.gait.enabled and pet.pack.scale == .28
    assert abs(pet.width()-115)<=1 and abs(pet.height()-90)<=1
    panel.present()
    panel.more.click()
    assert panel.size_label.isVisible()
    for preset,width in [(.23,95),(.36,148),(.28,115)]:
        QTest.mouseClick(panel.size_buttons[preset],Qt.MouseButton.LeftButton)
        assert life.save.get("scale_studio")==preset and abs(pet.width()-width)<=1
    panel.hide()
    assert pet.sm.current == "sleep"
    pet.contextMenuEvent(None)
    assert panel.isVisible()
    assert panel.screen().availableGeometry().contains(panel.geometry())
    QTest.keyClick(panel, Qt.Key.Key_Escape)
    assert not panel.isVisible()

    def click(key):
        # Let a previous hide/activation finish before opening the next menu.
        QTest.qWait(40)
        pet.contextMenuEvent(None)
        if key in ("roam", "toggle_silent"):
            panel.more.click()
        assert panel.buttons[key].isVisible(), (key, panel.isVisible(), panel.pages.currentIndex())
        QTest.mouseClick(panel.buttons[key], Qt.MouseButton.LeftButton)
        QTest.qWait(45)

    click("roam")
    assert not pet.sm.roaming and life.save.get("roaming") is False
    panel.hide()
    click("feed")
    assert life.intimacy == 2 and life.hunger == 100 and pet.sm.current == 'eat'
    click("play_ball")
    assert pet.ball.isVisible()
    origin = pet.pos()
    QTest.qWait(1900)
    assert pet.pos() != origin and not pet.ball.isVisible() and pet.sm.current == 'play'
    assert life.intimacy == 3
    pet.actions["head_pat"]()
    pat_start,old = pet.sm._frame_t0,life.intimacy
    pet.actions["head_pat"]()
    assert pet.sm.current=="pet" and pet.sm._frame_t0==pat_start and old==life.intimacy
    click("shake")
    assert pet.sm.current == "shake"
    click("bath")
    old = life.intimacy
    click("bath")
    assert old == life.intimacy
    reminder_menu = next(a.menu() for a in menu.actions() if a.text() == "提醒与记事")
    reminder_menu.aboutToShow.emit()
    water = next(a.menu() for a in reminder_menu.actions() if a.menu() and "喝水" in a.text())
    water.actions()[1].trigger()
    reminder_menu.aboutToShow.emit()
    assert "10 分钟" in water.title()
    water.actions()[0].trigger()
    reminder_menu.aboutToShow.emit()
    assert "10 分钟" not in water.title()
    # 读取仍然可用，写入被系统拒绝。专注与提醒必须保持原状态。
    life.save._conn.execute("PRAGMA query_only=ON")
    pet.actions["toggle_focus"]()
    assert not panel.focus.on and "只读" in life.save.problem
    pet.actions["reminder"]("water", False)
    assert life.save.get("reminders")["water"]["enabled"]
    QTest.qWait(1200)
    assert pet.storage_badge.isVisible()
    alert = next(a for a in visible_items() if a.text().startswith("存档需要检查"))
    assert alert.isEnabled()
    life.save._conn.execute("PRAGMA query_only=OFF")
    def check_storage(dialog):
        dialog.retry.click()
        assert "通过" in dialog.status.text() or "空间" in dialog.status.text()
        return 0
    with patch.object(yy.StorageDialog, "exec", check_storage):
        pet.storage_badge.click()
    assert not life.save.problem and not pet.storage_badge.isVisible() and not alert.isVisible()
    click("toggle_focus")
    assert panel.focus.on and panel.isVisible(), (panel.focus.on, panel.isVisible())
    yy.add_note(life.save, dict(id="due", due="2025-01-01 00:00", text="离线测试", reminded=False))
    QTest.qWait(380)
    assert not life.save.get("notes")[-1]["reminded"]
    click("pause_focus")
    assert panel.focus.paused and "继续" in panel.buttons["pause_focus"].text()
    recall = next(a for a in menu.actions() if "叫到当前屏幕" in a.text())
    pet.actions["toggle_silent"]()
    recall.trigger()
    assert pet.isVisible() and not panel.isVisible() and not chat.isVisible()
    assert panel.focus.paused and pet.screen().availableGeometry().contains(pet.geometry())
    assert not pet.ball.isVisible()
    pet.actions["toggle_silent"]()
    marker = yy.PROJ_ROOT / "data" / f".recall-{os.getpid()}"
    # 主事件循环尚未处理请求时再次启动，必须合并且不产生第二个实例。
    for _ in range(2):
        subprocess.run([sys.executable, str(ROOT / "main.py")], check=True, timeout=10)
        assert marker.is_file() and marker.stat().st_size == 0
    QTest.qWait(1300)
    assert not marker.exists() and pet.isVisible() and panel.focus.paused
    assert not chat.isVisible() and not panel.isVisible()
    print("✓ 多次启动合并召回，草稿不显示，专注仍暂停")
    if sys.platform == "win32":
        tray.activated.emit(QSystemTrayIcon.ActivationReason.Context)
        assert not panel.isVisible()
        tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
        assert panel.isVisible()
    else:
        menu.actions()[0].trigger()
    shown = panel.countdown.text()
    QTest.qWait(1150)
    assert panel.countdown.text() == shown
    assert life.save.get("notes")[-1]["awaiting_done"]
    pause = next(a for a in menu.actions() if "继续专注" in a.text())
    pause.trigger()
    assert panel.focus.running and "暂停" in pause.text()

    def exercise_notes(dialog):
        dialog.show()
        QTest.qWait(50)
        def button(label):
            return next(b for b in dialog.scroll.widget().findChildren(QPushButton) if b.text() == label)
        button("10 分钟后提醒").click()
        assert not life.save.get("notes")[-1]["reminded"]
        assert life.save.get("notes")[-1]["due"] != "2025-01-01 00:00"
        button("完成").click()
        assert len(yy.pending_notes(life.save)) == 1
        dialog.close()

    with patch.object(yy.NotesDialog, "exec", exercise_notes):
        pet.actions["notes"]()
    click("toggle_focus")
    assert not panel.focus.on
    assert "未计入" in panel.status()
    panel.focus.duration = 0.4
    click("toggle_focus")
    count_key = yy.time.strftime("pomodoro_%Y%m%d")
    QTest.qWait(1050)
    assert life.save.get(count_key) == 1 and "已完成 1" in panel.status()
    assert not pause.isVisible() and panel.countdown.isHidden(), (
        pause.isVisible(), panel.isVisible(), panel.countdown.isHidden())
    # Cocoa can auto-hide the panel on deactivation before the timer completes.
    click("toggle_focus")
    assert panel.focus.on and not panel.countdown.isHidden()
    panel.hide()
    QTest.qWait(1050)
    assert life.save.get(count_key) == 2 and not panel.isVisible()
    assert not pause.isVisible() and panel.countdown.isHidden(), (
        pause.isVisible(), panel.isVisible(), panel.countdown.isHidden())
    print("✓ 托盘处理提醒、专注延后、面板暂停、托盘恢复、记事延后与完成、面板收起后到点同步")
    assert not panel.focus.on
    click("toggle_silent")
    assert not pet.isVisible() and not find(yy.Bubble).isVisible()
    menu.actions()[0].trigger()
    assert panel.isVisible() and pet.isVisible()
    panel.hide()
    click("chat")
    chat = find(yy.ChatWindow)
    chat.send_requested.emit("记一下 买狗粮")
    assert life.save.get("notes")[-1]["text"] == "买狗粮"
    chat.send_requested.emit("握手")
    assert pet.sm.current == "shake"
    # 模拟服务切换。显式记事永不出站，主请求耗尽额度后不再触发抽取。
    def configure(dialog):
        dialog.ed_base.setText("https://example.invalid/v1")
        dialog.ed_model.setText("mock")
        dialog.ed_key.setText("fake")
        dialog.sp_budget.setValue(5)
        dialog._save()
        return dialog.result()

    with patch.object(yy, "set_autostart"), patch.object(yy, "get_autostart", return_value=False), \
            patch.object(yy.SettingsDialog, "exec", configure), \
            patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))]), \
            patch.object(yy.Provider, "chat", return_value=("模拟回复", 5)) as request:
        pet.actions["settings"]()
        assert not chat.quick.isVisible()
        chat.send_requested.emit("记一下 私密测试内容")
        request.assert_not_called()
        # 在请求和回复之间切换静默。迟到的正文不能弹到桌面。
        request.return_value = ("仅在聊天查看", 0)
        with patch.object(yy.Bubble, "show_text") as popup:
            chat.send_requested.emit("你好")
            pet.actions["toggle_silent"]()
            pet.actions["toggle_silent"]()
            QTest.qWait(600)
            assert life.save.get("chat_history")[-1]["content"] == "仅在聊天查看"
            assert "仅在聊天查看" not in str(popup.call_args_list)
        request.reset_mock()
        request.return_value = ("模拟回复", 5)
        pet.actions["chat"]()
        chat.send_requested.emit("提醒我买狗粮")
        QTest.qWait(550)
        assert "模拟回复" in chat.view.toPlainText()
        chat.send_requested.emit("提醒我开会")
        QTest.qWait(550)
        assert "额度" in chat.view.toPlainText()
        request.assert_called_once()
        assert "私密测试内容" not in str(request.call_args)
    chat.hide()
    click("walk")
    assert pet.sm.current == 'walk'
    geo = pet._current_geo()
    target = geo.right()+1-pet.width()-24
    pet.move(target-74, pet.y())
    click("home")
    assert pet.sm.current == 'walk' and pet.x() < target
    for _ in range(55):
        QTest.qWait(40)
        if pet.sm.current == 'sleep':
            break
    assert pet.x() == target
    assert pet.sm.current == 'sleep'
    print('✓ 菜单切换列表、右键面板、Esc、散步开关、首喂、追球、握手、洗澡冷却、专注、隐藏恢复、散步、回窝')


if __name__ == '__main__':
    # Windows 不允许删除仍被应用持有的日志、锁或数据库。
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if not k.startswith("YUANYUAN_")}
            env.update(**{EDITION.env("PROFILE"): tmp}, YY_COMPANION_CHILD="1")
            result = subprocess.run([sys.executable, __file__, "--child"], env=env, timeout=45)
            raise SystemExit(result.returncode)
    if sys.argv[1:] != ["--child"] or not os.environ.get("YY_COMPANION_CHILD"):
        raise SystemExit("请直接运行脚本创建临时存档")
    tmp = os.environ[EDITION.env("PROFILE")]
    original = QApplication.exec
    errors = []

    def exercise():
        try:
            check()
        except BaseException:
            errors.append(traceback.format_exc())
        finally:
            QApplication.quit()

    def run(self):
        QTimer.singleShot(200, exercise)
        QTimer.singleShot(35000, self.quit)
        return original()

    with patch.object(yy, "PROJ_ROOT", Path(tmp)), \
            patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("禁止网络")), \
            patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(yy.ForegroundPoller, "is_fullscreen", return_value=False), \
            patch.object(QApplication, "exec", run), patch.object(yy,"start_hooks",lambda q: None):
        code = yy.main([])
        logs = ''.join(p.read_text(encoding="utf-8") for p in Path(tmp).glob('data/logs/*.log'))
        if code or errors or 'Traceback' in logs or '✓ 菜单' not in logs:
            sys.__stderr__.write(logs + ''.join(errors))
            sys.exit(1)
