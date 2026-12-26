"""我的记事管理窗（P0-2）：列表 + 完成/删除。"""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QScrollArea, QMessageBox, QDialog, QLabel, QPushButton, QVBoxLayout, QWidget, QHBoxLayout


from .theme import STYLE


class NotesDialog(QDialog):
    """ctx: get_notes() -> list[dict]  on_done(id)  on_delete(id)"""

    def __init__(self, ctx: dict, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("我的记事 · 缘缘帮你记着")
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE)
        self.resize(580, 410)
        self.setMinimumWidth(540)
        layout = QVBoxLayout(self)
        self.heading = QLabel()
        self.heading.setObjectName("heading")
        layout.addWidget(self.heading)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll)
        close = QPushButton("关闭")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._sync)
        self.timer.start(1000)

    def _sync(self):
        if self.isVisible() and self.ctx["get_notes"]() != self._snapshot:
            self.refresh()

    def refresh(self) -> None:
        offset = self.scroll.verticalScrollBar().value()
        previous = self.scroll.takeWidget()
        if previous:
            previous.deleteLater()
        items = QWidget()
        items.setObjectName("listBody")
        items.setStyleSheet("QWidget#listBody {background:transparent}")
        self.root = QVBoxLayout(items)
        self.root.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(items)
        notes = self.ctx["get_notes"]()
        self._snapshot = [n.copy() for n in notes]
        notes = sorted(notes, key=lambda n: not n.get("awaiting_done"))
        self.heading.setText(f"我的记事  ·  {len(notes)}")
        if not notes:
            empty = QLabel("（现在没有待办的记事哦——对缘缘说\"记一下…\"就能添加）")
            empty.setWordWrap(True)
            self.root.addWidget(empty)
        for n in notes:
            row = QWidget()
            row.setObjectName("note")
            row.setStyleSheet("QWidget#note { background:#fffdfa; border-radius:10px; }")
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 10, 10, 10)
            status = "已提醒" if n.get("awaiting_done") else "提醒"
            text = QLabel(n["text"] + (f"\n{status}  {n['due']}" if n.get("due") else ""))
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setWordWrap(True)
            btn_done = QPushButton("完成")
            btn_done.setObjectName("primary")
            btn_del = QPushButton("删除")
            btn_done.setAutoDefault(False)
            btn_del.setAutoDefault(False)
            btn_done.clicked.connect(lambda _=False, i=n["id"]: self._act("on_done", i))
            btn_del.clicked.connect(lambda _=False, i=n["id"]: self._act("on_delete", i))
            h.addWidget(text, 1)
            text.setMinimumHeight(text.heightForWidth(180))
            if "on_snooze" in self.ctx:
                later = QPushButton("10 分钟后提醒")
                later.setAutoDefault(False)
                later.clicked.connect(lambda _=False, i=n["id"]: self._act("on_snooze", i))
                h.addWidget(later)
            h.addWidget(btn_done)
            h.addWidget(btn_del)
            self.root.addWidget(row)
        self.scroll.verticalScrollBar().setValue(offset)

    def _act(self, key: str, note_id: str) -> None:
        if key == "on_delete" and QMessageBox.question(
                self, "删除记事", "删除这条记事及其提醒？", QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.ctx[key](note_id)
        self.refresh()
