"""Review ordinary AI summaries locally. Changes are staged until Save."""
import sqlite3
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QListWidget,
                             QMessageBox, QPushButton, QVBoxLayout)
from ..ai import memory
from .theme import STYLE


class MemoryDialog(QDialog):
    def __init__(self, save, lock):
        super().__init__()
        self.setObjectName("sheet")
        self.setWindowTitle("普通 AI 对话 · 记忆管理")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.resize(428, 470)
        self.setStyleSheet(STYLE + """
            #sheet QListWidget {background:#fffdfa;color:#46362e;border:1px solid #dfd1c0;
                border-radius:10px;padding:5px;outline:0;}
            #sheet QListWidget::item {padding:8px;}
            #sheet QListWidget::item:selected {background:#d9eee4;color:#214e41;border-radius:6px;}
            #sheet QLabel#help {font-size:13px;color:#655146;}
        """)
        self.save, self.lock = save, lock
        self.snapshot = memory.snapshot(save)
        active, facts, history = self.snapshot
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)

        def text(content, style="help"):
            label = QLabel(content)
            label.setWordWrap(True)
            label.setObjectName(style)
            box.addWidget(label)
            return label

        text("普通 AI 对话记忆", "heading")
        self.active = QCheckBox("允许 AI 总结旧对话，并在聊天时使用摘要")
        self.active.setChecked(active)
        box.addWidget(self.active)
        text("开启后，AI 服务可收到待总结的旧对话和最近 8 条摘要。关闭后保留已有摘要，普通聊天仍会发送当前消息和最近 6 条记录。本机滚动保留最多 40 条聊天。")
        self.listing = QListWidget()
        self.listing.setAccessibleName("已保存的摘要")
        self.listing.setWordWrap(True)
        self.listing.addItems(facts)
        self.listing.setCurrentRow(0)
        box.addWidget(self.listing, 1)
        self.remove = QPushButton("移除选中摘要")
        self.remove.clicked.connect(self.drop)
        box.addWidget(self.remove)
        self.erase = QCheckBox(f"清空本机普通聊天记录（{len(history)} 条）")
        self.erase.setEnabled(bool(history))
        box.addWidget(self.erase)
        self.hint = text("")
        line = QHBoxLayout()
        box.addLayout(line)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        line.addWidget(cancel)
        self.apply = QPushButton("保存更改")
        self.apply.setObjectName("primary")
        self.apply.clicked.connect(self.commit)
        line.addWidget(self.apply)
        for button in (cancel, self.remove, self.apply):
            button.setAutoDefault(False)
        self.refresh()

    def refresh(self):
        self.remove.setEnabled(bool(self.listing.count()))
        note = "没有保存的摘要。" if not self.listing.count() else "旧聊天中提过的事以后可能再次被总结。"
        self.hint.setText(note + "更改不影响日记、记事、备份或已发送的内容。")

    def drop(self):
        if self.listing.currentRow() >= 0:
            self.listing.takeItem(self.listing.currentRow())
            self.refresh()

    def commit(self):
        items = [self.listing.item(i).text() for i in range(self.listing.count())]
        clear = self.erase.isChecked()
        if clear:
            answer = QMessageBox.question(self, "清空聊天记录", "确认清空本机普通聊天记录？未移除的摘要会保留。此操作无法撤销。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if not self.lock.acquire(blocking=False):
            self.hint.setText("正在处理对话，请等回复结束后再保存。")
            return
        try:
            if memory.snapshot(self.save) != self.snapshot:
                self.hint.setText("聊天记录已变化。请关闭后重新打开，核对后再保存。")
                return
            changes = {memory.ENABLED: self.active.isChecked(), "memory_facts": items}
            if clear:
                changes["chat_history"] = []
            self.save.set_many(changes)
        except (OSError, sqlite3.Error):
            self.hint.setText("没有保存更改。请检查存档权限或磁盘空间。")
            return
        finally:
            self.lock.release()
        self.accept()
