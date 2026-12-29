"""Native tray presentation and menu bindings."""
import math
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from yuanyuan.engine.animator import GESTURES
from yuanyuan.sense.focus import FocusTimer
from yuanyuan.sense.reminders import ReminderScheduler

HOTKEY = "" if sys.platform == "darwin" else " (Ctrl+Alt+Y)"

INTERACTION_MENU = (("喂食", "feed"), ("摸摸头", "pet"), ("玩球", "play_ball"),
                    ("握手", "shake"), ("洗澡", "bath"))


def tray_icon_pixmap() -> QPixmap:
    """菜单栏的小爪印。"""
    pm = QPixmap(44, 44)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#f6d7aa"))
    for x, y in ((3,13),(12,5),(23,5),(32,13)):
        p.drawEllipse(x, y, 9, 12)
    p.drawEllipse(13,19,18,17)
    p.drawEllipse(9,24,16,14)
    p.drawEllipse(19,24,16,14)
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def _command(menu, actions, label, key):
    # Several handlers are registered after the tray is created.
    action = menu.addAction(label)
    action.triggered.connect(lambda: actions[key]())
    return action


def _companion_menus(menu, actions):
    play = menu.addMenu("互动与玩耍")
    for label, key in INTERACTION_MENU:
        _command(play, actions, label, key)
        if key == "play_ball" and "throw" in actions:
            _command(play, actions, "手动抛球…", "throw")

    if "wardrobe" in actions:
        gestures = menu.addMenu("日常动作")
        for key, label in GESTURES.items():
            if key in actions["available_gestures"]:
                gestures.addAction(label).triggered.connect(lambda _, k=key: actions["gesture"](k))
        gestures.addSeparator()
        subtle = gestures.addAction("细微动作 · 呼吸与自然停顿")
        subtle.setCheckable(True)
        subtle.setChecked(actions["subtle_enabled"]())
        subtle.triggered.connect(actions["set_subtle"])

    if "wardrobe" in actions or "journal" in actions:
        daily = menu.addMenu("衣橱与生活")
        if "wardrobe" in actions:
            _command(daily, actions, "缘缘的衣橱…", "wardrobe")
            _command(daily, actions, "生活角…", "corner")
            _command(daily, actions, "社区工坊…", "workshop")
        if "journal" in actions:
            if daily.actions():
                daily.addSeparator()
            _command(daily, actions, "陪伴日记…", "journal")
            _command(daily, actions, "相处方式…", "pace")


def _reminder_menu(menu, actions, reminders):
    reminder_refs = {}
    menu_rem = menu.addMenu("提醒与记事")
    _command(menu_rem, actions, "我的记事…", "notes")
    menu_rem.addSeparator()
    for kind, label in (("water", "喝水提醒"), ("rest", "久坐提醒")):
        ra = menu_rem.addAction(label)
        ra.setCheckable(True)
        ra.setChecked(reminders.is_enabled(kind))
        reminder_refs[kind] = ra
        ra.triggered.connect(lambda on, k=kind: actions["reminder"](k, on))
        respond = menu_rem.addMenu(label[:2] + " · 处理提醒")
        respond.setEnabled(ra.isChecked())
        ra.toggled.connect(respond.setEnabled)
        done = respond.addAction("已喝水" if kind == "water" else "已起身")
        later = respond.addAction("10 分钟后提醒")
        done.triggered.connect(lambda _, k=kind: actions["respond"](k, False))
        later.triggered.connect(lambda _, k=kind: actions["respond"](k, True))

        def show_next(k=kind, submenu=respond, title=label[:2]):
            seconds = max(0, math.ceil(reminders.items[k]["next"] - FocusTimer.now()))
            when = f"下次约 {math.ceil(seconds / 60)} 分钟后" if seconds else "等待提醒"
            submenu.setTitle(f"{title} · {when}" if reminders.is_enabled(k) else f"{title} · 已关闭")

        menu_rem.aboutToShow.connect(show_next)
    return reminder_refs


def _management_menu(menu, actions, preview):
    manage = menu.addMenu("数据与管理")
    normal = "本地存档与备份…"
    storage = _command(manage, actions, normal, "storage")
    _command(manage, actions, "普通 AI 对话记忆…", "memory")
    manage.addSeparator()
    _command(manage, actions, "导入宠物包…", "import_pack")
    _command(manage, actions, "把这只宠物打包分享…", "share_pack")
    manage.addSeparator()
    manage.addAction("检查正式版更新").triggered.connect(lambda: actions["check_update"](True))
    manage.addAction("缘缘 " + preview).setEnabled(False)

    # Keep recovery one click away, even when the pet itself is hidden.
    alert = _command(menu, actions, normal, "storage")
    alert.setVisible(False)

    def sync_alert():
        alert.setText(storage.text())
        alert.setVisible(storage.text() != normal)

    storage.changed.connect(sync_alert)
    return storage


def make_tray(app: QApplication, actions: dict, reminders: ReminderScheduler,
              preview, rebuild_switch=None) -> tuple[QSystemTrayIcon, dict]:
    icon = QIcon(tray_icon_pixmap())
    icon.setIsMask(sys.platform == "darwin")
    tray = QSystemTrayIcon(icon, app)
    menu = QMenu()
    _command(menu, actions, "打开陪伴面板", "panel")
    _command(menu, actions, "跟缘缘说话", "chat")
    if "journal" in actions:
        company = menu.addAction("安静陪我 30 分钟")

        def sync_company():
            company.setText("恢复日常陪伴" if actions["is_quiet"]() else "安静陪我 30 分钟")

        company.triggered.connect(lambda: actions["quiet"](not actions["is_quiet"]()))
        menu.aboutToShow.connect(sync_company)

    menu.addSeparator()
    _companion_menus(menu, actions)
    menu.addSeparator()
    pause = _command(menu, actions, "暂停专注", "pause_focus")
    pause.setVisible(False)
    focus = _command(menu, actions, "开始专注 (25 分钟)", "toggle_focus")
    center = _command(menu, actions, "提醒中心…", "recent")
    reminder_refs = _reminder_menu(menu, actions, reminders)

    menu.addSeparator()
    _command(menu, actions, "把缘缘叫到当前屏幕", "recall")
    silent = _command(menu, actions, "暂时隐藏" + HOTKEY, "toggle_silent")
    switch = menu.addMenu("切换宠物")
    if rebuild_switch:
        switch.aboutToShow.connect(lambda: rebuild_switch(switch))

    menu.addSeparator()
    _command(menu, actions, "设置", "settings")
    storage = _management_menu(menu, actions, preview)
    menu.addAction("退出").triggered.connect(app.quit)

    if sys.platform == "win32":
        def activate(reason):
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                actions["panel"]()
        tray.activated.connect(activate)

    tray.setContextMenu(menu)
    tray.show()
    return tray, {"storage": storage, "center": center, "silent": silent, "focus": focus,
                  "pause": pause, "menu": menu, "reminders": reminder_refs}
