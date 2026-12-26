"""独立聊天窗口（P1-2）：滚动历史 + 输入框；与气泡并存（窗口开着时气泡不重复弹）。"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from html import escape
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (QLabel, QHBoxLayout, QLineEdit, QPushButton, QTextEdit,
                             QVBoxLayout, QWidget)

from .theme import STYLE


class ChatWindow(QWidget):
    send_requested = pyqtSignal(str)

    def __init__(self, pet_name: str = "缘缘"):
        super().__init__()
        self.pet_name = pet_name
        self.setWindowTitle(f"和{pet_name}聊天")
        self.resize(380, 480)
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE)
        self.setWindowFlags(Qt.WindowType.Window
                            | Qt.WindowType.WindowStaysOnTopHint)

        self.view = QTextEdit(self)
        self.view.setReadOnly(True)
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText("说点什么…（回车发送）")
        btn = QPushButton("发送")
        btn.setObjectName("primary")
        self.edit.setAccessibleName("消息")
        row = QHBoxLayout()
        row.addWidget(self.edit, 1)
        row.addWidget(btn)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 18, 16, 16)
        root.setSpacing(12)
        head = QHBoxLayout()
        title = QLabel(pet_name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setObjectName("heading")
        self.mode = QLabel()
        self.mode.setObjectName("mode")
        head.addWidget(title, 1)
        head.addWidget(self.mode)
        root.addLayout(head)
        self.quick = QWidget()
        shortcuts = QHBoxLayout(self.quick)
        shortcuts.setContentsMargins(0, 0, 0, 0)
        for label in ("摸摸", "玩球", "记一下", "我的记事"):
            button = QPushButton(label)
            button.clicked.connect(lambda _, word=label: self._shortcut(word))
            shortcuts.addWidget(button)
        self.set_online(False)
        root.addWidget(self.view, 1)
        root.addWidget(self.quick)
        root.addLayout(row)

        self.edit.returnPressed.connect(self._send)
        btn.clicked.connect(self._send)

    def set_online(self, enabled: bool) -> None:
        self.mode.setText("AI 对话" if enabled else "本地模式")
        self.quick.setVisible(not enabled)
        self.view.setPlaceholderText("今天想聊点什么？" if enabled else
                                     "试试下方的口令，或者输入“记一下 10分钟后 喝水”。")

    def _shortcut(self, word: str) -> None:
        if word == "记一下":
            if not self.edit.text().startswith(word):
                self.edit.setText(word + " " + self.edit.text())
            self.edit.setFocus()
        else:
            self.send_requested.emit(word)

    def _send(self) -> None:
        text = self.edit.text().strip()
        if text:
            self.edit.clear()
            self.send_requested.emit(text)

    def append(self, who: str, text: str) -> None:
        name = "我" if who == "user" else self.pet_name
        color = "#6B5B4E" if who == "user" else "#B4713C"
        safe = escape(text).replace("\n", "<br>")
        self.view.append(f'<p style="margin-bottom:12px"><b style="color:{color}">{escape(name)}</b><br>{safe}</p>')
        self.view.moveCursor(QTextCursor.MoveOperation.End)

    def load_history(self, history: list[dict]) -> None:
        self.view.clear()
        for m in history[-40:]:
            role = "user" if m.get("role") == "user" else "pet"
            self.append(role, str(m.get("content", "")))
