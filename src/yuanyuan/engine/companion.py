"""紧贴宠物的小面板。界面只读养成状态，所有动作走主窗口的同一组回调。"""
from __future__ import annotations

import math
import time
from PyQt6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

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
        self.setFixedSize(62, 82)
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
        p.setBrush(QColor("#f0ede8" if self.remaining else self.color).darker(108 if active else 100))
        p.drawRoundedRect(self.rect(), 13, 13)
        if self.remaining:
            p.setOpacity(.55)
            draw_sprite(p, self.pm, 4, 4, 54, 37)
            p.setOpacity(1.)
            text(p, (0, 41, 62, 18), self.text(), 12, "#6a5c52", True)
            text(p, (0, 58, 62, 18), cooldown_text(self.remaining), 11, "#6a5c52")
        else:
            draw_sprite(p, self.pm, 4, 7-self.lift, 54, 48)
            text(p, (0, 55, 62, 22), self.text(), 12, bold=True)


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
        self.hero = sprite(window.pack, 'idle')
        self.buttons = {}
        self._feedback_until = 0.0
        self.supplies = {}
        self.setFixedSize(376, 518 if "workshop" in actions else 478 if "corner" in actions else 434)
        self.setStyleSheet("""
            QPushButton {background:#f4eee6; color:#503e36; border:0; border-radius:10px;
                         font-size:13px; font-weight:500; padding:0 5px;}
            QPushButton:hover, QPushButton:focus {background:#ebdfcf;}
            QPushButton:pressed {background:#e2cdb7;}
            QPushButton#toggle_focus, QPushButton#pause_focus {background:#365950; color:white;}
            QPushButton#toggle_focus:hover, QPushButton#pause_focus:hover {background:#467467;}
            QPushButton[link="true"] {background:transparent; font-size:12px;}
            QPushButton[link="true"]:hover, QPushButton[link="true"]:focus {background:#efe8de;}
            QPushButton#roam:checked {background:#dcece2; color:#275246;}
            QPushButton[sizeChoice="true"] {background:transparent; font-size:12px;}
            QPushButton[sizeChoice="true"]:hover, QPushButton[sizeChoice="true"]:focus {background:#efe8de;}
            QPushButton[sizeChoice="true"]:checked {background:#dcece2; color:#275246; font-weight:600;}
        """)
        dismiss = QPushButton("×", self)
        dismiss.setAccessibleName("关闭面板")
        dismiss.setGeometry(340, 9, 26, 26)
        dismiss.setCursor(Qt.CursorShape.PointingHandCursor)
        dismiss.setStyleSheet("QPushButton {color:white; background:rgba(255,255,255,30); "
                              "border-radius:13px; font-size:17px;} "
                              "QPushButton:hover {background:rgba(255,255,255,65);}")
        dismiss.clicked.connect(self.hide)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 181, 17, 11)
        layout.setSpacing(10)

        def row():
            r = QHBoxLayout()
            r.setSpacing(8)
            layout.addLayout(r)
            return r

        def attach(r, key, button, height, link=False):
            self.buttons[key] = button
            button.setObjectName(key)
            button.setProperty("link", link)
            button.setFixedHeight(height)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False: self.run(key))
            r.addWidget(button, 1)

        if "corner" in actions:
            bowls = row()
            for kind in ("food", "water"):
                button = SupplyButton(kind, window.corner, self.show_feedback)
                self.supplies[kind] = button
                bowls.addWidget(button, 1)
                window.corner.stock_changed.connect(button.refresh)
        care = row()
        for key, label, state, color in CARE:
            b = CareButton(label, sprite(window.pack, state), color)
            attach(care, key, b, 82)
            if key not in (window.pack.life_interactions or {}) and key not in ("feed", "pet"):
                b.hide()
        main = row()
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
        sizes = row()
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
            choice.setProperty("sizeChoice", True)
            choice.clicked.connect(lambda _, s=scale: self.resize_pet(s))
            self.size_buttons[scale] = choice
            sizes.addWidget(choice, 1)
        tools = row()
        for key, label in [('roam','自由活动'), ('chat','聊天'), ('notes','记事'), ('settings','设置')]:
            attach(tools, key, QPushButton(label), 30, True)
        if "wardrobe" in actions:
            if "workshop" in actions:
                styles = row()
                attach(styles, "wardrobe", QPushButton("皮肤衣橱"), 30)
                attach(styles, "workshop", QPushButton("社区工坊"), 30)
            else:
                attach(tools, "wardrobe", QPushButton("衣橱"), 30, True)
        self.buttons["roam"].setCheckable(True)
        self.buttons["roam"].setVisible('walk' in window.pack.states)
        footer = row()
        if "corner" in actions:
            attach(footer, "corner", QPushButton("生活角"), 25, True)
        if "journal" in actions:
            footer.setSpacing(2)
            attach(footer, "journal", QPushButton("日记"), 25, True)
            self.buttons["journal"].setAccessibleName("陪伴日记")
            self.buttons["journal"].setToolTip("陪伴日记 · 查看习惯和管理本地记忆")
        for key, label in [('toggle_silent','暂时隐藏'), ('recent','提醒中心'), ('quit','退出桌宠')]:
            attach(footer, key, QPushButton(label), 25, True)
        self.buttons["recent"].hide()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def dress(self, outfit):
        self.hero = sprite(self.window.pack, "idle", outfit)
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
        if key == "roam":
            self.actions[key](self.buttons[key].isChecked())
            self.refresh()
            return
        self.hide()
        QTimer.singleShot(0, self.actions[key])

    def refresh(self):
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
        self.update()

    def show_feedback(self, message):
        self._feedback = message
        self._feedback_until = time.monotonic() + 6
        self.update()

    def status(self):
        if self.focus.paused:
            return "已暂停，提醒已恢复。"
        if self.focus.on:
            return f"我陪你专心到 {time.strftime('%H:%M', time.localtime(self.focus.end))}。"
        if time.monotonic() < self._feedback_until:
            return self._feedback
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
        if self.life.mood < 45:
            return "摸摸我的耳朵好不好？"
        if "journal" in self.buttons and self.window.sm.roaming:
            preference = self.life.journal.preference
            if preference:
                return {"pet": "还想再蹭蹭你的手。", "shake": "今天也来握个手吧？",
                        "play_ball": "想和你再玩一次球！"}[preference]
        return "我就在这儿陪你。" if not self.window.sm.roaming else "今天也想和你玩！"

    def present(self):
        if (self.window.sm.current == "walk" and not self.window.ball.isVisible()
                and getattr(self.window, "_home_x", None) is None and hasattr(self.window.sm, "force")):
            self.window.sm.force(self.window.pack.default_state)
        self.refresh()
        rect = self.window.frameGeometry()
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
        p.fillRect(self.rect(), QColor("#fffbf5"))
        p.save()
        p.setClipRect(0, 0, self.width(), 119, Qt.ClipOperation.IntersectClip)
        sky = QLinearGradient(0, 0, 0, 120)
        sky.setColorAt(0, QColor("#25394a"))
        sky.setColorAt(1, QColor("#608380"))
        p.fillRect(self.rect(), sky)
        p.setPen(Qt.PenStyle.NoPen)
        for x,y,r in [(194,37,2),(206,72,1),(160,22,1),(234,18,1),(329,23,2),(354,57,1),(112,46,1)]:
            p.setBrush(QColor("#ffdfa0"))
            p.drawEllipse(QPointF(x,y), r, r)
        p.setBrush(QColor("#ffdf9d"))
        p.drawEllipse(225, 33, 43, 43)
        for x,y,w,h,c in [(-72,93,342,100,"#405e58"),(149,84,360,120,"#334f4a"),
                          (80,103,360,80,"#273f3e")]:
            p.setBrush(QColor(c))
            p.drawEllipse(x,y,w,h)
        draw_sprite(p, self.hero, 225, 6, 130, 112)
        p.restore()
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        life = self.life
        text(p,(21,16,197,37),self.window.pack.name,25,"#fff7e2",True,left)
        if self.supplies:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#315860"))
            p.drawRoundedRect(QRectF(88, 23, 77, 24), 12, 12)
            text(p,(88,23,77,24),life.feeling,12,"#fff0cc",True)
        days = f"相伴第 {life.day_count()} 天  ·  {life.stage}"
        if self.supplies:
            days += f"  ·  {life.bond}"
        text(p,(22,54,222,23),days,12 if self.supplies else 13,"#eef5ec",False,left)
        text(p,(22,79,205,23),self.status(),13,"#ffda9a",False,left)
        meters = [("饱食",life.hunger,"#db9340"),("心情",life.mood,"#559780"),
                  ("亲密",life.intimacy,"#d87975")]
        if "drink" in self.buttons:
            meters.insert(1, ("水分",life.hydration,"#519aba"))
        step = 348//len(meters)
        width = step-15
        for i,(name,value,color) in enumerate(meters):
            x = 21 + step*i
            text(p,(x,130,56,23),name,12,INK,False,left)
            text(p,(x+width-40,130,40,23),str(round(value)),13,INK,True,
                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            p.setPen(Qt.PenStyle.NoPen)
            for w,c in [(width,"#eee6da"),(value*width/100,color)]:
                p.setBrush(QColor(c))
                p.drawRoundedRect(QRectF(x,157,w,6),3,3)
