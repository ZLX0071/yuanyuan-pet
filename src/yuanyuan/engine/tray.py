"""Native tray presentation and menu bindings."""
import math
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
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


def make_tray(app: QApplication, actions: dict, reminders: ReminderScheduler,
               preview, rebuild_switch=None) -> tuple[QSystemTrayIcon, dict]:
    icon = QIcon(tray_icon_pixmap())
    icon.setIsMask(sys.platform == "darwin")
    tray = QSystemTrayIcon(icon, app)
    menu = QMenu()
    menu.addAction("打开陪伴面板").triggered.connect(lambda: actions["panel"]())
    if "journal" in actions:
        company = menu.addAction("安静陪我 30 分钟")
        def sync_company():
            company.setText("恢复日常陪伴" if actions["is_quiet"]() else "安静陪我 30 分钟")
        company.triggered.connect(lambda: actions["quiet"](not actions["is_quiet"]()))
        menu.aboutToShow.connect(sync_company)
        menu.addAction("相处方式…").triggered.connect(lambda: actions["pace"]())
        menu.addAction("陪伴日记…").triggered.connect(actions["journal"])
    if "wardrobe" in actions:
        menu.addAction("缘缘的衣橱…").triggered.connect(actions["wardrobe"])
        menu.addAction("社区工坊…").triggered.connect(actions["workshop"])
        menu.addAction("生活角…").triggered.connect(actions["corner"])
        gestures = menu.addMenu("日常动作")
        for key, label in GESTURES.items():
            if key in actions["available_gestures"]:
                gestures.addAction(label).triggered.connect(lambda _, k=key: actions["gesture"](k))
        gestures.addSeparator()
        subtle = gestures.addAction("细微动作 · 呼吸与自然停顿")
        subtle.setCheckable(True)
        subtle.setChecked(actions["subtle_enabled"]())
        subtle.triggered.connect(actions["set_subtle"])
    menu.addAction("把缘缘叫到当前屏幕").triggered.connect(lambda: actions["recall"]())
    if sys.platform == "win32":
        def activate(reason):
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                actions["panel"]()
        tray.activated.connect(activate)
    menu.addSeparator()
    center = menu.addAction("提醒中心…")
    center.triggered.connect(lambda: actions["recent"]())
    for label, key in INTERACTION_MENU:
        act = QAction(label, menu)
        act.triggered.connect(lambda _=False, k=key: actions[k]())
        menu.addAction(act)
    if "throw" in actions:
        menu.addAction("手动抛球…").triggered.connect(lambda: actions["throw"]())
    chat = QAction("跟缘缘说话", menu)
    chat.triggered.connect(lambda: actions["chat"]())
    menu.addAction(chat)
    menu.addSeparator()
    a_focus = QAction("开始专注 (25 分钟)", menu)
    a_focus.triggered.connect(lambda: actions["toggle_focus"]())
    a_pause = menu.addAction("暂停专注")
    a_pause.triggered.connect(lambda: actions["pause_focus"]())
    menu.addAction(a_focus)
    a_silent = QAction("暂时隐藏" + HOTKEY, menu)
    a_silent.triggered.connect(lambda: actions["toggle_silent"]())
    menu.addAction(a_silent)
    reminder_refs = {}
    menu_rem = menu.addMenu("提醒")
    for kind, label in (("water", "喝水提醒"), ("rest", "久坐提醒")):
        ra = QAction(label, menu_rem)
        ra.setCheckable(True)
        ra.setChecked(reminders.is_enabled(kind))
        reminder_refs[kind] = ra
        ra.triggered.connect(lambda on, k=kind: actions["reminder"](k, on))
        menu_rem.addAction(ra)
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
    menu_rem.addSeparator()
    menu_rem.addAction("提醒中心…").triggered.connect(lambda: actions["recent"]())
    menu_rem.addAction("我的记事…").triggered.connect(lambda: actions["notes"]())
    menu.addSeparator()
    a_import = QAction("导入宠物包…", menu)
    a_import.triggered.connect(lambda: actions["import_pack"]())
    menu.addAction(a_import)
    menu_switch = menu.addMenu("切换宠物")
    if rebuild_switch:
        menu_switch.aboutToShow.connect(lambda: rebuild_switch(menu_switch))
    a_set = QAction("设置", menu)
    a_set.triggered.connect(lambda: actions["settings"]())
    menu.addAction(a_set)
    menu.addAction("普通 AI 对话记忆…").triggered.connect(lambda: actions["memory"]())
    storage = menu.addAction("本地存档与备份…")
    storage.triggered.connect(lambda: actions["storage"]())
    menu.addSeparator()
    a_share = QAction("把这只宠物打包分享…", menu)
    a_share.triggered.connect(lambda: actions["share_pack"]())
    menu.addAction(a_share)
    menu.addAction("缘缘 " + preview).setEnabled(False)
    a_upd = QAction("检查正式版更新", menu)
    a_upd.triggered.connect(lambda: actions["check_update"](True))
    menu.addAction(a_upd)
    menu.addSeparator()
    quit_act = menu.addAction("退出")
    quit_act.triggered.connect(app.quit)
    tray.setContextMenu(menu)
    tray.show()
    return tray, {"storage": storage, "center": center, "silent": a_silent, "focus": a_focus, "pause": a_pause, "menu": menu, "reminders": reminder_refs}
