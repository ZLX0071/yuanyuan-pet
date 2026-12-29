"""独立聊天窗口（P1-2）：滚动历史 + 输入框；与气泡并存（窗口开着时气泡不重复弹）。"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from html import escape
from PyQt6.QtGui import QIcon, QTextCursor
from PyQt6.QtWidgets import (QFrame, QLabel, QSizePolicy, QHBoxLayout, QPushButton, QTextEdit,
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
#sheet #private {font-size:12px; color:#315b50; padding:5px 10px;}
#sheet #private:checked {background:#315b50; color:white;}
#sheet #noticeLine {color:#655749;font-size:12px;}
#sheet QTextEdit#message:focus {border:1px solid #366859;}
#sheet #quick QPushButton {padding:7px 9px;}
#sheet #reactions QLabel {color:#705340; font-size:12px;}
#sheet #reactions QPushButton {padding:4px 8px; border-radius:11px; font-size:12px; font-weight:600;}
#sheet #reactions QPushButton[on="true"] {background:#fae7cc; color:#77451e; border-color:transparent;}
#sheet #reactions QPushButton#halt {background:#f9e4db; color:#8d3b24; border-color:transparent;}
#sheet #reactions QPushButton:hover {background:#f2d3b0;}
#sheet #reactions QPushButton:focus {border:1px solid #99572e;}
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
        self.setFixedHeight(min(108, round(size.height()) + (12 if self.objectName() == "preview" else 2)))

    def setText(self, text):
        if self.toPlainText() != text:
            self.setPlainText(text)


class MessageEdit(QTextEdit):
    """Plain text only. Keep Enter to send, including the old line-edit API."""
    returnPressed = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setObjectName("message")
        self.setFixedHeight(40)
        self.document().setDocumentMargin(0)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)

    def fit(self, size):
        self.setFixedHeight(max(40, min(100, round(size.height()) + 20)))

    def text(self):
        return self.toPlainText()

    def setText(self, text):
        self.setPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.returnPressed.emit()
            return
        super().keyPressEvent(event)


class ChatWindow(QWidget):
    send_requested = pyqtSignal(str)
    share_requested = pyqtSignal(bool)
    reactions_requested = pyqtSignal(bool)
    stop_requested = pyqtSignal()
    closed = pyqtSignal()
    reply_event = pyqtSignal(object, str, str)
    cancel_requested = pyqtSignal()

    def __init__(self, pet_name: str = "缘缘"):
        super().__init__()
        self.pet_name = pet_name
        self.single_turn = False
        self.pending = {}
        self.setWindowTitle(f"和{pet_name}聊天")
        self.resize(388, min(584, self.screen().availableGeometry().height() - 60))
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE + RECALL_STYLE)
        self.setWindowFlags(Qt.WindowType.Window
                            | Qt.WindowType.WindowStaysOnTopHint)

        self.view = QTextEdit(self)
        self.view.setReadOnly(True)
        self.view.setMinimumHeight(72)
        self.edit = MessageEdit(self)
        self.edit.setPlaceholderText("回车发送 · Shift + 回车换行")
        btn = QPushButton("发送")
        btn.setObjectName("primary")
        self.edit.setAccessibleName("消息")
        row = QHBoxLayout()
        row.addWidget(self.edit, 1)
        self.cancel_btn = QPushButton("停止回复")
        self.cancel_btn.setToolTip("停止当前和排队中的回复。已发出的消息无法撤回。")
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        self.cancel_btn.hide()
        row.addWidget(self.cancel_btn)
        row.addWidget(btn)
        root = QVBoxLayout(self)
        self._compact_spacing(False)
        head = QHBoxLayout()
        title = QLabel(pet_name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setObjectName("heading")
        self.mode = QLabel()
        self.mode.setObjectName("mode")
        head.addWidget(title, 1)
        self.private_btn = QPushButton("本机倾诉")
        self.private_btn.setObjectName("private")
        self.private_btn.setCheckable(True)
        self.private_btn.setToolTip("只在本机回应，不发给模型，不写聊天历史。退出会清空本段对话。")
        self.private_btn.hide()
        head.addWidget(self.mode)
        head.addWidget(self.private_btn)
        root.addLayout(head)
        self.notice_line = QLabel()
        self.notice_line.setObjectName("noticeLine")
        self.notice_line.setWordWrap(True)
        self.notice_line.hide()
        root.addWidget(self.notice_line)
        self._build_recall()
        root.addWidget(self.recall)
        self._build_reactions()
        root.addWidget(self.reactions)
        self.quick = QWidget()
        self.quick.setObjectName("quick")
        shortcuts = QHBoxLayout(self.quick)
        shortcuts.setContentsMargins(0, 0, 0, 0)
        for label in ("摸摸", "玩球", "记一下", "我的记事"):
            button = QPushButton(label)
            button.clicked.connect(lambda _, word=label: self._shortcut(word))
            shortcuts.addWidget(button)
        self.set_online(False)
        self.care = QFrame()
        self.care.setObjectName("checkin")
        self.care.setStyleSheet("""
            QFrame#checkin {background:#fff0db; border:1px solid #efd6b4; border-radius:12px;}
            #checkin QLabel {color:#774b2b; font-size:13px;}
            #checkin QPushButton {background:#fffaf3; color:#76492d; padding:5px 9px; font-size:13px;}
            #checkin QPushButton#accept {background:#366859; color:white;}
            #checkin QPushButton:hover {border:1px solid #a76a39;}
        """)
        box = QVBoxLayout(self.care)
        box.setContentsMargins(11, 8, 11, 8)
        box.setSpacing(6)
        self.care_text = QLabel()
        self.care_text.setWordWrap(True)
        box.addWidget(self.care_text)
        buttons = QHBoxLayout()
        self.care_yes = QPushButton()
        self.care_yes.setObjectName("accept")
        self.care_no = QPushButton()
        buttons.addWidget(self.care_yes)
        buttons.addWidget(self.care_no)
        self.care_next = QPushButton("切换")
        self.care_next.setAccessibleName("切换心情关心与明日约定")
        self.care_next.hide()
        buttons.addWidget(self.care_next)
        box.addLayout(buttons)
        self.care.hide()
        root.addWidget(self.view, 1)
        root.addWidget(self.care)
        root.addWidget(self.quick)
        root.addLayout(row)

        self.edit.returnPressed.connect(self._send)
        btn.clicked.connect(self._send)

    def _build_reactions(self):
        self.reactions = QWidget()
        self.reactions.setObjectName("reactions")
        self.reactions.hide()
        row = QHBoxLayout(self.reactions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.reactions_btn = QPushButton()
        self.reactions_btn.setIcon(QIcon(icon("shake", 16)))
        self.reactions_btn.setProperty("on", False)
        self.reactions_btn.clicked.connect(
            lambda: self.reactions_requested.emit(not self.reactions_btn.property("on")))
        self.reaction_status = QLabel()
        self.reaction_status.setTextFormat(Qt.TextFormat.PlainText)
        self.reaction_status.setWordWrap(True)
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("halt")
        self.stop_btn.setAccessibleName("停止当前聊天动作")
        self.stop_btn.clicked.connect(lambda: self.stop_requested.emit())
        self.stop_btn.hide()
        for button in (self.reactions_btn, self.stop_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reactions_btn.setToolTip("只在本机根据你发出的话判断动作，AI 回复不能控制缘缘。")
        row.addWidget(self.reactions_btn)
        row.addWidget(self.reaction_status, 1)
        row.addWidget(self.stop_btn)

    def set_reactions(self, enabled: bool, status: str = "", active: bool = False) -> None:
        # The caller owns the setting, so failed saves never flip the displayed state.
        if self.reactions.isHidden() or self.reactions_btn.property("on") != enabled:
            self.reactions_btn.setProperty("on", enabled)
            self.reactions_btn.setText("聊天动作 · 开" if enabled else "聊天动作 · 关")
            self.reactions_btn.setAccessibleName("关闭聊天动作" if enabled else "开启聊天动作")
            self.reactions_btn.style().polish(self.reactions_btn)
            self.reactions.show()
        self.reaction_status.setText(status or ("根据你的话在本机互动" if enabled else "不跟随聊天做动作"))
        self.stop_btn.setVisible(active)

    def begin_reply(self, turn):
        placeholder = "等待上一条回复…" if self.pending else "正在回复…"
        self.append("pet", placeholder)
        cursor = self.view.textCursor()
        end = QTextCursor(cursor)
        cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter,
                            QTextCursor.MoveMode.MoveAnchor, len(placeholder))
        cursor.setKeepPositionOnInsert(True)
        end.setKeepPositionOnInsert(True)
        self.pending[turn] = (cursor, end, False)
        self.edit.setPlaceholderText("可以继续输入")
        self.cancel_btn.show()

    def update_reply(self, turn, text, *, final=False):
        if turn not in self.pending:
            return
        start, end, started = self.pending[turn]
        bar = self.view.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 4
        origin = start.position()
        cursor = QTextCursor(start if final or not started else end)
        cursor.setKeepPositionOnInsert(False)
        cursor.setPosition(end.position(), QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(text.replace("\n", "\u2028"))
        cursor.setKeepPositionOnInsert(True)
        if final:
            del self.pending[turn]
            self.cancel_btn.setVisible(bool(self.pending))
            if not self.pending:
                self.edit.setPlaceholderText("回车发送 · Shift + 回车换行")
        else:
            start.setPosition(origin)
            self.pending[turn] = (start, cursor, True)
        if follow:
            bar.setValue(bar.maximum())

    def stop_replies(self, message="已停止回复"):
        for turn in list(self.pending):
            self.update_reply(turn, message, final=True)

    def set_online(self, enabled: bool, single_turn=False) -> None:
        self.single_turn = single_turn
        self._online = enabled
        self._refresh_recall()
        self.quick.setVisible(not enabled and not self.private_btn.isChecked())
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
        self.details_btn.toggled.connect(self._show_details)
        self.details_btn.toggled.connect(self._refresh_recall)
        detail = QVBoxLayout(self.details)
        detail.setContentsMargins(3, 0, 3, 3)
        detail.setSpacing(7)
        self.destination = _Notice()
        detail.addWidget(self.destination)
        self.preview = _Notice()
        self.preview.setObjectName("preview")
        self.preview.setAccessibleName("可分享的回忆和闲聊语气原文")
        detail.addWidget(self.preview)
        self.scope = _Notice()
        detail.addWidget(self.scope)
        self.share_btn = QPushButton()
        self.share_btn.clicked.connect(lambda: self.share_requested.emit(not self._sharing))
        detail.addWidget(self.share_btn)
        box.addWidget(self.details)

    def _show_details(self, expanded: bool) -> None:
        if not expanded:
            self.details.hide()
        self._compact_spacing(expanded)
        if expanded:
            self.details.show()

    def _compact_spacing(self, expanded: bool) -> None:
        # Leave the message area usable when the consent panel is open on short screens.
        margins = (12, 9, 12, 9) if expanded else (16, 18, 16, 16)
        self.layout().setContentsMargins(*margins)
        self.layout().setSpacing(6 if expanded else 12)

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
        private = self.private_btn.isChecked()
        self.private_btn.setText("结束倾诉" if private else "本机倾诉")
        self.quick.setVisible(not self._online and not private)
        self.notice_line.setText("仅本机回应，关窗清空对话。约好回访才记感受词。" if private else
                                 "工作服务只发送本轮对话，不保存到普通聊天记录。" if self.single_turn else
                                 "普通对话会发给 AI 并保存。聊私事可选「本机倾诉」。")
        self.notice_line.setVisible(private or (self._online and not self._sharing and not self.details_btn.isChecked()))
        self.mode.setVisible(not private)
        self.details_btn.setVisible(not private)
        available = bool(not private and self._enabled and self._hint and self._online and self._destination)
        sharing = available and self._sharing
        self.mode.setText("临时对话" if sharing else "单轮对话" if self.single_turn else "AI 对话" if self._online else "本地模式")
        self.yesterday_btn.setEnabled(self._enabled)
        self.preference_btn.setEnabled(self._enabled)
        status = "回忆分享中" if sharing else "回忆仅本机" if self._enabled else "记忆暂停"
        self.details_btn.setText(status + ("  −" if self.details_btn.isChecked() else "  +"))
        self.details_btn.setAccessibleName(status + " · 回忆分享设置")
        if available:
            self.destination.setText(("正在分享给 " if sharing else "可分享给 ") + self._destination)
            self.scope.setText(
                "上方两个问题仅本机回答。自由输入可能发给 AI。开启后附上预览原文和最近两轮共享对话，不带旧记录，不存本地历史，不自动记事。"
                "关窗、改设置、删除或暂停日记即停止。已发内容无法撤回。")
        else:
            self.destination.setText("上方两个问题仅本机回答。自由输入可能发给 AI。")
            self.scope.setText("记忆已暂停。可在陪伴日记中恢复。" if not self._enabled else
                               "有昨日互动、近期偏好或稳定的闲聊语气时，可在这里预览。" if not self._hint else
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
        self.stop_replies()
        self.view.clear()
        if self.single_turn:
            return
        for m in history[-40:]:
            role = "user" if m.get("role") == "user" else "pet"
            self.append(role, str(m.get("content", "")))
