"""Local-only furniture preview. Nothing moves or persists until Apply."""
from dataclasses import replace
import sqlite3

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)

from .corner import MODES, SIDES, THEMES, furniture
from .outfit import decorate


class CornerDialog(QDialog):
    def __init__(self, corner, outfit):
        super().__init__()
        self.setWindowTitle("缘缘的生活角")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.corner = corner
        self.draft = corner.settings
        frame = corner.pet.pack.states["sleep"].frame_paths[0]
        self.dog = decorate(QPixmap(str(frame)), "sleep", 0, outfit)
        self.setStyleSheet("""
            QDialog {background:#fffcf6;}
            QLabel,QCheckBox {color:#594737;font-size:13px;}
            QLabel#title {font-size:21px; font-weight:600;}
            QLabel#scene {border-radius:18px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,
                stop:0 #edf4ec,stop:0.75 #e1eee8,stop:0.76 #d4e5dc,stop:1 #deeae1);}
            QLabel#note {font-size:12px; color:#44695e;}
            QPushButton {color:#574639;background:#faf4eb;border:1px solid #ebe1d6;
                padding:7px 9px;font-size:13px;border-radius:10px;}
            QPushButton:hover {background:#efe6d8;}
            QPushButton:checked {background:#e1efe5;color:#244f40;border-color:#3d7563;}
            QPushButton:focus {border:2px solid #b47d46;padding:6px 8px;}
            QPushButton#apply {background:#305e51;color:white;font-weight:bold;}
            QPushButton#apply:hover {background:#24493f;}
            QPushButton:disabled, QCheckBox:disabled {color:#9e978d;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        def row():
            line = QHBoxLayout()
            line.setSpacing(7)
            layout.addLayout(line)
            return line

        header = row()
        title = QLabel("缘缘的生活角")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel("家具不挡鼠标"))
        self.scene = QLabel()
        self.scene.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scene.setAccessibleName("小窝与玩具预览")
        self.scene.setObjectName("scene")
        self.scene.setFixedHeight(max(94, min(170, self.screen().availableGeometry().height()-406)))
        layout.addWidget(self.scene)
        self.buttons = {}
        for key, title, choices in (("mode", "显示", MODES), ("side", "位置", SIDES),
                                     ("theme", "布艺", THEMES)):
            line = row()
            line.addWidget(QLabel(title + "  "))
            group = QButtonGroup(self)
            for value, label in choices.items():
                b = QPushButton(label)
                b.setAccessibleName(title + " · " + label)
                b.setAutoDefault(False)
                b.setCheckable(True)
                b.setChecked(getattr(self.draft, key) == value)
                b.clicked.connect(lambda _, k=key, v=value: self.choose(k, v))
                group.addButton(b)
                line.addWidget(b, 1)
                self.buttons[key, value] = b
        line = row()
        self.checks = {}
        for key, label in (("rug", "小地毯"), ("toy", "玩具"), ("autoplay", "闲时自己追球")):
            check = QCheckBox(label)
            check.setChecked(getattr(self.draft, key))
            check.toggled.connect(lambda on, k=key: self.choose(k, on))
            self.checks[key] = check
            line.addWidget(check)
        self.note = QLabel()
        self.note.setObjectName("note")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(38)
        layout.addWidget(self.note)
        footer = row()
        self.cancel = QPushButton("取消")
        self.cancel.clicked.connect(self.reject)
        self.apply = QPushButton("保存布置")
        self.apply.setObjectName("apply")
        self.apply.clicked.connect(self.save)
        self.apply.setDefault(True)
        footer.addWidget(self.cancel)
        footer.addWidget(self.apply, 2)
        self.setMinimumWidth(432)
        self.preview()

    def choose(self, name, value):
        self.draft = replace(self.draft, **{name: value})
        self.preview()

    def preview(self):
        settings = self.draft
        active = settings.mode != "off"
        for (slot, _), button in self.buttons.items():
            button.setEnabled(active or slot == "mode")
        for key, check in self.checks.items():
            check.setEnabled(active and (key != "autoplay" or settings.toy))
        text = {"auto": "回窝和自主追球时展开，离开后自动收起。",
                "pin": "生活角留在屏幕底部。专注、静默或全屏时会收起。",
                "off": "收起家具并停止自主回窝和追球，保留你的布置。"}[settings.mode]
        if active:
            text += "\n" + ("关闭自由散步后，只能手动回窝或玩球。"
                            if self.corner.pet.sm.roaming else "当前为原地陪伴，开启自由散步后才会自己出发。")
        self.note.setText(text)
        img = QPixmap(780, 360)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(3, 3)
        p.translate(0, 18)
        if active:
            furniture(p, settings, True)
        cx = (100 if settings.side == "left" else 160) if active else 130
        p.drawPixmap(QRectF(cx-80.5, -50 if active else -31, 161, 127),
                     self.dog, QRectF(self.dog.rect()))
        p.end()
        ratio = self.devicePixelRatioF()
        img = img.scaledToHeight(round(self.scene.height()*ratio), Qt.TransformationMode.SmoothTransformation)
        img.setDevicePixelRatio(ratio)
        self.scene.setPixmap(img)

    def save(self):
        try:
            if self.draft != self.corner.settings:
                self.corner.commit(self.draft)
        except (sqlite3.Error, OSError):
            self.note.setText("未能保存，原布置已保留。请检查磁盘空间或写入权限后重试。")
            return
        self.accept()
