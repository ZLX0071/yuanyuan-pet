"""日历检查与应用流水。仅显示本地摘要，不读取计划正文。"""
import datetime as dt
import sqlite3

from PyQt6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox,
                             QPushButton, QTextEdit, QVBoxLayout)

from yuanyuan.sense.calendar_updates import LIMIT, hidden


def disposition(entry):
    until = entry["until"]
    if until == -1:
        return "已忽略本版"
    return dt.datetime.fromtimestamp(until).strftime("%m-%d %H:%M 再提醒")


class CalendarHistoryDialog(QDialog):
    def __init__(self, parent, inbox, now):
        super().__init__(parent)
        self.setObjectName("sheet")
        self.setWindowTitle("缘缘 · 检查与更新历史")
        self.resize(520, 480)
        self.year = None
        self.updates = inbox.updates
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        head = QHBoxLayout()
        title = QLabel("检查与更新历史")
        title.setObjectName("heading")
        head.addWidget(title, 1)
        self.filter = QComboBox()
        self.filter.setAccessibleName("筛选日历历史")
        self.filter.addItems(["全部记录", "检查结果", "日历变更", "提醒设置"])
        head.addWidget(self.filter)
        layout.addLayout(head)
        for year, entry in self.updates.pending(inbox.work, dt.date.fromtimestamp(now)).items():
            if hidden(entry, now):
                button = QPushButton(f"{year} 年 · {disposition(entry)}    查看与恢复")
                button.setObjectName("undo")
                button.setAutoDefault(False)
                button.clicked.connect(lambda _, y=year: self.select(y))
                layout.addWidget(button)
        self.listing = QTextEdit()
        self.listing.setReadOnly(True)
        self.listing.setAccessibleName("日历历史，最新在前")
        layout.addWidget(self.listing)
        scope = "本机保存" if inbox.keep_history else "仅本次运行"
        self.note = QLabel(f"{scope}最近 {LIMIT} 条，不含计划正文。撤销已应用的更新请回提醒中心。")
        self.note.setWordWrap(True)
        self.note.setObjectName("hint")
        layout.addWidget(self.note)
        foot = QHBoxLayout()
        self.clear = QPushButton("清空日历历史")
        self.clear.setAutoDefault(False)
        self.clear.clicked.connect(self.erase)
        foot.addWidget(self.clear)
        foot.addStretch()
        close = QPushButton("返回")
        close.clicked.connect(self.reject)
        foot.addWidget(close)
        layout.addLayout(foot)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def select(self, year):
        self.year = year
        self.accept()

    def refresh(self):
        groups = (None, ("手动检查", "自动检查"), ("应用更新", "撤销更新"), ("提醒设置",))
        group = groups[self.filter.currentIndex()]
        lines = [f"{dt.datetime.fromtimestamp(at):%Y-%m-%d %H:%M}    {kind}\n{detail}"
                 for at, kind, detail in reversed(self.updates.events) if not group or kind in group]
        self.listing.setPlainText("\n\n".join(lines) or "暂无符合条件的日历记录。")
        self.clear.setEnabled(bool(self.updates.events))

    def erase(self):
        answer = QMessageBox.question(self, "清空日历历史",
                                      "清空全部日历检查与操作摘要？此操作无法撤销。日历、稍后提醒、忽略设置和撤销记录不变。",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                      QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.updates.clear_log()
                self.refresh()
            except (OSError, sqlite3.Error):
                self.note.setText("清空失败，记录已保留。")
