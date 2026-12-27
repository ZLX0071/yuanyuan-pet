"""A small, explicitly opened sheet. No reminders or spontaneous memory bubbles."""
import sqlite3
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QWidget)
from .theme import STYLE
from ..life.pace import MODES, encore


class PaceDialog(QDialog):
    def __init__(self, portrait, book, current, apply, quiet, is_quiet, replay, version):
        super().__init__()
        self.setWindowTitle("缘缘 · 相处方式")
        self.setObjectName("sheet")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE + """
          #sheet QWidget#memory {background:#f3e6d3; border-radius:16px;}
          #sheet QLabel#description {color:#64554a; font-size:13px;}
          #sheet QLabel#edition {color:#736459; font-size:12px;}
          #sheet QPushButton:checked {background:#366859; color:white; border-color:#366859;}
          #sheet QPushButton:focus {border:2px solid #b15a30; padding:6px 12px;}
          #sheet QLabel#section {font-weight:600; font-size:15px;}
        """)
        self.resize(408, 460)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 16)
        box.setSpacing(10)

        def label(text, name, parent=box):
            item = QLabel(text)
            item.setObjectName(name)
            item.setWordWrap(True)
            parent.addWidget(item)
            return item

        def row(parent=box):
            line = QHBoxLayout()
            line.setSpacing(6)
            parent.addLayout(line)
            return line

        def button(line, text, slot=None):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if slot:
                b.clicked.connect(slot)
            line.addWidget(b)
            return b

        label("我们怎么相处", "heading")
        card = QWidget()
        card.setObjectName("memory")
        box.addWidget(card)
        top = QHBoxLayout(card)
        top.setContentsMargins(8, 8, 14, 8)
        picture = QLabel()
        ratio = self.devicePixelRatioF()
        hero = portrait.scaled(round(96 * ratio), round(94 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        hero.setDevicePixelRatio(ratio)
        picture.setPixmap(hero)
        top.addWidget(picture)
        story = QVBoxLayout()
        top.addLayout(story, 1)
        kind, line, action = encore(book)
        label(line, "story", story)
        self.again = None
        if kind:
            def play():
                if replay(kind):
                    self.accept()
                else:
                    self.note.setText("现在不方便一起玩，等空下来再试试吧。")
            play_row = row(story)
            self.again = button(play_row, action, play)
            play_row.addStretch()
        label("平时来找我", "section")
        choices = row()
        group = QButtonGroup(self)
        self.buttons = {}
        self.detail = label("", "description")
        self.detail.setMinimumHeight(54)

        def choose(mode):
            try:
                apply(mode)
            except (OSError, sqlite3.Error):
                self.buttons[self.selected].setChecked(True)
                self.note.setText("未能保存，仍沿用原设置。请检查存档。")
                return
            self.selected = mode
            self.detail.setText(MODES[mode][1])
            self.note.setText("已保存。生活角里关闭的互动仍保持关闭。")

        self.selected = current
        for mode, (title, _) in MODES.items():
            b = button(choices, title, lambda _, m=mode: choose(m))
            group.addButton(b)
            b.setCheckable(True)
            b.setChecked(current == mode)
            self.buttons[mode] = b
        self.detail.setText(MODES[current][1])
        label("暂时安静陪我", "section")
        times = row()
        self.times = {}

        def rest(minutes):
            quiet(bool(minutes), minutes)
            self.accept()

        for minutes in (15, 30, 60):
            self.times[minutes] = button(times, f"{minutes} 分钟", lambda _, m=minutes: rest(m))
        if is_quiet():
            self.times[0] = button(times, "结束", lambda: rest(0))
        self.note = label("安静期间提醒照常，可从陪伴面板提前结束。", "description")
        self.note.setMinimumHeight(36)
        box.addStretch()
        bottom = row()
        label(version, "edition", bottom)
        bottom.setStretch(0, 1)
        button(bottom, "完成", self.accept).setObjectName("primary")
