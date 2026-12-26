"""本机记事。编辑中的草稿与存档分离，操作按用户看到的版本提交。"""
import datetime as dt
import sqlite3
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                             QScrollArea, QTabBar, QTextEdit, QVBoxLayout, QWidget)

from yuanyuan.ai.notes import local_due
from .schedule_dialog import ScheduleDialog
from .theme import STYLE


def button(label, handler, name=""):
    b = QPushButton(label)
    b.setObjectName(name)
    b.setAutoDefault(False)
    b.clicked.connect(handler)
    return b


def section(note, now):
    due = local_due(note)
    if note.get("awaiting_done") or (due and due.timestamp() <= now):
        return 1
    if due is None:
        return 4
    return 2 if due.date() == dt.date.fromtimestamp(now) else 3


class NoteEditor(QDialog):
    def __init__(self, parent, note):
        super().__init__(parent)
        self.original = note
        self.now = parent.now
        self.due = note.get("due") if note else None
        self.setObjectName("sheet")
        self.setWindowTitle("缘缘 · 我的记事")
        self.resize(485, 340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        title = QLabel("编辑记事" if note else "新建记事")
        title.setObjectName("heading")
        layout.addWidget(title)
        self.text = QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setAccessibleName("记事正文")
        self.text.setPlaceholderText("写下要做的事，提醒时间在下方单独设置")
        self.text.setPlainText(note["text"] if note else "")
        layout.addWidget(self.text)
        self.when = QLabel()
        self.when.setObjectName("mode")
        layout.addWidget(self.when)
        row = QHBoxLayout()
        for label, minutes in (("不提醒", None), ("10 分钟后", 10), ("1 小时后", 60), ("明早 9 点", 0)):
            row.addWidget(button(label, lambda _, m=minutes: self.preset(m)))
        row.addWidget(button("自定义…", self.custom))
        layout.addLayout(row)
        foot = QHBoxLayout()
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        foot.addWidget(self.hint, 1)
        foot.addWidget(button("取消", self.reject))
        self.submit = button("保存", self.accept, "primary")
        foot.addWidget(self.submit)
        layout.addLayout(foot)
        QShortcut(QKeySequence.StandardKey.Save, self, activated=self.accept)
        self.text.textChanged.connect(self.validate)
        self.validate()
        self.text.setFocus()

    def preset(self, minutes):
        now = self.now()
        if minutes is None:
            self.due = None
        elif minutes:
            self.due = dt.datetime.fromtimestamp(now + 60 * minutes).isoformat(" ", timespec="seconds")
        else:
            self.due = (dt.date.fromtimestamp(now) + dt.timedelta(days=1)).isoformat() + " 09:00"
        self.validate()

    def custom(self):
        old = local_due({"due": self.due})
        rows = [("", "note", self.text.toPlainText(), old.timestamp() if old else 0, bool(old))]
        picker = ScheduleDialog(self, rows, self.now, for_note=True)
        try:
            if picker.exec():
                self.due = dt.datetime.fromtimestamp(picker.target).isoformat(" ", timespec="seconds")
                self.validate()
        finally:
            picker.deleteLater()

    def validate(self):
        size = len(self.text.toPlainText().strip())
        due = local_due({"due": self.due})
        unchanged = self.original and self.due == self.original.get("due")
        error = ""
        if self.due and not due:
            error = "原时间无效，请重新选择或取消提醒。"
        elif due and not unchanged and due.timestamp() <= self.now():
            error = "时间已过，请重新选择。"
        if size > 500:
            error = "正文最多 500 个字。"
        clock = due.strftime("%Y-%m-%d %H:%M:%S" if due.second else "%Y-%m-%d %H:%M") if due else ""
        self.when.setText(f"本机时间  ·  {clock}" if due else "仅记事  ·  不定时提醒")
        self.hint.setText(error or f"仅本机保存  ·  {size} / 500")
        self.submit.setEnabled(bool(size) and not error)

    def accept(self):
        self.validate()
        if not self.submit.isEnabled():
            return
        action = "编辑记事" if self.original else "新建记事"
        try:
            self.note_id = self.parent().inbox.change_note(action, self.now(), self.original,
                                                            text=self.text.toPlainText(), due=self.due)
        except ValueError as exc:
            self.hint.setText(str(exc))
            return
        except (OSError, sqlite3.Error):
            self.hint.setText("未能写入本机，请重试。")
            return
        super().accept()


class NotesDialog(QDialog):
    PAGE = 30

    def __init__(self, ctx: dict, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.inbox = ctx.get("inbox")
        self.now = ctx.get("now", time.time)
        self.page = 0
        self.setWindowTitle("我的记事 · 缘缘")
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE + """
            #sheet QScrollBar:vertical {background:transparent; width:8px; margin:0;}
            #sheet QScrollBar::handle:vertical {background:#cfbfae; border-radius:4px; min-height:24px;}
            #sheet QScrollBar::add-line:vertical, #sheet QScrollBar::sub-line:vertical {height:0;}
            #sheet QScrollBar::add-page:vertical, #sheet QScrollBar::sub-page:vertical {background:transparent;}
            #sheet QScrollArea > QWidget > QWidget {background:transparent;}
            #sheet QWidget#note {background:#fffdfa; border-radius:12px;}
            #sheet QLabel#hint {font-size:13px; color:#765f51;}
            #sheet QLabel#urgent {color:#a3492c; font-weight:600; font-size:13px;}
            #sheet QLabel#time {color:#366859; font-size:13px; font-weight:600;}
            #sheet QPushButton#undo {background:#f0e3cf; color:#664622;}
            #sheet QPushButton {padding:7px 10px;}
            #sheet QTabBar::tab {padding:8px 13px;}
        """)
        self.resize(650, 535)
        self.setMinimumWidth(580)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        head = QHBoxLayout()
        self.heading = QLabel()
        self.heading.setObjectName("heading")
        head.addWidget(self.heading, 1)
        self.undo_button = button("撤销", self.undo, "undo")
        head.addWidget(self.undo_button)
        self.undo_button.setToolTip("与提醒中心共用最近 10 次操作")
        self.create = button("＋ 新建记事", lambda: self.edit(None), "primary")
        self.create.setVisible(self.inbox is not None)
        head.addWidget(self.create)
        layout.addLayout(head)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("搜索记事、日期或时间")
        self.search.setAccessibleName("搜索记事")
        layout.addWidget(self.search)
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.groups = ("全部", "已到点", "今天", "以后", "未定时")
        for group in self.groups:
            self.tabs.addTab(group)
        layout.addWidget(self.tabs)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll, 1)
        foot = QHBoxLayout()
        self.hint = QLabel("只存本机。已到点的事项会保留到完成。")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        foot.addWidget(self.hint, 1)
        self.back = button("上一页", lambda: self.turn(-1))
        self.more = button("下一页", lambda: self.turn(1))
        self.number = QLabel()
        for w in (self.back, self.number, self.more):
            foot.addWidget(w)
        foot.addWidget(button("关闭", self.accept))
        layout.addLayout(foot)
        self.search.textChanged.connect(self.filter)
        self.tabs.currentChanged.connect(self.filter)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self.search.setFocus)
        if self.inbox:
            QShortcut(QKeySequence.StandardKey.New, self, activated=lambda: self.edit(None))
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._sync)
        self.timer.start(1000)
        self.finished.connect(self.timer.stop)

    def filter(self):
        self.page = 0
        self.refresh(reset=True)

    def turn(self, delta):
        self.page += delta
        self.refresh(reset=True)

    def _sync(self):
        if not self.isVisible():
            return
        notes = self.ctx["get_notes"]()
        now = self.now()
        if notes != self._snapshot or [section(n, now) for n in notes] != self._sections:
            self.refresh()

    def refresh(self, reset=False, reveal=None):
        offset = self.scroll.verticalScrollBar().value()
        notes = self.ctx["get_notes"]()
        now = self.now()
        self._snapshot = [n.copy() for n in notes]
        self._sections = [section(n, now) for n in notes]
        history = self.inbox.history if self.inbox else []
        last = history[-1] if history else None
        self.undo_button.setVisible(bool(last and all(k.startswith("note:") for k in last.before)))
        if last:
            action = last.action or ("延后" if last.later else "完成")
            self.undo_button.setText(f"撤销{action}" + (f" · {len(last.before)}" if len(last.before) > 1 else ""))
        for i, group in enumerate(self.groups):
            self.tabs.setTabText(i, f"{group}  {self._sections.count(i) if i else len(notes)}")
        scope = self.tabs.currentIndex()
        words = self.search.text().casefold().split()
        result = []
        for n, group in zip(notes, self._sections):
            if scope and group != scope:
                continue
            due = local_due(n)
            stamp = f"{due:%Y-%m-%d %H:%M}" if due else ""
            if all(w in (n["text"] + " " + stamp).casefold() for w in words):
                result.append((group, stamp, n))
        result.sort(key=lambda r: (r[0], r[1]))
        self.heading.setText(f"我的记事  ·  {len(result)}")
        if reveal:
            self.page = next((i // self.PAGE for i, (_, _, n) in enumerate(result) if n["id"] == reveal), 0)
        pages = max(1, (len(result) + self.PAGE - 1) // self.PAGE)
        self.page = max(0, min(self.page, pages - 1))
        self.number.setText(f"{self.page+1} / {pages}")
        for w in (self.back, self.number, self.more):
            w.setVisible(pages > 1)
        self.back.setEnabled(self.page > 0)
        self.more.setEnabled(self.page + 1 < pages)
        previous = self.scroll.takeWidget()
        if previous:
            previous.deleteLater()
        items = QWidget()
        self.root = QVBoxLayout(items)
        self.root.setContentsMargins(0, 0, 4, 0)
        self.root.setAlignment(Qt.AlignmentFlag.AlignTop)
        if not result:
            message = "没有匹配的记事，试试其他日期或关键词。" if notes else "还没有记事。点右上角新建，或对缘缘说「记一下…」。"
            self.root.addWidget(QLabel(message))
        target = None
        for group, stamp, n in result[self.page*self.PAGE:(self.page+1)*self.PAGE]:
            row = QWidget()
            row.setObjectName("note")
            h = QHBoxLayout(row)
            h.setContentsMargins(12, 10, 12, 10)
            info = QVBoxLayout()
            status = self.groups[group] if not n.get("awaiting_done") else "已提醒"
            if n.get("due") and not stamp:
                status = "时间无效，请编辑"
            meta = QLabel(status + ("   " + stamp if stamp else ""))
            meta.setObjectName("urgent" if group == 1 else "time")
            info.addWidget(meta)
            text = QLabel()
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setText(n["text"])
            text.setWordWrap(True)
            text.setMinimumWidth(100)
            info.addWidget(text)
            h.addLayout(info, 1)
            if self.inbox:
                h.addWidget(button("编辑", lambda _, item=n: self.edit(item)))
            if self.inbox and group in (2, 3):
                h.addWidget(button("改期…", lambda _, item=n: self.reschedule(item)))
            elif self.inbox or "on_snooze" in self.ctx:
                later = button("10 分钟后提醒", lambda _, item=n: self._act("on_snooze", item["id"], item))
                later.setToolTip("从现在起 10 分钟后提醒，会替换原定时间。")
                h.addWidget(later)
            h.addWidget(button("完成", lambda _, item=n: self._act("on_done", item["id"], item), "primary"))
            h.addWidget(button("删除", lambda _, item=n: self._act("on_delete", item["id"], item)))
            self.root.addWidget(row)
            if reveal == n["id"]:
                target = row
        self.scroll.setWidget(items)
        self.scroll.verticalScrollBar().setValue(0 if reset else offset)
        if target:
            self.scroll.ensureWidgetVisible(target)

    def reschedule(self, original):
        due = local_due(original)
        picker = ScheduleDialog(self, [("", "note", original["text"], due.timestamp(), True)], self.now,
                                for_note=True, direct=True)
        try:
            if not picker.exec():
                return
            stamp = dt.datetime.fromtimestamp(picker.target).isoformat(" ", timespec="seconds")
            self.inbox.change_note("编辑记事", self.now(), original, text=original["text"], due=stamp)
        except (ValueError, OSError, sqlite3.Error):
            self.changed("改期失败或记事已变化，已刷新。请重试。")
            return
        finally:
            picker.deleteLater()
        self.search.clear()
        self.tabs.setCurrentIndex(0)
        self.changed(f"提醒时间已设为 {stamp}。", original["id"])

    def edit(self, original):
        editor = NoteEditor(self, original)
        try:
            if editor.exec():
                self.search.clear()
                self.tabs.setCurrentIndex(0)
                self.changed("已保存到本机。", editor.note_id)
        finally:
            editor.deleteLater()

    def changed(self, message, reveal=None):
        if "changed" in self.ctx:
            self.ctx["changed"]()
        self.refresh(reveal=reveal)
        self.hint.setText(message)

    def undo(self):
        if not self.inbox or not self.inbox.history or not all(k.startswith("note:") for k in self.inbox.history[-1].before):
            return
        try:
            count, skipped = self.inbox.undo(self.now())
        except (ValueError, OSError, sqlite3.Error):
            self.hint.setText("撤销未保存，请重试。")
            return
        self.search.clear()
        self.tabs.setCurrentIndex(0)
        self.changed(f"已撤销 {count} 条。" + (f"{skipped} 条已变化，未覆盖。" if skipped else ""))

    def _act(self, key, note_id, note=None):
        if key == "on_delete" and QMessageBox.question(
                self, "删除记事", "永久删除这条记事、提醒及关联撤销记录，并清空本次通知摘要？无法恢复。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        if not self.inbox:
            self.ctx[key](note_id)
            self.refresh()
            return
        action = {"on_done": "完成", "on_delete": "删除", "on_snooze": "延后"}[key]
        try:
            self.inbox.change_note(action, self.now(), note)
        except (ValueError, OSError, sqlite3.Error):
            self.changed("保存失败或记事已变化，已刷新。请重试。")
            return
        if action == "删除" and "clear_recent" in self.ctx:
            self.ctx["clear_recent"]()
        self.changed({"完成": "已完成，可在提醒中心回查。", "删除": "已永久删除。",
                      "延后": "将在 10 分钟后提醒。"}[action])
