"""聊天气泡 + 输入条（T4.2 MVP）：置顶无边框小窗，风格与宠物一致。"""

from __future__ import annotations

import sys

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from .companion import AnchoredTool, anchored_position

_STYLE = """
    background-color: #FFFBF5;
    color: #3C2D28;
    border: 1px solid #D6C3AA;
    border-radius: 12px;
    padding: 6px 10px;
    font-size: 12px;
"""


class Bubble(AnchoredTool):
    """对话气泡：show_text(text, seconds)；seconds=None 表示停留到下一条。"""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.anchor = None
        self._label = QLabel(self)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setWordWrap(True)
        self._label.setMaximumWidth(300)
        self._label.setStyleSheet(_STYLE)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(lambda: self._fade_to(0.))
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._fade_finished)

    def _fade_to(self, target):
        self._fade.stop()
        if QGuiApplication.platformName() == "offscreen":
            if target == 0.:
                self.hide()
            return
        self._fade.setDuration(140 if target else 180)
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(target)
        self._fade.start()

    def _fade_finished(self):
        if not self._fade.endValue():
            self.hide()

    def hideEvent(self, event):
        self._hide_timer.stop()
        self._fade.stop()
        super().hideEvent(event)

    def show_text(self, text: str, seconds: float | None = 12.0) -> None:
        if self.anchor and not self.anchor.isVisible():
            return
        self._label.setText(text)
        self._label.ensurePolished()
        self._label.setWordWrap(False)
        self._label.setMinimumWidth(0)
        self._label.setMaximumWidth(16777215)
        natural = self._label.sizeHint()
        if natural.width() <= 300:
            self._label.resize(natural.width() + 4, natural.height() + 4)
        else:
            self._label.setWordWrap(True)
            self._label.setFixedWidth(300)
            self._label.resize(300, self._label.heightForWidth(300) + 8)
        self.resize(self._label.size())
        if self.anchor:
            self.place_above(self.anchor.frameGeometry())
        if not self.isVisible() and QGuiApplication.platformName() != "offscreen":
            self.setWindowOpacity(.15)
        self.show()
        self.raise_()
        self._fade_to(1.)
        if self.anchor:
            QTimer.singleShot(0, self._realign)
        if seconds:
            self._hide_timer.start(int(seconds * 1000))
        else:
            self._hide_timer.stop()

    def _realign(self):
        if self.isVisible() and self.anchor:
            self.place_above(self.anchor.frameGeometry())

    def place_above(self, anchor) -> None:
        """锚在某个窗口（宠物）上方居中"""
        self.at_anchor(anchor, self._label.size())


class ChatInput(QWidget):
    """迷你输入条：回车或按钮发送；Esc 关闭。"""

    send_requested = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._edit = QLineEdit(self)
        self._edit.setPlaceholderText("跟缘缘说点什么…（回车发送，Esc 关闭）")
        self._edit.setFixedWidth(260)
        self._edit.setStyleSheet(_STYLE)
        btn = QPushButton("发送", self)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("background-color:#EEDCB8; color:#3C2D28; border:1px solid #D6C3AA;"
                          "border-radius:8px; padding:6px 12px; font-size:13px;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._edit)
        layout.addWidget(btn)
        self._edit.returnPressed.connect(self._send)
        btn.clicked.connect(self._send)

    def _send(self) -> None:
        text = self._edit.text().strip()
        if text:
            self._edit.clear()
            self.send_requested.emit(text)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def focus(self) -> None:
        self.show()
        self.raise_()
        self._edit.setFocus()

    def place_above(self, anchor) -> None:
        self.move(*anchored_position(anchor, self.size()))
