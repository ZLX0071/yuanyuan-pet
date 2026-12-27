"""A local, day-by-day view of interactions. No chat or sensor data."""
from collections import Counter
from datetime import date, timedelta
import sqlite3

from PyQt6.QtCore import Qt, QTimer, QElapsedTimer, QSize, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel,
                             QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from ..life.journal import LABELS, RETENTION, WINDOW, recent_week
from ..life.moments import album_from_snapshot, LIMIT, SCENES, scene_for
from .journal_art import icon
from .motion import greeting
from .portrait import paint_portrait

TEMPER = {
    "pet": ("爱撒娇", "我会多来蹭蹭你，等你摸摸我的头。"),
    "shake": ("握手小能手", "我会主动递爪，等你来握手。"),
    "play_ball": ("小球迷", "玩具开着、吃饱喝足时，我会多叼球来找你。"),
}
CATEGORIES = {
    "全部": tuple(LABELS), "互动": ("pet", "stroke", "shake", "play_ball"),
    "照料": ("feed", "drink", "bath", "food_refill", "water_refill"), "专注": ("focus_done",),
}
STORIES = {
    "pet": ("你摸摸我的头，我眯起眼睛。", "你的手落在我头上，暖暖的。"),
    "stroke": ("你的手在我脸颊上轻轻扫过。", "蹭蹭你的手，心里暖乎乎的。"),
    "shake": ("你伸出手，我也把爪爪交给你。", "手心碰爪心，刚刚好。"),
    "play_ball": ("我们一起玩了球，我的尾巴都摇起来了。", "小球一抛，我就想跑向你。"),
    "feed": ("你来喂我吃饭啦。", "碗里有好吃的，是你喂我的。"),
    "drink": ("你给我喂了水，咕嘟咕嘟。", "喝了一口你喂的水，真舒服。"),
    "bath": ("你帮我洗了澡，毛毛又蓬松了。", "洗完澡，我是一朵小白云。"),
    "food_refill": ("你替我添好了下一顿的粮。", "饭盆里又有你添的粮啦。"),
    "water_refill": ("你把我的小水碗添满了。", "新添的水亮晶晶的。"),
    "focus_done": ("你完成了专注，我陪你歇一会儿。", "又一起度过了一段专心的时光。"),
}
STYLE = """
QDialog, QWidget#paper { background:#fcf8ef; }
QLabel { background:transparent; color:#493b32; font-size:13px; }
QLabel#title { font-size:23px; font-weight:700; }
QLabel#muted { color:#716457; font-size:12px; }
QLabel#day { color:#31594d; font-size:13px; font-weight:600; }
QLabel#story { font-size:15px; font-weight:600; }
QFrame#hero { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #25494b,stop:1 #426d5e); border-radius:17px; }
QFrame#hero QLabel { color:#eef9eb; }
QFrame#hero QLabel#name { color:#ffe0a2; font-size:18px; font-weight:650; }
QFrame#card { background:#fffefa; border:1px solid #ede3d5; border-radius:15px; }
QLabel#expiry { color:#914521; font-size:12px; }
QLabel#section { color:#31594d; font-size:14px; font-weight:600; padding-top:3px; }
QPushButton#saved { background:#faeac6; color:#774816; }
QPushButton#saved:hover { background:#f5db9d; }
QToolButton { background:#f1f5e9; border:2px solid transparent; border-radius:10px; color:#31594d; font-size:12px; }
QToolButton:hover { background:#e1edd6; }
QToolButton:focus { border:2px solid #ce9550; }
QToolButton:disabled { background:#f8f6f1; color:#867c6f; }
QFrame#confirm { background:#f8e6d9; border-radius:11px; }
QPushButton { background:#f1ebdf; color:#574539; border-radius:9px; font-size:13px; padding:7px 12px; }
QPushButton:hover { background:#e6ddca; }
QPushButton:checked, QPushButton#primary { background:#305d50; color:white; }
QPushButton#link { color:#796856; background:transparent; padding:6px 8px; font-size:12px; }
QPushButton#link:hover { background:#f8e6da; color:#893e30; }
QPushButton#danger { background:#944936; color:white; }
QPushButton:disabled { color:#958d80; }
QPushButton:focus { border:2px solid #ce9550; padding:5px 10px; }
QScrollArea { background:transparent; border:0; }
QScrollBar:vertical { background:transparent; width:9px; }
QScrollBar::handle:vertical { background:#c9c2b3; border-radius:4px; min-height:30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""


def label(text, style="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, style=""):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setAutoDefault(False)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


def picture(kind, size):
    widget = QLabel()
    widget.setPixmap(icon(kind, size))
    widget.setFixedSize(size, size)
    return widget


def day_icon(kind):
    if kind == "focus_done":
        return "focus"
    if kind == "stroke":
        return "pet"
    return kind if kind in TEMPER else "care"


def expiry_hint(day, today, pinned, enabled):
    left = RETENTION - (today - day).days
    if left <= 0:
        return "原日记已过期，只留日期和小事类型。"
    if left > 7:
        return ""
    when = "明天" if left == 1 else f"{left} 天后"
    action = "珍藏仍保留。" if pinned else ("点「珍藏」可留下。" if enabled else "")
    return f"日记{when}到期。" + action


def habit(journal):
    if not journal.enabled:
        return "记忆已暂停", "旧日记仍可查看。暂停期间不记录，也不按偏好发出邀请。"
    favorite = journal.preference
    if not favorite:
        return "还在认识你", "最近 14 天里，多陪我摸摸、握手或玩球。跨天积累后，我会慢慢养成习惯。"
    start = (date.today()-timedelta(days=WINDOW-1)).isoformat()
    kinds = ("pet", "stroke") if favorite == "pet" else (favorite,)
    days = sum(any(row.get(k) for k in kinds) for d, row in journal.days.items() if d >= start)
    name, reaction = TEMPER[favorite]
    action = {"pet": "你摸了摸我", "shake": "我们握了手", "play_ball": "我们一起玩了球"}[favorite]
    return name, f"近 14 天里，有 {days} 天{action}。{reaction}"


SIGNATURES = {
    "pet": ("温柔黏人", "摸摸", "歪着头，眯起眼睛蹭一蹭。"),
    "play_ball": ("活泼好动", "玩球", "低下前爪，翘起尾巴邀你玩。"),
    "shake": ("乖巧亲人", "握手", "把小爪子举久一点，等你来握。"),
}


class JournalDialog(QDialog):
    privacy_changed = pyqtSignal()

    def __init__(self, life, machine=None):
        super().__init__()
        self.life = life
        self.machine = machine
        self.preview_clock = QElapsedTimer()
        self.preview_timer = QTimer(self)
        self.preview_timer.timeout.connect(self.render_greeting)
        self.preview = None
        self.setWindowTitle("缘缘的陪伴日记")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(396, 410)
        screen = self.screen().availableGeometry()
        self.resize(min(564, screen.width()-32), min(703, screen.height()-70))
        self.pending = None
        self.filter = "全部"
        self.cards = {}
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 15)
        box.setSpacing(11)
        top = QHBoxLayout()
        top.addWidget(picture("book", 38))
        top.addWidget(label("陪伴日记", "title"))
        top.addStretch()
        self.toggle = button("", self.toggle_memory)
        top.addWidget(self.toggle)
        box.addLayout(top)

        self.hero = QFrame()
        self.hero.setObjectName("hero")
        row = QHBoxLayout(self.hero)
        row.setContentsMargins(15, 13, 17, 13)
        row.setSpacing(13)
        self.avatar = picture("book", 60)
        row.addWidget(self.avatar)
        intro = QVBoxLayout()
        intro.setSpacing(5)
        self.name = label("", "name")
        self.description = label("", wrap=True)
        intro.addWidget(self.name)
        intro.addWidget(self.description)
        row.addLayout(intro, 1)
        box.addWidget(self.hero)

        filters = QHBoxLayout()
        filters.setSpacing(5)
        self.filters = {}
        group = QButtonGroup(self)
        for title in (*CATEGORIES, "纪念册"):
            tab = button(title, lambda _, key=title: self.select(key))
            tab.setCheckable(True)
            group.addButton(tab)
            filters.addWidget(tab)
            self.filters[title] = tab
        self.filters[self.filter].setChecked(True)
        filters.addStretch()
        self.count = label("", "muted")
        filters.addWidget(self.count)
        box.addLayout(filters)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.scroll, 1)
        self.confirm = QFrame()
        self.confirm.setObjectName("confirm")
        row = QHBoxLayout(self.confirm)
        self.question = label("", wrap=True)
        self.cancel = button("取消", self.cancel_delete)
        self.remove = button("删除", self.delete, "danger")
        row.addWidget(self.question, 1)
        row.addWidget(self.cancel)
        row.addWidget(self.remove)
        self.confirm.hide()
        box.addWidget(self.confirm)
        self.message = label("", "day", True)
        self.message.hide()
        box.addWidget(self.message)
        self.info = label("", "muted", True)
        self.explain(False)
        box.addWidget(self.info)
        bottom = QHBoxLayout()
        self.clear = button("清空日记", lambda: self.ask(None), "link")
        self.details = button("如何记忆", self.explain)
        self.details.setCheckable(True)
        bottom.addWidget(self.clear)
        bottom.addStretch()
        bottom.addWidget(self.details)
        bottom.addWidget(button("关闭", self.reject, "primary"))
        box.addLayout(bottom)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_new)
        self.snapshot = None

    def open_page(self):
        self.refresh()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.timer.start(1000)

    def hideEvent(self, event):
        self.timer.stop()
        self.preview_timer.stop()
        self.cancel_delete()
        self.message.hide()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if self.confirm.isVisible() and event.key() == Qt.Key.Key_Escape:
            self.cancel_delete()
            return
        super().keyPressEvent(event)

    def explain(self, checked):
        if checked and self.filter == "纪念册":
            self.info.setText("回顾列出近 7 天次数最多的三类活动。精选收录近 90 天每种小事最早的一天和相伴里程碑。每天可珍藏一件。删除整日或清空时，对应珍藏也会删除，已有备份不变。")
        elif checked:
            self.info.setText("近 14 天至少跨两天互动三次才会形成偏好。轻抚也算摸摸，每类每天最多计三次，最近的分量更大。近 42 天至少 4 天有同类互动，每天共一票。稳定后影响表情和语气，近期偏好不明显时也影响来访。每天首次熟悉互动能多恢复一点低落的心情。删除后会重新判断，不改变亲密度或已有备份。")
        elif self.filter == "纪念册":
            self.info.setText("珍藏只存日期和小事类型，随本机存档备份。")
        else:
            self.info.setText("日记保留 90 天。珍藏只存日期和类型，随本机存档备份。")

    def current_snapshot(self):
        return (self.life.journal, date.today(), self.machine.manner if self.machine else None,
                self.machine.subtle_motion if self.machine else False)

    def check_new(self):
        if self.snapshot != self.current_snapshot():
            self.message.hide()
            self.refresh(keep=True)

    def select(self, title):
        self.filter = title
        self.explain(self.details.isChecked())
        self.message.hide()
        self.refresh()

    def report(self, message):
        self.message.setText(message)
        self.message.show()

    def toggle_memory(self):
        journal = self.life.journal
        try:
            journal.set_enabled(not journal.enabled)
        except (OSError, sqlite3.Error):
            self.report("设置未保存，请检查存档后重试。")
            return
        self.privacy_changed.emit()
        if journal.enabled:
            self.message.hide()
        else:
            self.report("记忆已暂停，待办的心情回访也已取消。")
        self.refresh(keep=True)

    def stale(self):
        if self.life.journal.data != self.displayed:
            self.refresh(keep=True)
            self.report("日记有变化，请看过更新后再选一次。")
            return True
        return False

    def save_moment(self, day):
        journal = self.life.journal
        if day in journal.pins:
            self.ask(day, unpin=True)
            return
        if self.stale():
            return
        try:
            if not journal.pin(day, True):
                self.report("珍藏已满，请先移除一件。" if len(journal.pins) >= LIMIT else "这篇日记已变化，请重新打开。")
                return
        except (OSError, sqlite3.Error):
            self.report("珍藏未保存，请检查存档后重试。")
            return
        self.refresh(keep=True)
        self.report("已收入纪念册，长期保留日期和小事类型。")

    def ask(self, day, unpin=False):
        if self.stale():
            return
        self.unpin = unpin
        self.confirm_snapshot = self.displayed
        self.pending = day
        what = "全部日记、珍藏、习惯和心情回访" if day is None else day + " 的整篇日记、珍藏和当天约好的心情回访"
        self.question.setText("删除" + what + "？此操作无法撤销。")
        if unpin:
            if day in self.confirm_snapshot["days"]:
                deadline = date.fromisoformat(day) + timedelta(days=RETENTION)
                suffix = f"原日记仍在，{deadline.month} 月 {deadline.day} 日到期。"
            else:
                suffix = "原日记已过期，移除后无法恢复。"
            self.question.setText(f"移除 {day} 的珍藏？{suffix}")
        self.remove.setText("移除" if unpin else "删除")
        self.message.hide()
        self.info.hide()
        self.details.setEnabled(False)
        self.confirm.show()
        self.cancel.setFocus()

    def cancel_delete(self):
        self.pending = None
        self.confirm.hide()
        self.details.setEnabled(True)
        self.info.show()

    def delete(self):
        if not self.confirm.isVisible():
            return
        journal = self.life.journal
        if journal.data != self.confirm_snapshot:
            self.refresh(keep=True)
            self.report("刚刚有新记录，请重新确认要删除的日记。")
            return
        day = self.pending
        try:
            if self.unpin:
                journal.pin(day, False)
            elif day is None:
                journal.clear()
            else:
                journal.forget(day)
        except (OSError, sqlite3.Error):
            self.report("删除未保存，日记已保留，请检查存档后重试。")
            return
        self.privacy_changed.emit()
        self.refresh(keep=True)
        self.report("已移除珍藏。" if self.unpin else
                    "日记、珍藏和习惯已清空。" if day is None else "这一天已删除，习惯已重新计算。")

    def show_day(self, day):
        self.filters["全部"].click()
        if day not in self.cards:
            self.report("这一天的日记已经移除。")
            return
        card = self.cards[day].parentWidget()
        card.setStyleSheet("QFrame#card { background:#fff6df; border:1px solid #d3ae68; }")
        self.scroll.verticalScrollBar().setValue(card.y())

    def add_week(self, cards, week):
        totals = Counter()
        for row in week.values():
            totals.update(row)
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 11, 12, 12)
        layout.setSpacing(6)
        title = QHBoxLayout()
        active = sum(bool(row) for row in week.values())
        title.addWidget(label(f"近 7 天  ·  {active} 天有记录", "story"))
        title.addStretch()
        if active:
            title.addWidget(label("点图案看当天", "muted"))
        layout.addLayout(title)
        if totals:
            summary = "  ·  ".join(f"{LABELS[k]} {n} 次" for k, n in totals.most_common(3))
        else:
            summary = "这几天还没有新日记。"
        layout.addWidget(label(summary, "muted", True))
        strip = QHBoxLayout()
        strip.setSpacing(5)
        layout.addLayout(strip)
        newest = next(reversed(week))
        for day, counts in week.items():
            stamp = date.fromisoformat(day)
            tile = QToolButton()
            tile.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            tile.setFixedHeight(57)
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIconSize(QSize(27, 27))
            tile.setText("今天" if day == newest else "周" + "一二三四五六日"[stamp.weekday()])
            tile.setEnabled(bool(counts))
            if counts:
                tile.setIcon(QIcon(icon(day_icon(max(counts, key=counts.get)), 27)))
                tile.setCursor(Qt.CursorShape.PointingHandCursor)
                tile.clicked.connect(lambda _, d=day: self.show_day(d))
                note = "，".join(f"{LABELS[k]} {n} 次" for k, n in counts.items())
            else:
                note = "没有记录"
            tile.setToolTip(f"{day}  {note}")
            tile.setAccessibleName(tile.toolTip())
            strip.addWidget(tile, 1)
            self.week_buttons[day] = tile
        cards.addWidget(card)

    def add_manner(self, cards):
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(8, 10, 14, 10)
        self.portrait = QLabel()
        self.portrait.setFixedSize(108, 86)
        self.portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.portrait.setAccessibleName("缘缘的招呼预览")
        row.addWidget(self.portrait)
        content = QVBoxLayout()
        row.addLayout(content, 1)
        manner = self.machine.manner
        title = "和你学会的招呼"
        detail = "一起摸摸、玩球或握手。多相处几天，我会慢慢有自己的表情。"
        if manner.style:
            name, action, response = SIGNATURES[manner.style]
            title = name + ("  ·  熟悉的招呼" if manner.established else "  ·  初露习惯")
            detail = f"近 42 天里，有 {manner.days} 天一起{action}。" + (
                response if manner.established else "我的小表情开始变了。")
        content.addWidget(label(title, "story", True))
        content.addWidget(label(detail, "muted", True))
        self.preview = button("看看招呼", self.toggle_preview)
        content.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignLeft)
        cards.addWidget(card)
        self.render_greeting()

    def toggle_preview(self):
        if self.preview_timer.isActive():
            self.preview_timer.stop()
        else:
            self.preview_clock.start()
            self.preview_timer.start(40)
        self.render_greeting()

    def render_greeting(self):
        # Read current dressed frames without touching the desktop state machine.
        sm = self.machine
        manner = sm.manner
        state, index, elapsed = "idle", 0, 0
        if self.preview_timer.isActive():
            elapsed = self.preview_clock.elapsed()
            ms = elapsed
            for pose, i, duration in greeting(manner, sm.pixmaps):
                if ms < duration:
                    state, index = pose, i
                    break
                ms -= duration
            else:
                self.preview_timer.stop()
        self.preview.setText("停止预览" if self.preview_timer.isActive() else "看看招呼")
        pm = sm.pixmaps[state][index]
        if state in ("idle", "pet") and sm.subtle_motion:
            frame = QPixmap(pm.size())
            frame.setDevicePixelRatio(pm.devicePixelRatio())
            frame.fill(Qt.GlobalColor.transparent)
            p = QPainter(frame)
            size = pm.deviceIndependentSize()
            p.translate(size.width()/2, size.height())
            try:
                if paint_portrait(p, pm, state, index, elapsed/1000,
                                  expression="curious" if self.preview_timer.isActive() else "",
                                  style=manner.style, strength=manner.strength):
                    pm = frame
            finally:
                p.end()
        ratio = self.devicePixelRatioF()
        image = pm.scaled(round(108*ratio), round(86*ratio), Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
        image.setDevicePixelRatio(ratio)
        self.portrait.setPixmap(image)

    def refresh(self, keep=False):
        self.preview_timer.stop()
        self.preview = None
        self.cancel_delete()
        journal = self.life.journal
        today = date.today()
        self.snapshot = self.current_snapshot()
        name, description = habit(journal)
        self.name.setText(name)
        self.description.setText(description)
        self.avatar.setPixmap(icon(journal.preference or "book", 60))
        self.toggle.setText("暂停记忆" if journal.enabled else "恢复记忆")
        paper = QWidget()
        paper.setObjectName("paper")
        cards = QVBoxLayout(paper)
        cards.setContentsMargins(0, 0, 3, 0)
        cards.setSpacing(9)
        self.cards = {}
        data = journal.data
        self.displayed = data
        self.week_buttons = {}
        days, replies = data['days'], data['replies']
        self.pin_buttons = {}
        pins = data.get("pins", {})
        self.clear.setEnabled(bool(days or pins))
        book = self.filter == "纪念册"
        moments = album_from_snapshot(data) if book else {}
        if book:
            self.name.setText(f"自动精选 {len(moments)-len(pins)}  ·  珍藏 {len(pins)}/{LIMIT}" if journal.enabled else "记忆已暂停")
            self.description.setText("精选随近 90 天的日记更新。珍藏会保留到你移除它或删除对应日记时。" if journal.enabled else "仍可翻看旧记录和移除珍藏。恢复记忆后才会显示近 7 天回顾。")
            self.avatar.setPixmap(icon("book", 60))
            if journal.enabled and moments:
                self.add_week(cards, recent_week(data, today))
        if (self.machine and not (self.machine.focus and self.machine.focus.on)
                and self.filter == "全部" and journal.enabled
                and self.machine.subtle_motion and "greet" in self.machine.gestures):
            self.add_manner(cards)
        variants = {}
        order = (sorted(pins, reverse=True) + sorted(moments.keys() - pins.keys(), reverse=True)
                 if book else sorted(days, reverse=True))
        shown_groups = set()
        for day in order:
            stamp = date.fromisoformat(day)
            if book:
                section = "长期珍藏" if day in pins else "自动精选"
                if section not in shown_groups:
                    cards.addWidget(label(section, "section"))
                    shown_groups.add(section)
                scene, milestone = moments[day]
                kind, title, story = SCENES[scene]
            else:
                counts = {k: days[day][k] for k in CATEGORIES[self.filter] if k in days[day]}
                if not counts:
                    continue
                major = max(counts, key=counts.get)
                kind = day_icon(major)
            card = QFrame()
            card.setObjectName("card")
            row = QHBoxLayout(card)
            row.setContentsMargins(13, 11, 10, 12)
            row.setSpacing(12)
            row.addWidget(picture(kind, 40))
            body = QVBoxLayout()
            body.setSpacing(5)
            heading = QHBoxLayout()
            weekday = "一二三四五六日"[stamp.weekday()]
            tag = "今天" if stamp == today else "昨天" if (today-stamp).days == 1 else "周"+weekday
            heading.addWidget(label(day if book else f"{tag}   {stamp.month} 月 {stamp.day} 日", "day"))
            heading.addStretch()
            if (book or self.filter == "全部") and (journal.enabled or day in pins):
                pin = button("★ 已珍藏" if day in pins else "珍藏", lambda _, d=day: self.save_moment(d),
                             "saved" if day in pins else "")
                moment = (pins.get(day) or data.get("growth", {}).get(day)
                          or scene_for(days[day], day in replies))
                caption = SCENES[moment][1]
                pin.setToolTip(f"移除珍藏「{caption}」" if day in pins else f"长期珍藏「{caption}」，只存日期和类型")
                pin.setAccessibleName(pin.toolTip()+" "+day)
                heading.addWidget(pin)
                self.pin_buttons[day] = pin
            if book:
                self.cards[day] = card
            else:
                forget = button("删除", lambda _, d=day: self.ask(d), "link")
                forget.setAccessibleName("删除整篇日记 "+day)
                heading.addWidget(forget)
                self.cards[day] = forget
            body.addLayout(heading)
            if book:
                body.addWidget(label(title + ("  ·  " + milestone if milestone else ""), "story", True))
                body.addWidget(label(story, wrap=True))
            else:
                variant = variants.get(major, stamp.toordinal() % 2)
                story = STORIES[major][variant]
                variants[major] = 1 - variant
                body.addWidget(label(story, "story", True))
                summary = [f"{LABELS[k]} {n} 次" for k, n in counts.items()]
                if replies.get(day) and self.filter in ("全部", "互动"):
                    summary.append(f"其中回应邀请 {replies[day]} 次")
                body.addWidget(label("  ·  ".join(summary), "muted", True))
            if book or self.filter == "全部":
                hint = expiry_hint(stamp, today, day in pins, journal.enabled)
                if hint:
                    body.addWidget(label(hint, "muted" if day in pins else "expiry", True))
            row.addLayout(body, 1)
            cards.addWidget(card)
        self.count.setText(f"{len(self.cards)} 件" if book else f"{len(self.cards)} 天")
        if not self.cards:
            cards.addStretch()
            empty = label("还没有这类记录" if days else "和缘缘的第一篇日记", "story")
            hint = ("试试其他分类吧。" if days else "摸摸头、握握手，或陪缘缘玩一次球。"
                    if journal.enabled else "恢复记忆后，新的互动会记在这里。")
            for item in (picture("book", 60), empty, label(hint, "muted", True)):
                cards.addWidget(item, 0, Qt.AlignmentFlag.AlignCenter)
        cards.addStretch()
        position = self.scroll.verticalScrollBar().value() if keep else 0
        self.scroll.setWidget(paper)
        self.scroll.verticalScrollBar().setValue(position)
