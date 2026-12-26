"""提醒中心：处理状态与系统横幅分开，关闭窗口不清空待办。"""
import datetime as dt
import sqlite3

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QLineEdit, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                             QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from yuanyuan.sense import recurrence
from .repeat_dialog import RepeatDialog
from .schedule_dialog import ScheduleDialog
from .theme import STYLE
from .work_calendar_dialog import WorkCalendarDialog


CATEGORIES = {"note": "记事", "calendar": "日程", "focus": "专注", "water": "喝水", "rest": "久坐", "repeat": "重复"}
PAGE_SIZE = 30


def button(label, action):
    b = QPushButton(label)
    b.setAutoDefault(False)
    b.clicked.connect(action)
    return b


class ReminderDialog(QDialog):
    def __init__(self, inbox, recent, on_change, now, test_notification=None, *, resend_summary=None):
        super().__init__()
        self.inbox, self.recent, self.on_change, self.now = inbox, recent, on_change, now
        self.selected = set()
        self.previous = None
        self.last_records = None
        self.page = 0
        self.matches = []
        self.checks = {}
        self.setWindowTitle("缘缘 · 提醒中心")
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE + """
            #sheet QWidget#paper {background:#fffdfa; border-radius:12px;}
            #sheet QWidget#paper[chosen="true"] {background:#e5f2eb;}
            #sheet QComboBox {background:#fffdfa; padding:6px 10px; min-width:90px;}
            #sheet QPushButton#undo {background:#f0e3cf; color:#664622; font-weight:600;}
            #sheet QPushButton#batch:enabled {background:#366859; color:white;}
            #sheet QLabel#meta {color:#366859; font-size:12px; font-weight:600;}
            #sheet QLabel#hint {color:#765f51; font-size:13px;}
            #sheet QLabel#title {font-size:16px; font-weight:500;}
            #sheet QTabBar::tab {padding:8px 8px; margin-right:3px;}
            #sheet QScrollBar:vertical {background:transparent; width:8px; margin:0;}
            #sheet QScrollBar::handle:vertical {background:#cfbfae; border-radius:4px; min-height:24px;}
            #sheet QScrollBar::add-line:vertical, #sheet QScrollBar::sub-line:vertical {height:0;}
            #sheet QScrollBar::add-page:vertical, #sheet QScrollBar::sub-page:vertical {background:transparent;}
            #sheet QScrollArea > QWidget > QWidget {background:transparent;}
        """)
        self.resize(690, 620)
        self.setMinimumWidth(625)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        head = QLabel("提醒中心")
        head.setObjectName("heading")
        head.setMinimumHeight(36)
        title = QHBoxLayout()
        title.addWidget(head, 1)
        self.add_repeat = button("＋ 重复提醒", lambda: self.repeat_action("新增"))
        title.addWidget(self.add_repeat)
        title.addWidget(button("工作日历", self.manage_work))
        title.addWidget(button("历史与隐私", self.manage))
        self.undo_button = button("撤销", self.undo)
        self.undo_button.setObjectName("undo")
        title.addWidget(self.undo_button)
        layout.addLayout(title)
        self.coverage = button("", lambda: self.manage_work(preview=True))
        self.coverage.setObjectName("undo")
        layout.addWidget(self.coverage)
        self.filters = QWidget()
        find = QHBoxLayout(self.filters)
        find.setContentsMargins(0, 0, 0, 0)
        self.category = QComboBox()
        self.category.setAccessibleName("按类别筛选")
        self.category.addItem("全部类别", "")
        for key, label in CATEGORIES.items():
            self.category.addItem(label, key)
        self.search = QLineEdit()
        self.search.setAccessibleName("搜索提醒")
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("搜索内容、日期或时间")
        find.addWidget(self.category)
        find.addWidget(self.search, 1)
        find.addWidget(button("重置", self.reset_filters))
        layout.addWidget(self.filters)
        self.tabs = QTabWidget()
        self.lists = []
        for name in ("待处理", "已延后", "已完成"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            self.tabs.addTab(scroll, name)
            self.lists.append(scroll)
        history = QWidget()
        history_layout = QVBoxLayout(history)
        history_layout.addWidget(QLabel("仅保留本次运行的最近 10 条通知，退出后清空。"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("还没有发出的提醒。")
        history_layout.addWidget(self.log)
        self.tabs.addTab(history, "最近提醒")
        repeats = QScrollArea()
        repeats.setWidgetResizable(True)
        self.tabs.addTab(repeats, "重复")
        agenda = QScrollArea()
        agenda.setWidgetResizable(True)
        self.tabs.addTab(agenda, "接下来")
        self.lists.extend([None, repeats, agenda])
        self.agenda = []
        layout.addWidget(self.tabs)
        self.toolbar = QWidget()
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(2, 0, 0, 0)
        self.select_page = QCheckBox("全选本页")
        self.select_page.clicked.connect(self.toggle_page)
        bar.addWidget(self.select_page)
        self.select_all = button("选中全部", self.toggle_all)
        bar.addWidget(self.select_all)
        self.count = QLabel()
        bar.addWidget(self.count, 1)
        self.delay = button("延后 10 分钟", lambda: self.apply(self.selected, True))
        self.done = button("完成所选", lambda: self.apply(self.selected, False))
        self.done.setObjectName("batch")
        self.plan = button("批量改期…", lambda: self.schedule(self.selected))
        bar.addWidget(self.delay)
        bar.addWidget(self.plan)
        bar.addWidget(self.done)
        layout.addWidget(self.toolbar)
        self.pager = QWidget()
        pages = QHBoxLayout(self.pager)
        pages.setContentsMargins(0, 0, 0, 0)
        self.back = button("上一页", lambda: self.turn(-1))
        self.page_info = QLabel()
        self.forward = button("下一页", lambda: self.turn(1))
        pages.addStretch()
        pages.addWidget(self.back)
        pages.addWidget(self.page_info)
        pages.addWidget(self.forward)
        pages.addStretch()
        layout.addWidget(self.pager)
        foot = QHBoxLayout()
        self.hint = QLabel("待处理项会保留。切换筛选或翻页会清空勾选。")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        foot.addWidget(self.hint, 1)
        self.resend = None
        if resend_summary:
            self.resend = QPushButton("重发摘要")
            self.resend.setAutoDefault(False)
            self.resend.setToolTip("只发待处理总数，不显示内容，也不会更改提醒状态。")
            self.resend.clicked.connect(lambda: self.hint.setText(resend_summary()))
            foot.addWidget(self.resend)
        if test_notification:
            test = QPushButton("测试通知")
            test.setAutoDefault(False)
            test.clicked.connect(lambda: self.hint.setText(test_notification()))
            foot.addWidget(test)
        notes = QPushButton("我的记事")
        notes.setAutoDefault(False)
        notes.clicked.connect(self.accept)
        foot.addWidget(notes)
        layout.addLayout(foot)
        self.search.textChanged.connect(self.filter_changed)
        self.category.currentIndexChanged.connect(self.filter_changed)
        self.tabs.currentChanged.connect(self.filter_changed)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self.focus_search)
        QShortcut(QKeySequence.StandardKey.Undo, self, activated=self.undo)
        self.refresh()
        if self.previous and all(r[4] for r in self.previous):
            self.tabs.setCurrentIndex(1 if any(self.is_delayed(r) for r in self.previous) else 4)
        elif not self.previous and self.agenda:
            self.tabs.setCurrentIndex(5)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start(1000)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def focus_search(self):
        if self.tabs.currentIndex() == 3:
            self.tabs.setCurrentIndex(0)
        self.search.setFocus()
        self.search.selectAll()

    def reset_filters(self):
        self.search.clear()
        self.category.setCurrentIndex(0)

    def is_delayed(self, row):
        return row[4] and (row[1] != "repeat" or self.inbox.items[row[0]]["slot"] != row[3])

    def filter_changed(self):
        if self.tabs.currentIndex() == 5:
            self.hint.setText("按时间排列定时记事、重复计划的下一次和已延后事项。")
        elif self.tabs.currentIndex() == 4:
            self.hint.setText("改期和跳过只影响本次。编辑会重新安排整个周期。")
        elif self.tabs.currentIndex() == 2:
            scope = "本机保存" if self.inbox.keep_history else "仅本次运行"
            self.hint.setText(f"{scope}最近 30 批。未定时记事恢复到「我的记事」。")
        else:
            self.hint.setText("切换筛选或翻页会清空勾选。")
        self.page = 0
        self.selected.clear()
        self.refresh(reset=True)

    def turn(self, delta):
        self.selected.clear()
        self.page += delta
        self.refresh(reset=True)

    def toggle_page(self, state):
        self.selected = set(self.checks) if state else set()
        self.sync_checks()

    def toggle_all(self):
        self.selected = set() if len(self.selected) == len(self.matches) else {r[0] for r in self.matches}
        self.sync_checks()

    def sync_checks(self):
        for key, check in self.checks.items():
            check.setChecked(key in self.selected)
        self.update_selection()

    def choose(self, key, chosen):
        if chosen:
            self.selected.add(key)
        else:
            self.selected.discard(key)
        self.update_selection()

    def update_selection(self):
        n = len(self.selected)
        self.count.setText(f"已选 {n} / {len(self.matches)}" if n else f"共 {len(self.matches)} 条")
        self.select_page.setEnabled(bool(self.checks))
        self.select_page.setChecked(bool(self.checks) and self.selected.issuperset(self.checks))
        self.select_all.setVisible(len(self.matches) > PAGE_SIZE)
        self.select_all.setText("取消全选" if n == len(self.matches) else f"全选 {len(self.matches)} 条")
        self.delay.setEnabled(bool(n))
        self.done.setEnabled(bool(n))
        archive = self.tabs.currentIndex() == 2
        self.plan.setVisible(not archive)
        self.plan.setEnabled(bool(n))
        self.delay.setText("清除所选" if archive else "延后 10 分钟")
        verb = "恢复" if archive else "完成"
        self.done.setText(f"{verb} {n} 条" if n else verb + "所选")
        for key, check in self.checks.items():
            card = check.parentWidget()
            chosen = key in self.selected
            if card.property("chosen") != chosen:
                card.setProperty("chosen", chosen)
                card.style().unpolish(card)
                card.style().polish(card)
                card.update()

    def refresh(self, reset=False):
        content = "\n\n".join(self.recent)
        if self.log.toPlainText() != content:
            self.log.setPlainText(content)
        rows = self.inbox.rows()
        if self.resend is not None:
            self.resend.setEnabled(any(not row[4] for row in rows))
        missing = self.inbox.missing_work_year(dt.datetime.fromtimestamp(self.now()).date())
        updates = self.inbox.updates.visible(self.inbox.work, self.now())
        self.coverage.setVisible(bool(missing or updates))
        if updates:
            self.coverage.setText("、".join(updates) + " 年工作日历有更新  ·  查看变更预览")
        elif missing:
            self.coverage.setText(f"{missing} 年工作日历尚未收录，暂按周一至周五提醒  ·  查看更新")
        index = self.tabs.currentIndex()
        records = self.inbox.records
        agenda = self.inbox.upcoming()
        stamp = int(self.now() // 60) if index == 5 else None
        if (not reset and self.previous == rows and self.last_records is records
                and self.agenda == agenda and self.agenda_stamp == stamp):
            return
        self.agenda, self.agenda_stamp = agenda, stamp
        self.last_records = records
        old = {row[0]: row for row in self.matches}
        self.previous = rows
        history = self.inbox.history
        self.undo_button.setVisible(bool(history))
        if history:
            change = history[-1]
            verb = change.action or ("改期" if change.later else "完成")
            caption = "撤销日历更新" if verb == "日历" else f"撤销{verb}"
            if verb != "日历" and not verb.endswith("记事"):
                caption += f" · {len(change.before)} 条"
            self.undo_button.setText(caption)
        scope = "退出后保留" if self.inbox.keep_history else "仅本次运行"
        self.undo_button.setToolTip(f"可逐次撤销最近 10 次提醒操作，{scope}")
        total = sum(len(r.before) for r in records if not r.later)
        self.tabs.setTabText(2, f"已完成  {total}")
        self.filters.setVisible(index != 3)
        self.toolbar.setVisible(index < 3)
        self.pager.hide()
        groups = {0: [r for r in rows if not r[4]], 1: [r for r in rows if self.is_delayed(r)],
                  4: [r for r in rows if r[1] == "repeat"], 5: agenda}
        for i, name in ((0, "待处理"), (1, "已延后"), (4, "重复"), (5, "接下来")):
            self.tabs.setTabText(i, f"{name}  {len(groups[i])}")
        if index == 3:
            return
        kind = self.category.currentData()
        words = self.search.text().casefold().split()
        self.matches = []
        for row in (self.inbox.completed() if index == 2 else groups[index]):
            if kind and row[1] != kind:
                continue
            if words:
                date = dt.datetime.fromtimestamp(row[3])
                content = f"{row[2]} {CATEGORIES[row[1]]} {date:%Y-%m-%d %H:%M %m月%d日}".casefold()
                if not all(w in content for w in words):
                    continue
            self.matches.append(row)
        self.selected.intersection_update(r[0] for r in self.matches if old.get(r[0]) == r)
        pages = max(1, (len(self.matches) + PAGE_SIZE - 1) // PAGE_SIZE)
        self.page = min(max(0, self.page), pages - 1)
        self.pager.setVisible(pages > 1)
        self.page_info.setText(f"第 {self.page + 1} / {pages} 页")
        self.back.setEnabled(self.page > 0)
        self.forward.setEnabled(self.page + 1 < pages)
        scroll = self.lists[index]
        offset = 0 if reset else scroll.verticalScrollBar().value()
        previous = scroll.takeWidget()
        if previous:
            previous.deleteLater()
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 8, 4, 4)
        layout.setSpacing(8)
        self.checks = {}
        if not self.matches:
            empty = "没有延后的提醒" if index else "都处理好啦，歇一会儿吧。"
            if index == 5:
                empty = "暂无排期。到「我的记事」设置时间，或添加重复提醒。"
            if index == 4:
                empty = "点上方「＋ 重复提醒」，安排每天或每周的事项。"
            if index == 2:
                empty = "在提醒中心完成的事项会显示在这里。"
            label = QLabel("没有匹配的提醒，试试重置筛选。" if kind or words else empty)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label, 1)
        for row in self.matches[self.page * PAGE_SIZE:(self.page + 1) * PAGE_SIZE]:
            layout.addWidget(self.card(*row))
        if self.matches:
            layout.addStretch()
        scroll.setWidget(body)
        scroll.verticalScrollBar().setValue(offset)
        self.sync_checks()

    def card(self, key, kind, title, at, later):
        card = QWidget()
        card.setObjectName("paper")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 12, 12, 12)
        check = QCheckBox()
        check.setAccessibleName("选择 " + title)
        self.checks[key] = check
        check.clicked.connect(lambda checked: self.choose(key, checked))
        row.addWidget(check)
        check.setVisible(self.tabs.currentIndex() not in (4, 5))
        details = QVBoxLayout()
        category = CATEGORIES[kind]
        when = dt.datetime.fromtimestamp(at)
        meta = QLabel(f"{category}    ·    {when:%m月%d日 %H:%M}" + (" 再提醒" if later else ""))
        archive = self.tabs.currentIndex() == 2
        if later and when.year != dt.datetime.fromtimestamp(self.now()).year:
            meta.setText(f"{category}    ·    {when:%Y年%m月%d日 %H:%M} 再提醒")
        if archive:
            meta.setText(f"{category}    ·    {when:%Y年%m月%d日 %H:%M} 完成")
        if kind == "repeat" and not archive:
            item = self.inbox.items[key]
            state = "待处理" if not later else "本次改期" if at != item["slot"] else "下次"
            date = when.strftime("%Y/%m/%d" if when.year != dt.datetime.fromtimestamp(self.now()).year else "%m月%d日")
            tag = recurrence.date_label(item["rule"], when.date(), self.inbox.work) if at == item["slot"] else ""
            suffix = f" · {tag}" if tag and tag != "工作日" else ""
            meta.setText(f"{recurrence.describe(item['rule'])}{suffix}\n{state}  {date} {when:%H:%M}")
            meta.setWordWrap(True)
        agenda = self.tabs.currentIndex() == 5
        if agenda:
            now = self.now()
            gap = (when.date() - dt.date.fromtimestamp(now)).days
            day = {0: "今天", 1: "明天"}.get(gap, when.strftime("%Y-%m-%d"))
            state = "已到点 · 等待通知" if at <= now else f"{day} {when:%H:%M}"
            detail = recurrence.describe(self.inbox.items[key]["rule"]) if kind == "repeat" else category
            meta.setText(f"{state}    ·    {detail}")
        meta.setObjectName("meta")
        details.addWidget(meta)
        text = QLabel(title)
        text.setObjectName("title")
        text.setTextFormat(Qt.TextFormat.PlainText)
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setMinimumHeight(text.heightForWidth(235))
        details.addWidget(text)
        row.addLayout(details, 1)
        if agenda:
            plan = QPushButton("本次改期" if kind == "repeat" else "改期…")
            plan.setAutoDefault(False)
            plan.setAccessibleName(f"改期，{title}")
            plan.clicked.connect(lambda: self.schedule({key}))
            row.addWidget(plan)
            return card
        if kind == "repeat" and not archive:
            def add_action(caption, callback, primary=False):
                b = QPushButton(caption)
                b.setAccessibleName(f"{caption}，{title}")
                b.setAutoDefault(False)
                if primary:
                    b.setObjectName("primary")
                b.clicked.connect(callback)
                row.addWidget(b)

            if self.tabs.currentIndex() == 4:
                add_action("停止", lambda: self.repeat_action("停止", key))
                add_action("编辑", lambda: self.repeat_action("修改", key))
            add_action("跳过本次", lambda: self.repeat_action("跳过", key))
            add_action("本次改期", lambda: self.schedule({key}), self.tabs.currentIndex() == 4)
            if self.tabs.currentIndex() != 4:
                add_action("完成", lambda: self.apply({key}, False), True)
            return card
        actions = ((True, "再延后 10 分钟" if later else "10 分钟后提醒"),
                                (False, {"focus":"知道了", "water":"已喝水", "rest":"已起身",
                                         "calendar":"知道了", "note":"完成", "repeat":"完成"}[kind]))
        if archive:
            actions = ((True, "清除"), (False, "恢复"))
        for snooze, caption in actions:
            button = QPushButton(caption)
            button.setAutoDefault(False)
            button.setMinimumWidth(77 if archive or not snooze else 130)
            button.setAccessibleName(f"{caption}，{title}")
            if not snooze:
                button.setObjectName("primary")
            button.clicked.connect(lambda _, delay=snooze: self.apply({key}, delay))
            row.addWidget(button)
            if snooze and not archive:
                plan = QPushButton("改期…")
                plan.setAccessibleName(f"改期，{title}")
                plan.setAutoDefault(False)
                plan.clicked.connect(lambda: self.schedule({key}))
                row.addWidget(plan)
        return card

    def repeat_action(self, action, key=None):
        original = self.inbox.items.get(key)
        fields = {}
        if action in ("新增", "修改"):
            editor = RepeatDialog(self, self.now, original)
            try:
                if not editor.exec():
                    return
                fields = dict(text=editor.text.text(), rule=editor.rule)
            finally:
                editor.deleteLater()
        elif action == "停止" and not self.confirm("停止此事项的本次及后续提醒？可以撤销，已有完成记录保留。"):
            return
        if key and self.inbox.items.get(key) != original:
            self.hint.setText("此提醒已变化，请重新操作。")
            return
        try:
            key = self.inbox.change_repeat(action, self.now(), key=key, **fields)
        except (sqlite3.Error, ValueError, OSError, OverflowError):
            self.hint.setText("未能保存，请检查日期或稍后重试。")
            return
        self.on_change()
        self.selected.clear()
        if action in ("新增", "修改"):
            self.reset_filters()
            self.tabs.setCurrentIndex(4)
        self.refresh(reset=True)
        if action == "停止":
            self.hint.setText("已停止重复提醒，可点右上角撤销。")
            return
        if action in ("新增", "修改"):
            self.reveal(key)
        item = self.inbox.items[key]
        if not item["later"]:
            self.hint.setText("已保存，本次仍在待处理。")
            return
        when = dt.datetime.fromtimestamp(item["at"])
        self.hint.setText(f"已{action}，下次提醒在 {when:%Y年%m月%d日 %H:%M}。")

    def reveal(self, key):
        row = next((r for r in self.matches if r[0] == key), None)
        if row:
            self.page = self.matches.index(row) // PAGE_SIZE
            self.refresh(reset=True)
            self.lists[self.tabs.currentIndex()].ensureWidgetVisible(self.checks[key].parentWidget())

    def schedule(self, keys):
        keys = set(keys)
        rows = [r for r in self.matches if r[0] in keys]
        if not rows or len(rows) != len(keys):
            return
        dialog = ScheduleDialog(self, rows, self.now)
        try:
            if not dialog.exec():
                return
            self.refresh()
            current = {r[0]: r for r in self.matches}
            if any(current.get(r[0]) != r for r in rows):
                self.hint.setText("所选提醒已变化，本次未改期。请重新选择。")
                return
            self.apply(keys, True, target=dialog.target)
        finally:
            dialog.deleteLater()

    def apply(self, keys, later, *, target=None):
        keys = set(keys)
        expected = {row[0]: row for row in self.matches}
        self.refresh()
        keys.intersection_update(r[0] for r in self.matches if expected.get(r[0]) == r)
        if not keys:
            self.hint.setText("列表已更新，请重新选择。")
            return
        if self.tabs.currentIndex() == 2:
            self.handle_completed(keys, remove=later)
            return
        try:
            n = self.inbox.apply_many(keys, later, self.now(), target=target,
                                      scheduled=self.tabs.currentIndex() == 5)
        except (sqlite3.Error, ValueError, OSError):
            self.hint.setText("未能保存，原提醒仍在。请稍后重试。")
            return
        self.selected.clear()
        self.on_change()
        self.refresh()
        if not later and n == 1 and next(iter(keys)).startswith("repeat:"):
            when = dt.datetime.fromtimestamp(self.inbox.items[next(iter(keys))]["at"])
            self.hint.setText(f"本次已完成，下次提醒在 {when:%Y年%m月%d日 %H:%M}。")
        elif target is not None:
            when = dt.datetime.fromtimestamp(target)
            self.hint.setText(f"已将 {n} 条改至 {when:%Y年%m月%d日 %H:%M}。" if n else "已是所选时间，无需改期。")
        elif later and n == 1:
            stamp = next(r[3] for r in self.previous if r[0] in keys)
            self.hint.setText(f"已延后，将在 {dt.datetime.fromtimestamp(stamp):%m月%d日 %H:%M} 再提醒。")
        else:
            self.hint.setText(f"已将 {n} 条提醒各延后 10 分钟。" if later else f"已完成 {n} 条。")

    def confirm(self, text):
        return QMessageBox.question(self, "缘缘 · 提醒中心", text,
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                    QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes

    def manage_work(self, preview=False):
        dialog = WorkCalendarDialog(self, self.inbox, self.now)
        if preview:
            dialog.preview_updates()
        try:
            if dialog.exec():
                self.on_change()
                self.filter_changed()
                self.hint.setText(f"工作日历已保存，{dialog.count} 条计划调整了下次时间。")
        finally:
            dialog.deleteLater()

    def manage(self):
        box = QMessageBox(self)
        box.setWindowTitle("历史与隐私")
        box.setText("提醒中心 · 历史与隐私")
        box.setInformativeText(
            "保留最近 30 批完成记录，可撤销最近 10 次提醒操作。"
            "记录含记事和重复事项原文，日程标题从本机日历读取。\n\n"
            + ("当前保存在本机存档，未加密。退出重启后仍可查看。" if self.inbox.keep_history
               else "当前仅本次运行保留，退出后清空。"))
        toggle = box.addButton("仅本次运行" if self.inbox.keep_history else "开启本地保存",
                               QMessageBox.ButtonRole.ActionRole)
        clear = box.addButton("清空历史", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton("返回", QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() not in (clear, toggle):
            return
        keep = self.inbox.keep_history
        if box.clickedButton() == toggle:
            keep = not keep
        if keep and not self.inbox.keep_history:
            if not self.confirm("将本次和以后的历史保存在本机，包括记事原文。确定开启？"):
                return
            try:
                self.inbox.enable_history()
            except (sqlite3.Error, OSError):
                self.hint.setText("未能保存设置，请重试。")
                return
            self.hint.setText("已开启本地历史，退出后仍可撤销。")
            self.refresh(reset=True)
            return
        if not self.confirm("清空所有完成历史、撤销记录、日历检查与更新历史和最近通知摘要？待处理和已延后不受影响。此操作无法撤销。"):
            return
        try:
            self.inbox.clear_history(keep)
        except (sqlite3.Error, OSError):
            self.hint.setText("未能清空，请重试。")
            return
        self.recent.clear()
        self.search.clear()
        self.filter_changed()
        self.hint.setText("历史已清空。" + ("" if keep else "后续历史仅本次运行保留。"))

    def handle_completed(self, keys, remove):
        try:
            if remove:
                if not self.confirm(f"清除这 {len(keys)} 条完成记录及关联撤销，并清空本次通知摘要？此操作无法撤销。"):
                    return
                n = self.inbox.forget(keys)
                self.recent.clear()
                message = f"已清除 {n} 条完成记录。"
            else:
                n, skipped = self.inbox.reopen(keys)
                message = f"已恢复 {n} 条。"
                if any("/note:" in k for k in keys):
                    message += "未定时记事请到「我的记事」查看。"
                if skipped:
                    message += f"另有 {skipped} 条重复或已停用，保留在历史中。"
                if n:
                    self.on_change()
        except (sqlite3.Error, ValueError, OSError):
            self.hint.setText("未能保存，历史仍在。请重试。")
            return
        self.selected.clear()
        self.refresh(reset=True)
        self.hint.setText(message)

    def undo(self):
        if not self.inbox.history:
            return
        action = self.inbox.history[-1].action
        affected = set(self.inbox.history[-1].before)
        try:
            restored, skipped = self.inbox.undo(self.now())
        except (sqlite3.Error, ValueError, OSError):
            self.hint.setText("撤销未能保存，请重试。")
            return
        self.on_change()
        self.selected.clear()
        self.refresh(reset=True)
        if restored:
            target = next((row for row in self.previous if row[0] in affected), None)
            if target:
                self.tabs.setCurrentIndex(4 if target[1] == "repeat" and target[4] else int(target[4]))
                if target not in self.matches:
                    self.reset_filters()
                self.reveal(target[0])
        message = f"已撤销{action}。" if action and restored else f"已恢复 {restored} 条。"
        self.hint.setText(message + (f"另有 {skipped} 条已变化，未覆盖。" if skipped else ""))
