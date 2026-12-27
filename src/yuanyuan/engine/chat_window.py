"""独立聊天窗口（P1-2）：滚动历史 + 输入框；与气泡并存（窗口开着时气泡不重复弹）。"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from html import escape
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (QFrame, QLabel, QSizePolicy, QHBoxLayout, QLineEdit, QPushButton, QTextEdit,
                             QVBoxLayout, QWidget)

from .journal_art import icon
from .theme import STYLE

RECALL_STYLE = """
#sheet QFrame#recall {background:#edf3eb; border:1px solid #d9e6da; border-radius:12px;}
#sheet #recall QLabel {color:#3b574e; font-size:12px;}
#sheet #recall QPushButton {padding:6px; font-size:13px; border-color:transparent; color:#335b4f;}
#sheet #recall QPushButton:hover {background:#d9e8df;}
#sheet #recall QPushButton#privacy {background:transparent; font-size:12px; font-weight:600;}
#sheet #recall QPushButton#privacy:hover {background:#d9e8df;}
#sheet #recall QPushButton#share {background:#366859; color:white;}
#sheet #recall QPushButton#share:hover {background:#285244;}
#sheet #recall QPushButton#stop {background:#994e36; color:white;}
#sheet #recall QPushButton#stop:hover {background:#813921;}
#sheet #recall QPushButton:disabled {color:#7b847f; background:transparent;}
#sheet #recall QPushButton:focus {border:1px solid #bf8648;}
#sheet #recall QTextEdit {border:0; padding:5px; font-size:13px; color:#2c5046;}
#sheet #recall QTextEdit#notice {padding:0; background:transparent; color:#3b574e; font-size:12px;}
#sheet #quick QPushButton {padding:7px 9px;}
"""


class _Notice(QTextEdit):
    """Keep disclosure text readable when the chat is resized or the service changes."""
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setObjectName("notice")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setMinimumHeight(18)
        self.document().documentLayout().documentSizeChanged.connect(self._fit)

    def _fit(self, size):
        self.setFixedHeight(min(108, round(size.height()) + 2))

    def setText(self, text):
        if self.toPlainText() != text:
            self.setPlainText(text)


class ChatWindow(QWidget):
    send_requested = pyqtSignal(str)
    share_requested = pyqtSignal(bool)
    closed = pyqtSignal()

    def __init__(self, pet_name: str = "缘缘"):
        super().__init__()
        self.pet_name = pet_name
        self.setWindowTitle(f"和{pet_name}聊天")
        self.resize(388, min(552, self.screen().availableGeometry().height() - 60))
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE + RECALL_STYLE)
        self.setWindowFlags(Qt.WindowType.Window
                            | Qt.WindowType.WindowStaysOnTopHint)

        self.view = QTextEdit(self)
        self.view.setReadOnly(True)
        self.view.setMinimumHeight(72)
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
        self._build_recall()
        root.addWidget(self.recall)
        self.quick = QWidget()
        self.quick.setObjectName("quick")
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
        self._online = enabled
        self._refresh_recall()
        self.quick.setVisible(not enabled)
        self.view.setPlaceholderText("今天想聊点什么？" if enabled else
                                     "试试下方的口令，或者输入“记一下 10分钟后 喝水”。")

    def _build_recall(self):
        self._destination = ""
        self._hint = ""
        self._enabled = self._sharing = False
        self.recall = QFrame()
        self.recall.setObjectName("recall")
        self.recall.setMinimumWidth(310)
        self.recall.hide()
        box = QVBoxLayout(self.recall)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(7)
        row = QHBoxLayout()
        row.setSpacing(5)
        book = QLabel()
        book.setPixmap(icon("book", 25))
        row.addWidget(book)
        self.yesterday_btn = QPushButton("昨天玩什么")
        self.preference_btn = QPushButton("最近爱什么")
        for button, question in ((self.yesterday_btn, "昨天我们一起玩了什么？"),
                                 (self.preference_btn, "你最近喜欢玩什么？")):
            button.setAccessibleName("本地回忆 · " + question)
            button.setToolTip("在本机回答，不保存到聊天历史")
            button.clicked.connect(lambda _, q=question: self.send_requested.emit(q))
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            row.addWidget(button, 1)
        self.details_btn = QPushButton()
        self.details_btn.setObjectName("privacy")
        self.details_btn.setCheckable(True)
        self.details_btn.setToolTip("查看回忆范围与 AI 分享设置")
        row.addWidget(self.details_btn)
        box.addLayout(row)

        self.details = QWidget()
        self.details.hide()
        self.details_btn.toggled.connect(self.details.setVisible)
        self.details_btn.toggled.connect(self._refresh_recall)
        detail = QVBoxLayout(self.details)
        detail.setContentsMargins(3, 0, 3, 3)
        detail.setSpacing(7)
        self.destination = _Notice()
        detail.addWidget(self.destination)
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName("可分享的回忆原文")
        self.preview.setFixedHeight(58)
        detail.addWidget(self.preview)
        self.scope = _Notice()
        detail.addWidget(self.scope)
        self.share_btn = QPushButton()
        self.share_btn.clicked.connect(lambda: self.share_requested.emit(not self._sharing))
        detail.addWidget(self.share_btn)
        box.addWidget(self.details)

    def set_destination(self, text: str) -> None:
        if text != self._destination:
            self._destination = text
            self._refresh_recall()

    def set_recall(self, hint: str, enabled: bool, sharing: bool) -> None:
        if not self.recall.isHidden() and (hint, enabled, sharing) == (self._hint, self._enabled, self._sharing):
            return
        self._hint, self._enabled, self._sharing = hint, enabled, sharing
        self._refresh_recall()
        self.recall.show()

    def _refresh_recall(self):
        available = bool(self._enabled and self._hint and self._online and self._destination)
        sharing = available and self._sharing
        self.mode.setText("临时对话" if sharing else "AI 对话" if self._online else "本地模式")
        self.yesterday_btn.setEnabled(self._enabled)
        self.preference_btn.setEnabled(self._enabled)
        status = "回忆分享中" if sharing else "回忆仅本机" if self._enabled else "记忆暂停"
        self.details_btn.setText(status + ("  −" if self.details_btn.isChecked() else "  +"))
        self.details_btn.setAccessibleName(status + " · 回忆分享设置")
        if available:
            self.destination.setText(("正在分享给 " if sharing else "可分享给 ") + self._destination)
            self.scope.setText(
                "上方两个问题仅本机回答。自由输入可能发给 AI。开启后附上这段回忆和最近两轮共享对话，不带旧记录，不存本地历史，不自动记事。"
                "关窗、改设置、删除或暂停日记即停止。已发内容无法撤回。")
        else:
            self.destination.setText("上方两个问题仅本机回答。自由输入可能发给 AI。")
            self.scope.setText("记忆已暂停。可在陪伴日记中恢复。" if not self._enabled else
                               "昨天的互动或近期偏好有记录后，这里会出现可分享的回忆。" if not self._hint else
                               "连接支持 HTTPS 的 AI 服务后，可选择仅在本次聊天分享回忆。")
        preview = self._hint if self._enabled else ""
        if preview != self.preview.toPlainText():
            self.preview.setPlainText(preview)
        self.preview.setVisible(bool(preview))
        self.share_btn.setVisible(available)
        self.share_btn.setEnabled(available)
        self.share_btn.setText("停止分享回忆" if sharing else "仅本次聊天分享这段回忆")
        self.share_btn.setObjectName("stop" if sharing else "share")
        self.share_btn.style().polish(self.share_btn)

    def hideEvent(self, event):
        self._sharing = False
        self.details_btn.setChecked(False)
        self._refresh_recall()
        self.closed.emit()
        super().hideEvent(event)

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
