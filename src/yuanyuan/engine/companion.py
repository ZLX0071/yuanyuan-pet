"""紧贴宠物的小面板。界面只读养成状态，所有动作走主窗口的同一组回调。"""
from __future__ import annotations

import math
import time
from PyQt6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedLayout, QVBoxLayout, QWidget

from .outfit import decorate
from .supply_button import SupplyButton

ALIGN = Qt.AlignmentFlag.AlignCenter
INK = "#44342e"
CARE = [
    ("feed", "喂食", "eat", "#f9e9d4"), ("pet", "摸摸", "excited", "#f9e1df"),
    ("play_ball", "玩球", "play", "#e2eddc"), ("shake", "握手", "shake", "#eee5f4"),
    ("bath", "洗澡", "bath", "#dfeef4"),
]
SIZES = [("小", .23), ("标准", .28), ("大", .36)]


def cooldown_text(seconds):
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    clock = f"{minutes:02}:{seconds:02}"
    return f"{hours}:{clock}" if hours else clock


def anchored_position(rect, size, margin=8):
    screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    x = rect.center().x() - size.width() // 2
    y = rect.top() - size.height() - margin
    if y < area.top():
        y = rect.bottom() + margin
    return (max(area.left(), min(x, area.right() + 1 - size.width())),
            max(area.top(), min(y, area.bottom() + 1 - size.height())))


def text(p, rect, value, size, color=INK, bold=False, align=ALIGN):
    font = QFont()
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium)
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(QRectF(*rect), align, value)


def sprite(pack, state, outfit=None):
    if state == "excited" and "pet" in pack.states:
        state = "pet"
    pm = QPixmap(str(pack.states.get(state, pack.states[pack.default_state]).frame_paths[0]))
    if pack.path.name == "yuanyuan-silk":
        if outfit:
            pm = decorate(pm, state, 0, outfit)
        return pm.copy(86, 0, 312, 380)
    if pack.path.name == "yuanyuan-3d":
        return pm.copy(51, 10, 382, 370)
    return pm


def draw_sprite(p, pm, x, y, w, h):
    size = pm.size().scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio)
    target = QRectF(x + (w - size.width()) / 2, y + h - size.height(), size.width(), size.height())
    p.drawPixmap(target, pm, QRectF(pm.rect()))


class CareButton(QPushButton):
    def __init__(self, label, pm, color):
        super().__init__(label)
        self.pm, self.color = pm, color
        self.remaining = 0
        self.lift = 0.
        self.motion = QVariantAnimation(self)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self._lift)
        self.pressed.connect(lambda: self._animate(-2., 65))
        self.released.connect(lambda: self._animate(3. if self.underMouse() else 0.))
        self.setMinimumWidth(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def _lift(self, value):
        self.lift = value
        self.update()

    def _animate(self, target, duration=140):
        self.motion.stop()
        self.motion.setDuration(duration)
        self.motion.setStartValue(self.lift)
        self.motion.setEndValue(target)
        self.motion.start()

    def enterEvent(self, event):
        if self.isEnabled():
            self._animate(3.)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate(0.)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self.motion.stop()
        self.lift = 0.
        super().hideEvent(event)

    def set_remaining(self, seconds):
        if self.remaining == seconds:
            return
        self.remaining = seconds
        self.setEnabled(not seconds)
        self.setCursor(Qt.CursorShape.ForbiddenCursor if seconds else Qt.CursorShape.PointingHandCursor)
        message = f"让我歇一会儿吧，{cooldown_text(seconds)} 后可以再{self.text()}。" if seconds else ""
        self.setAccessibleDescription(message)
        self.setToolTip(message)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)
        active = self.isEnabled() and (self.underMouse() or self.hasFocus())
        p.setBrush(QColor("#f6f0e8" if self.remaining else self.color if active else "transparent"))
        p.drawRoundedRect(self.rect(), 13, 13)
        p.translate((self.width()-62)/2, 0)
        if self.remaining:
            p.setOpacity(.55)
            draw_sprite(p, self.pm, 4, 4, 54, 37)
            p.setOpacity(1.)
            text(p, (0, 41, 62, 18), self.text(), 12, "#6a5c52", True)
            text(p, (0, 58, 62, 18), cooldown_text(self.remaining), 11, "#6a5c52")
        else:
            draw_sprite(p, self.pm, 4, 7-self.lift, 54, 48)
            text(p, (0, 55, 62, 22), self.text(), 12, bold=True)


class PanelSupplyButton(SupplyButton):
    """窄屏给添粮、加水留出位置，读屏仍使用完整说明。"""

    def refresh(self):
        super().refresh()
        if self.isEnabled() and self.width() < 156:
            self.caption = self.label + "空"

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()


class AnchoredTool(QWidget):
    """macOS 可能在跨屏首次显示后异步恢复之前的 frame。只校正一次，避免来回抢位置。"""

    _target = None

    def at_anchor(self, rect, size):
        x, y = anchored_position(rect, size)
        self.setGeometry(x, y, size.width(), size.height())
        self._target = self.geometry()

    def moveEvent(self, event):
        super().moveEvent(event)
        if self.isVisible() and self._target and self.geometry() != self._target:
            QTimer.singleShot(0, self._verify_target)

    def _verify_target(self):
        if self.isVisible() and self._target and self.geometry() != self._target:
            rect, self._target = self._target, None
            self.setGeometry(rect)


class CompanionPanel(AnchoredTool):
    def __init__(self, window, life, actions, focus):
        # Qt.Popup 在 macOS 会被系统迁回鼠标所在屏幕，使用独立工具窗。
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.window, self.life, self.actions, self.focus = window, life, actions, focus
        self._outfit = None
        self._portrait = ('idle', 0)
        self.hero = sprite(window.pack, 'idle')
        self.buttons = {}
        self._feedback_until = 0.0
        self.supplies = {}
        height = 434 if "corner" in actions else 394
        self.setFixedSize(388, height + (38 if actions.get("pets") else 0))
        self.setStyleSheet("""
            QPushButton {background:#f6eddf; color:#553b30; border:0; border-radius:11px;
                         font-size:13px; font-weight:500; padding:0 3px;}
            QPushButton:hover, QPushButton:focus {background:#eedbc4;}
            QPushButton:pressed {background:#e6ccaf;}
            QPushButton#chat {background:#93452e; color:white; border-radius:16px; font-weight:600;}
            QPushButton#quiet {background:#e5eee7; color:#315b50; border-radius:16px;}
            QPushButton#quiet:hover, QPushButton#quiet:focus {background:#cce0d4;}
            QPushButton#chat:hover, QPushButton#chat:focus {background:#70321f;}
            QPushButton#toggle_focus, QPushButton#pause_focus {background:#e4eee4; color:#285747;}
            QPushButton#toggle_focus:hover, QPushButton#pause_focus:hover,
            QPushButton#toggle_focus:focus, QPushButton#pause_focus:focus {background:#cce0ce;}
            QPushButton[link="true"] {background:transparent; font-size:13px;}
            QPushButton[link="true"]:hover, QPushButton[link="true"]:focus {background:#f5e9d8;}
            QPushButton:checked {background:#e1eddf; color:#275246; font-weight:600;}
            QPushButton#quit {color:#943e28;}
            QPushButton#dismiss {background:#fff9ec; color:#73533f; font-size:17px; border-radius:13px;}
            QPushButton#dismiss:hover, QPushButton#dismiss:focus {background:#f3d9b9;}
        """)
        self.dismiss = QPushButton("×", self)
        self.dismiss.setObjectName("dismiss")
        self.dismiss.setAccessibleName("关闭面板")
        self.dismiss.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dismiss.clicked.connect(self.hide)
        self.message = QLabel(self)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.message.setStyleSheet("font-size:14px; color:#633d2e; font-weight:500;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 201, 16, 8)
        layout.setSpacing(10)
        if actions.get("pets"):
            pets = QHBoxLayout()
            for label, active, switch in actions["pets"]:
                button = QPushButton(label)
                button.setFixedHeight(28)
                button.setCheckable(True)
                button.setChecked(active)
                button.setEnabled(not active)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _, fn=switch: fn())
                pets.addWidget(button, 1)
            layout.addLayout(pets)
        self.pages = QStackedLayout()
        layout.addLayout(self.pages, 1)

        def page():
            widget = QWidget()
            self.pages.addWidget(widget)
            column = QVBoxLayout(widget)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(6)
            return column

        column = page()

        def row(parent):
            r = QHBoxLayout()
            r.setSpacing(8)
            parent.addLayout(r)
            return r

        def attach(r, key, button, height, link=False):
            self.buttons[key] = button
            button.setObjectName(key)
            button.setProperty("link", link)
            button.setFixedHeight(height)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False: self.run(key))
            if r is not None:
                r.addWidget(button, 1)
            else:
                button.setParent(self)

        attach(None, "chat", QPushButton("聊聊天"), 32)
        self.buttons["chat"].setAccessibleName("和" + window.pack.name + "聊聊天")

        if "quiet" in actions:
            attach(None, "quiet", QPushButton("安静陪我"), 32)
            self.buttons["quiet"].setToolTip("安静陪伴半小时，不暂停提醒。再次点击可提前结束。")

        care = row(column)
        for key, label, state, color in CARE:
            b = CareButton(label, sprite(window.pack, state), color)
            attach(care, key, b, 82)
            if key not in (window.pack.life_interactions or {}) and key not in ("feed", "pet"):
                b.hide()
        if "corner" in actions:
            bowls = row(column)
            for kind in ("food", "water"):
                button = PanelSupplyButton(kind, window.corner, self.show_feedback)
                self.supplies[kind] = button
                bowls.addWidget(button, 1)
                window.corner.stock_changed.connect(button.refresh)
            if "throw" in actions:
                attach(bowls, "throw", QPushButton("手动抛球"), 36)
                self.buttons["throw"].setToolTip("拖动小球，松手抛出。右键收起。")
        main = row(column)
        if 'drink' in actions:
            attach(main, 'drink', QPushButton('喂水'), 36)
        for key, label in [('walk','去散步'), ('home','回窝小睡')]:
            attach(main, key, QPushButton(label), 36)
        self.buttons['walk'].setVisible('walk' in window.pack.states)
        self.buttons['home'].setVisible('sleep' in window.pack.states)
        self.countdown = QLabel()
        self.countdown.setAlignment(ALIGN)
        self.countdown.setStyleSheet("font-size:20px; color:#365950; font-weight:600;")
        main.insertWidget(0, self.countdown, 1)
        attach(main, "pause_focus", QPushButton("暂停"), 36)
        attach(main, "toggle_focus", QPushButton("专注"), 36)
        self.countdown.hide()
        self.buttons["pause_focus"].hide()
        main.setStretchFactor(self.buttons["toggle_focus"], 2)
        column = page()
        sizes = row(column)
        self.size_label = QLabel("桌宠大小")
        self.size_label.setStyleSheet("color:#68564c; font-size:12px; padding-left:9px;")
        sizes.addWidget(self.size_label, 1)
        self.size_buttons = {}
        for label, scale in SIZES:
            choice = QPushButton(label)
            choice.setCheckable(True)
            choice.setAccessibleName(f"桌宠大小 {label}")
            choice.setCursor(Qt.CursorShape.PointingHandCursor)
            choice.setFixedHeight(29)
            choice.clicked.connect(lambda _, s=scale: self.resize_pet(s))
            self.size_buttons[scale] = choice
            sizes.addWidget(choice, 1)
        tools = row(column)
        attach(tools, "roam", QPushButton("自由活动"), 34)
        self.buttons["roam"].setCheckable(True)
        self.buttons["roam"].setVisible("walk" in window.pack.states)
        if "corner" in actions:
            attach(tools, "corner", QPushButton("生活角"), 34)
        if "workshop" in actions:
            attach(tools, "workshop", QPushButton("社区工坊"), 34)
        options = row(column)
        if "pace" in actions:
            attach(options, "pace", QPushButton("相处方式"), 34, True)
        for key, label in [("settings", "设置"), ("toggle_silent", "暂时隐藏"), ("quit", "退出桌宠")]:
            attach(options, key, QPushButton(label), 34, True)

        footer = row(layout)
        footer.setSpacing(2)
        if "wardrobe" in actions:
            attach(footer, "wardrobe", QPushButton("衣橱"), 32, True)
        if "journal" in actions:
            attach(footer, "journal", QPushButton("日记"), 32, True)
            self.buttons["journal"].setAccessibleName("陪伴日记")
            self.buttons["journal"].setToolTip("陪伴日记 · 查看习惯和管理本地记忆")
        attach(footer, "notes", QPushButton("记事"), 32, True)
        attach(footer, "recent", QPushButton("提醒中心"), 32, True)
        footer.setStretchFactor(self.buttons["recent"], 2)
        self.buttons["recent"].hide()
        self.more = QPushButton("更多")
        self.more.setFixedHeight(32)
        self.more.setCheckable(True)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.toggled.connect(self._switch_page)
        footer.addWidget(self.more, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def _switch_page(self, expanded):
        self.pages.setCurrentIndex(int(expanded))
        self.more.setText("返回" if expanded else "更多")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.dismiss.setGeometry(self.width()-36, 10, 26, 26)
        self.message.setGeometry(142, 61, self.width()-154, 43)
        width = (self.width()-166)//2 if "quiet" in self.buttons else 116
        self.buttons["chat"].setGeometry(142, 109, width, 32)
        if "quiet" in self.buttons:
            self.buttons["quiet"].setGeometry(150+width, 109, width, 32)

    def dress(self, outfit):
        self._outfit = outfit
        self._portrait = None
        self._refresh_portrait()
        for key, _, state, _ in CARE:
            self.buttons[key].pm = sprite(self.window.pack, state, outfit)
            self.buttons[key].update()
        self.update()

    def resize_pet(self, scale):
        if "resize_pet" in self.actions:
            self.actions["resize_pet"](scale)
        self.refresh()
        self._realign()

    def run(self, key):
        if not self.buttons[key].isEnabled():
            return
        if key in ("pause_focus", "toggle_focus"):
            self.actions[key]()
            self.refresh()
            return
        if key == "quiet":
            self._feedback_until = 0.
            self.actions["quiet"](not self.actions["is_quiet"]())
            self.refresh()
            return
        if key == "roam":
            self.actions[key](self.buttons[key].isChecked())
            self.refresh()
            return
        self.hide()
        QTimer.singleShot(0, self.actions[key])

    def _refresh_portrait(self):
        # Cache the full-size dressed drawing independently of desktop zoom.
        pose = ("idle", 0)
        if "quiet" in self.buttons and self.actions["is_quiet"]():
            pose = ("settle", 3)
        elif "journal" in self.buttons and not self.focus.on and not self.life.need():
            manner = getattr(self.window.sm, "manner", None)
            if manner and manner.established:
                if self.life.mood < 45:
                    pose = {"pet": ("pet", 5), "shake": ("shake", 1),
                            "play_ball": ("settle", 3)}[manner.style]
                else:
                    pose = {"pet": ("pet", 4), "shake": ("shake", 0),
                            "play_ball": ("excited", 0)}[manner.style]
        if pose == self._portrait:
            return
        pack = self.window.pack
        state, index = pose
        if state == "idle" or state not in pack.states or index >= len(pack.states[state].frame_paths):
            self.hero = sprite(pack, "idle", self._outfit)
        else:
            pm = QPixmap(str(pack.states[state].frame_paths[index]))
            if self._outfit:
                pm = decorate(pm, state, index, self._outfit)
            self.hero = pm.copy(32, 0, 436, 380)
        self._portrait = pose

    def refresh(self):
        if "quiet" in self.buttons:
            self.buttons["quiet"].setText("恢复日常" if self.actions["is_quiet"]() else "安静陪我")
        self._refresh_portrait()
        for b in self.supplies.values():
            b.refresh()
        scale = self.window.pack.scale
        for preset, button in self.size_buttons.items():
            button.setEnabled("resize_pet" in self.actions)
            button.setChecked(math.isclose(scale, preset, abs_tol=.001))
        self.size_label.setText("桌宠大小" if any(b.isChecked() for b in self.size_buttons.values())
                                else f"自定 {scale:.2f}")
        now = time.time()
        interactions = self.window.pack.life_interactions or {}
        for key, *_ in CARE:
            rule = interactions.get(key) or {}
            wait = 60 * float(rule.get("cooldown_min") or 0)
            last = float(self.life.save.get(f"last_use_{key}", 0) or 0) if wait else 0
            self.buttons[key].set_remaining(max(0, math.ceil(last + wait - now)))
        enabled = self.life.save.get("roaming", True)
        self.buttons["roam"].setChecked(enabled)
        self.buttons["roam"].setText("自由散步 ✓" if enabled else "原地陪伴")
        f = self.focus
        self.countdown.setVisible(f.on)
        self.countdown.setText(f.clock(f.now()))
        self.buttons["pause_focus"].setVisible(f.on)
        self.buttons["pause_focus"].setText("继续专注" if f.paused else "暂停")
        if "throw" in self.buttons:
            self.buttons["throw"].setVisible(not f.on)
        if "drink" in self.buttons:
            self.buttons["drink"].setVisible(not f.on)
        self.buttons["walk"].setVisible(not f.on and "walk" in self.window.pack.states)
        self.buttons["home"].setVisible(not f.on and "sleep" in self.window.pack.states)
        toggle = self.buttons["toggle_focus"]
        toggle.setText("结束本轮" if f.on else f"专注 {int(f.duration//60)} 分钟")
        toggle.setToolTip("提前结束不计入今日番茄钟" if f.on else "开始计时，期间延后提醒")
        if toggle.property("activeRound") != f.on:
            toggle.setProperty("activeRound", f.on)
            toggle.setStyleSheet("QPushButton {background:#f4eee6; color:#694637;}" if f.on else "")
        self._update_message()
        self.update()

    def _update_message(self):
        message = self.status()
        if self.message.text() == message:
            return
        self.message.setText(message)
        self.message.setToolTip(message)

    def show_feedback(self, message):
        self._feedback = message
        self._feedback_until = time.monotonic() + 6
        self._update_message()
        self.update()

    def status(self):
        if self.focus.paused:
            return "已暂停，提醒已恢复。"
        if self.focus.on:
            return f"我陪你专心到 {time.strftime('%H:%M', time.localtime(self.focus.end))}。"
        if time.monotonic() < self._feedback_until:
            return self._feedback
        if "quiet" in self.buttons and self.actions["is_quiet"]():
            remaining = self.window.sm.quiet_company.manual_until - time.monotonic()
            if remaining > 0:
                return f"安静陪你 {math.ceil(remaining/60)} 分钟。提醒照常。"
            return "你先忙，我在这儿安静歇会儿。"
        if self.window.ball.isVisible():
            return "球球，等我一下！"
        corner = getattr(self.window, "corner", None)
        if corner and corner.visits and corner.visits.offer:
            return {"welcome": "等到你啦，真开心！", "cuddle": "想蹭蹭你的手。",
                    "bring": "想和你一起玩球！", "paw": "给你一只小爪爪。"}[corner.visits.offer]
        if corner and corner.asking:
            return "饭盆空了，帮我添粮吧。" if corner.asking == "food" else "水碗空了，帮我加水吧。"
        if corner and (corner.manual_water or corner.meal == "water"):
            return "咕嘟咕嘟，喝水啦！"
        if corner and corner.trip in ("food", "water"):
            return "去吃饭啦！" if corner.trip == "food" else "去喝水啦！"
        phrase = {
            "pet": "耳朵这里也想摸摸。", "sleep": "呼噜呼噜……", "dozy": "眼皮有点沉了……",
            "walk": "我去附近转一圈。", "eat": "吧唧吧唧，真香！",
            "bath": "洗香香啦。", "shake": "给你一只小爪子。",
            "play": "再扔一次好不好？", "excited": "嘿嘿，你来啦！",
        }.get(self.window.sm.current)
        if phrase:
            return phrase
        if self.life.hunger < 30:
            return "肚子咕咕叫了……"
        if getattr(self.life, "hydration", 80) < 30:
            return "想喝一口水……"
        journal = self.life.journal if "journal" in self.buttons else None
        if self.life.mood < 45:
            if journal and journal.manner.established:
                return {"pet": "想靠着你的手，歇一小会儿。",
                        "shake": "把手给我握一会儿，好吗？",
                        "play_ball": "球先放一边，陪我坐坐吧。"}[journal.manner.style]
            return "摸摸我的耳朵好不好？"
        if journal and self.window.sm.roaming:
            preference = journal.favorite
            if preference:
                return {"pet": "还想再蹭蹭你的手。", "shake": "今天也来握个手吧？",
                        "play_ball": "想和你再玩一次球！"}[preference]
        return "我就在这儿陪你。" if not self.window.sm.roaming else "今天也想和你玩！"

    def present(self):
        if (self.window.sm.current == "walk" and not self.window.ball.isVisible()
                and getattr(self.window, "_home_x", None) is None and hasattr(self.window.sm, "force")):
            self.window.sm.force(self.window.pack.default_state)
        self.more.setChecked(False)
        rect = self.window.frameGeometry()
        screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
        self.setFixedWidth(min(388, screen.availableGeometry().width()))
        self.refresh()
        self.at_anchor(rect, self.size())
        self.show()
        self.activateWindow()
        QTimer.singleShot(0, self._realign)
        self.raise_()
        self.timer.start(1000)

    def _realign(self):
        if self.isVisible():
            self.at_anchor(self.window.frameGeometry(), self.size())

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            # 气泡退出和工具窗激活可能在同一事件循环交错。
            QTimer.singleShot(0, self._dismiss_if_inactive)
        super().changeEvent(e)

    def _dismiss_if_inactive(self):
        if not self.isActiveWindow():
            self.hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            if self.more.isChecked():
                self.more.setChecked(False)
                self.more.setFocus()
            else:
                self.hide()
        else:
            super().keyPressEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 21, 21)
        p.setClipPath(clip)
        p.fillRect(self.rect(), QColor("#fffcf6"))
        sky = QLinearGradient(0, 0, self.width(), 152)
        sky.setColorAt(0, QColor("#ffe1b9"))
        sky.setColorAt(1, QColor("#fff5de"))
        p.fillRect(0, 0, self.width(), 152, sky)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#fff3d9"))
        p.drawEllipse(QPointF(73, 79), 60, 60)
        p.setBrush(QColor("#eac59a"))
        p.drawEllipse(QPointF(73, 137), 46, 6)
        for x, y, r in [(23, 36, 6), (116, 19, 4), (127, 47, 3)]:
            star = QPainterPath(QPointF(x, y-r))
            for dx, dy in [(r, 0), (0, r), (-r, 0), (0, -r)]:
                star.quadTo(x, y, x+dx, y+dy)
            p.fillPath(star, QColor("#ba743a"))
        draw_sprite(p, self.hero, 6, 7, 134, 132)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        life = self.life
        name_width = self.width()-186-(78 if self.supplies else 0)
        font = QFont()
        font.setPixelSize(23)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        name = p.fontMetrics().elidedText(self.window.pack.name, Qt.TextElideMode.ElideRight, name_width)
        text(p, (142, 9, name_width, 34), name, 23, INK, True, left)
        if self.supplies:
            x = 152 + p.fontMetrics().horizontalAdvance(name)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#fffaf0"))
            p.drawRoundedRect(QRectF(x, 16, 68, 22), 11, 11)
            feeling = "安静陪伴" if "quiet" in self.buttons and self.actions["is_quiet"]() else life.feeling
            text(p, (x, 16, 68, 22), feeling, 12, "#91512e", True)
        days = f"相伴第 {life.day_count()} 天  ·  {life.stage}"
        if self.supplies:
            days += f"  ·  {life.bond}"
        if self.width() < 360:
            days = days.replace("  ·  ", "·").replace(" ", "")
        text(p, (142, 41, self.width()-148, 21), days, 12, "#795943", False, left)
        p.fillRect(18, self.height()-45, self.width()-36, 1, QColor("#efe3d3"))
        meters = [("饱食",life.hunger,"#db9340"),("心情",life.mood,"#559780"),
                  ("亲密",life.intimacy,"#d87975")]
        if "drink" in self.buttons:
            meters.insert(1, ("水分",life.hydration,"#519aba"))
        step = (self.width()-24)//len(meters)
        width = step-15
        for i,(name,value,color) in enumerate(meters):
            x = 21 + step*i
            text(p,(x,157,56,23),name,12,INK,False,left)
            text(p,(x+width-40,157,40,23),str(round(value)),13,INK,True,
                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            p.setPen(Qt.PenStyle.NoPen)
            for w,c in [(width,"#eee6da"),(value*width/100,color)]:
                p.setBrush(QColor(c))
                p.drawRoundedRect(QRectF(x,183,w,5),3,3)
