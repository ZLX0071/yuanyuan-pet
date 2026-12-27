"""Try on a local outfit without touching the live animation or save until Apply."""
from dataclasses import replace
import sqlite3

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QButtonGroup)

from .motion import CLIPS, GESTURES
from .outfit import HEAD, NECK, DYES, Outfit, decorate


class Wardrobe(QDialog):
    def __init__(self, pack, current, commit):
        super().__init__()
        self.pack, self.current, self.commit = pack, current, commit
        self.setWindowTitle("缘缘的衣橱")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet("""
            QDialog {background:#fffcf6;}
            QLabel {color:#514339; font-size:13px;}
            QLabel#title {font-size:21px; font-weight:bold;}
            QLabel#stage {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 #edf4ec, stop:0.81 #e3eee5, stop:0.82 #d4e4d8, stop:1 #e2ebde);
                border-radius:20px;}
            QPushButton {border:1px solid #ebe4d9; border-radius:11px; background:#faf5ed;
                padding:7px 10px; font-size:13px; color:#574639;}
            QPushButton:hover {background:#ede5d8;}
            QPushButton:checked {background:#e2efe5; border:1px solid #397565;
                color:#244f40; font-weight:bold;}
            QPushButton:focus {border:2px solid #ad7542; padding:6px 9px;}
            QPushButton#apply {background:#305e51; color:white; font-weight:bold;}
            QPushButton#apply:hover {background:#204638;}
            QPushButton:disabled, QPushButton#apply:disabled {color:#8e897e; background:#efece5;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        def row():
            box = QHBoxLayout()
            box.setSpacing(7)
            layout.addLayout(box)
            return box

        def button(box, label, callback):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(callback)
            box.addWidget(b, 1)
            return b

        header = row()
        title = QLabel("今日穿搭")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel("缘缘   /   奶油卷毛"))
        self.stage = QLabel()
        self.stage.setObjectName("stage")
        self.stage.setFixedHeight(max(128, min(215, self.screen().availableGeometry().height()-395)))
        self.stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.stage)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        self.poses = {}
        controls = row()
        for key, name in {**GESTURES, "run": "小跑", "sleep": "小睡"}.items():
            self.poses[key] = button(controls, name, lambda _, k=key: self.play(k))
            self.poses[key].setAccessibleName("试穿预览 · " + name)
        self.buttons = {}
        for slot, title, options in [("head", "头饰", HEAD), ("neck", "颈饰", NECK),
                                      ("dye", "配色", DYES)]:
            line = row()
            line.addWidget(QLabel(title + "  "))
            group = QButtonGroup(self)
            for key, item in options.items():
                label = item[0] if slot == "dye" else item
                b = button(line, label, lambda _, s=slot, k=key: self.choose(s, k))
                if slot == "dye":
                    swatch = QPixmap(13, 13)
                    swatch.fill(QColor(item[1]))
                    b.setIcon(QIcon(swatch))
                b.setAccessibleName(title + " · " + label)
                b.setCheckable(True)
                group.addButton(b)
                self.buttons[slot, key] = b
        self.status = QLabel()
        layout.addWidget(self.status)
        footer = row()
        self.reset = button(footer, "恢复原装", lambda: self.update_draft(Outfit()))
        footer.addStretch()
        self.cancel = button(footer, "取消", self.reject)
        self.apply = button(footer, "穿上这套", self.save)
        self.apply.setObjectName("apply")
        self.setMinimumWidth(490)
        self.frame = ("idle", 0)
        self.update_draft(current)

    def choose(self, slot, key):
        if self.frame[0] == "sleep" and slot in ("neck", "dye"):
            self.frame = ("idle", 0)
        self.update_draft(replace(self.draft, **{slot: key}))

    def update_draft(self, outfit):
        self.draft = outfit
        for dye in DYES:
            self.buttons["dye", dye].setEnabled(bool(outfit.head or outfit.neck))
        for (slot, key), b in self.buttons.items():
            b.setChecked(getattr(outfit, slot) == key)
        self.reset.setEnabled(outfit != Outfit())
        self.apply.setEnabled(outfit != self.current)
        self.status.setText("正在试穿 · 取消可保留原搭配" if outfit != self.current
                            else "当前穿搭 · 点上方动作看看效果")
        self.draw()

    def play(self, key):
        self.timer.stop()
        if key == "sleep":
            self.frame = ("sleep", 0)
            self.draw()
            return
        steps = CLIPS.get(key)
        if key == "run":
            steps = [("run", i, 70) for i in range(12)] * 3
        self.steps = iter(steps)
        self.advance()

    def advance(self):
        state, idx, duration = next(self.steps, ("idle", 0, 0))
        self.frame = (state, idx)
        self.draw()
        if duration:
            self.timer.start(duration)

    def draw(self):
        state, idx = self.frame
        pm = QPixmap(str(self.pack.states[state].frame_paths[idx]))
        pm = decorate(pm, state, idx, self.draft)
        ratio = self.devicePixelRatioF()
        pm = pm.scaledToHeight(round((self.stage.height()-4) * ratio), Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(ratio)
        self.stage.setPixmap(pm)

    def save(self):
        try:
            self.commit(self.draft)
        except (sqlite3.Error, OSError):
            self.status.setText("未能保存，原搭配已保留。请检查磁盘空间和写入权限后重试。")
            return
        self.accept()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)
