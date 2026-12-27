"""Try on a local outfit without touching the live animation or save until Apply."""
from dataclasses import replace
import sqlite3

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QButtonGroup, QScrollArea, QWidget)

from .motion import CLIPS, GESTURES
from .clothes import BODY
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
                padding:8px 6px; font-size:13px; color:#574639;}
            QPushButton:hover {background:#ede5d8;}
            QPushButton:checked {background:#e2efe5; border:1px solid #397565;
                color:#244f40; font-weight:bold;}
            QPushButton:focus {border:2px solid #ad7542; padding:7px 5px;}
            QLabel#hint {color:#567169; font-size:12px;}
            QLabel#label {font-size:14px; font-weight:bold;}
            QPushButton#angle {background:#f1f4ed; color:#305e51;}
            QPushButton#angle:checked {background:#376658; color:white;}
            QPushButton#apply {background:#305e51; color:white; font-weight:bold;}
            QPushButton#apply:hover {background:#204638;}
            QPushButton:disabled, QPushButton#apply:disabled {color:#8e897e; background:#efece5;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)

        def row(parent=layout):
            box = QHBoxLayout()
            box.setSpacing(7)
            parent.addLayout(box)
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
        screen = self.screen().availableGeometry()
        compact = screen.width() < 770
        if compact:
            layout.setContentsMargins(14, 12, 14, 12)
            layout.setSpacing(6)
            self.setStyleSheet(self.styleSheet() + """
                QPushButton { padding:5px 4px; }
                QPushButton:focus { padding:4px 3px; }
            """)
        sections = QVBoxLayout() if compact else QHBoxLayout()
        sections.setSpacing(14 if compact else 24)
        content = QWidget()
        content.setLayout(sections)
        sections.setContentsMargins(0, 0, 0, 0)
        preview, options = QVBoxLayout(), QVBoxLayout()
        preview.setSpacing(5 if compact else 9)
        options.setSpacing(5 if compact else 7)
        sections.addLayout(preview)
        sections.addLayout(options)
        self.stage = QLabel()
        self.stage.setObjectName("stage")
        self.stage.setAccessibleName("穿搭预览")
        height = max(112, min(185, screen.height()-510)) if compact else 236
        self.stage.setFixedHeight(height)
        self.stage.setMinimumWidth(304)
        self.stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.addWidget(self.stage)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        self.poses = {}
        self.pose_group = QButtonGroup(self)
        for group in ({"front": "正面", "side": "侧身", "run": "小跑", "sleep": "小睡"},
                      dict(list(GESTURES.items())[:3]), dict(list(GESTURES.items())[3:])):
            controls = row(preview)
            for key, name in group.items():
                b = button(controls, name, lambda _, k=key: self.play(k))
                b.setAccessibleName("试穿预览 · " + name)
                b.setCheckable(True)
                b.setObjectName("angle")
                self.pose_group.addButton(b)
                self.poses[key] = b
        self.poses["front"].setChecked(True)
        self.buttons = {}
        for slot, title, choices in [("body", "小衣服", BODY), ("fabric", "衣服配色", DYES),
                                     ("head", "头饰", HEAD), ("neck", "颈饰", NECK),
                                     ("dye", "配饰颜色", DYES)]:
            label = QLabel(title)
            label.setObjectName("label")
            if compact:
                line = row(options)
                label.setFixedWidth(64)
                line.addWidget(label)
            else:
                options.addWidget(label)
                line = row(options)
            group = QButtonGroup(self)
            for key, item in choices.items():
                name = item[0] if choices is DYES else item
                b = button(line, name, lambda _, s=slot, k=key: self.choose(s, k))
                if choices is DYES:
                    swatch = QPixmap(13, 13)
                    swatch.fill(QColor(item[1]))
                    b.setIcon(QIcon(swatch))
                b.setAccessibleName(title + " · " + name)
                b.setCheckable(True)
                group.addButton(b)
                self.buttons[slot, key] = b
        hint = QLabel("等缘缘坐好，在桌宠脸上左右轻扫，试试摸摸她。")
        hint.setObjectName("hint")
        options.addWidget(hint)
        content.ensurePolished()
        if screen.height() < (710 if compact else 600) or content.minimumSizeHint().height() > screen.height()-200:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget {background:#fffcf6;}")
            scroll.setWidget(content)
            scroll.setFixedHeight(max(145, screen.height()-196))
            layout.addWidget(scroll)
        else:
            layout.addWidget(content)
        self.status = QLabel()
        layout.addWidget(self.status)
        footer = row()
        self.reset = button(footer, "恢复原装", lambda: self.update_draft(Outfit()))
        footer.addStretch()
        self.cancel = button(footer, "取消", self.reject)
        self.apply = button(footer, "穿上这套", self.save)
        self.apply.setObjectName("apply")
        self.setMinimumWidth(min(448, screen.width()-12) if compact else 736)
        self.frame = ("idle", 0)
        self.update_draft(current)
        self.adjustSize()

    def choose(self, slot, key):
        if self.frame[0] == "sleep" and slot in ("neck", "dye"):
            self.play("front")
        self.update_draft(replace(self.draft, **{slot: key}))

    def update_draft(self, outfit):
        self.draft = outfit
        for dye in DYES:
            self.buttons["fabric", dye].setEnabled(bool(outfit.body))
            self.buttons["dye", dye].setEnabled(bool(outfit.head or outfit.neck))
        for (slot, key), b in self.buttons.items():
            b.setChecked(getattr(outfit, slot) == key)
        self.reset.setEnabled(outfit != Outfit())
        self.apply.setEnabled(outfit != self.current)
        if outfit != self.current:
            self.status.setText("正在试穿 · 取消可保留原搭配")
        else:
            self.status.setText("当前穿搭 · 选择动作查看效果")
        self.draw()

    def play(self, key):
        self.timer.stop()
        self.poses[key].setChecked(True)
        still = {"sleep": ("sleep", 0), "front": ("idle", 0), "side": ("walk", 0)}
        if key in still:
            self.frame = still[key]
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
        else:
            self.poses["front"].setChecked(True)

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
