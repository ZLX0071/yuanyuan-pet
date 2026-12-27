"""Local furniture draft. Only explicit bowl refills take effect immediately."""
from dataclasses import replace
import sqlite3

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)

from .corner import MODES, SIDES, THEMES, furniture
from .outfit import decorate
from .arrangement import Arrangement
from .bowls import draw_bowl
from .supply_button import SupplyButton
from .floorplan import anchors, bounds, enabled, paint_item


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
            QLabel {color:#594737;font-size:13px;}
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
            QPushButton:disabled {color:#9e978d;}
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
        self.scene.setFixedHeight(max(94, min(170, self.screen().availableGeometry().height()-574)))
        layout.addWidget(self.scene)
        self.supplies = {}
        if corner.life:
            stock = row()
            stock.addWidget(QLabel("即时补给"))
            for kind in ("food", "water"):
                button = SupplyButton(kind, corner, self.report)
                self.supplies[kind] = button
                stock.addWidget(button, 1)
            corner.stock_changed.connect(self.preview)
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
        self.checks = {}
        for options in ((("rug", "小地毯"), ("toy", "玩具"), ("autoplay", "闲时追球")),
                        (("bowls", "饭盆和水碗"), ("automatic", "自主吃喝"))):
            line = row()
            for key, label in options:
                check = QPushButton()
                check.setAccessibleName(label)
                check.setCheckable(True)
                check.setAutoDefault(False)
                check.toggled.connect(lambda on, b=check, title=label: b.setText(
                    ("✓ " if on else "") + title))
                check.setText(label)
                check.setChecked(getattr(self.draft, key))
                check.toggled.connect(lambda on, k=key: self.choose(k, on))
                self.checks[key] = check
                line.addWidget(check, 1)
        seek = QPushButton()
        seek.setAccessibleName("空碗时主动求助")
        seek.setToolTip("饿了或渴了却没有饭水时，走到屏幕下方求助。两小时内最多一次。")
        seek.setAutoDefault(False)
        seek.setCheckable(True)
        seek.setText("空碗求助")
        seek.toggled.connect(lambda on: seek.setText(("✓ " if on else "")+"空碗求助"))
        seek.setChecked(self.draft.seek)
        seek.toggled.connect(lambda on: self.choose("seek", on))
        self.checks["seek"] = seek
        line.addWidget(seek, 1)
        self.arrange = QPushButton("自由摆放")
        self.arrange.setAutoDefault(False)
        self.arrange.clicked.connect(self.edit)
        line.addWidget(self.arrange, 1)
        social = row()
        social.addWidget(QLabel("陪伴"))
        for key, label, hint in (
                ("visits", "偶尔来找我", "在电脑前久未互动时，缘缘会来蹭蹭或叼球邀玩，每小时最多一次。"),
                ("welcome", "回来时迎接", "系统空闲至少十分钟后恢复活动时迎接。仅使用空闲时长。")):
            b = QPushButton()
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setAccessibleName(label)
            b.setToolTip(hint)
            b.setText(label)
            b.toggled.connect(lambda on, button=b, title=label: button.setText(("✓ " if on else "")+title))
            b.setChecked(getattr(self.draft, key))
            b.toggled.connect(lambda on, k=key: self.choose(k, on))
            social.addWidget(b, 1)
            self.checks[key] = b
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

    def edit(self):
        dialog = Arrangement(self)
        self.finished.connect(dialog.reject)
        if dialog.exec():
            self.draft = dialog.draft
            self.preview()
        dialog.deleteLater()

    def choose(self, name, value):
        if name == "side" and self.draft.side != value:
            self.draft = replace(self.draft, positions={
                k: (1-u, v) for k, (u, v) in self.draft.positions.items()})
        self.draft = replace(self.draft, **{name: value})
        self.preview()

    def report(self, message):
        self.note.setText(message)

    def preview(self):
        for button in self.supplies.values():
            button.refresh()
        settings = self.draft
        active = settings.mode != "off"
        for (slot, _), button in self.buttons.items():
            button.setEnabled(active or slot == "mode")
        for key, check in self.checks.items():
            check.setEnabled(active and (key != "autoplay" or settings.toy)
                             and (key != "automatic" or settings.bowls)
                             and (key != "seek" or (settings.bowls and settings.automatic)))
        self.arrange.setEnabled(active)
        text = {"auto": "回窝、追球或吃喝时展开，离开后自动收起。",
                "pin": "生活角保持显示。专注、静默或全屏时会收起。",
                "off": "收起家具并暂停自主活动，保留你的布置。"}[settings.mode]
        if active:
            text += "\n" + ("自主吃喝开启时，饱食或水分低于 30 会去找碗。"
                            if self.corner.pet.sm.roaming and settings.bowls and settings.automatic
                            else "可在陪伴面板喂食、喂水。" if self.corner.pet.sm.roaming else "当前为原地陪伴，开启自由散步后才会自己出发。")
        self.note.setText(text)
        img = QPixmap(1128, 486)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if settings.positions and active:
            pet = self.corner.pet
            geo = pet._current_geo()
            pts = anchors(geo, pet.width(), settings)
            # Crop unused desktop space. The placement editor still shows the full screen.
            scale = pet.width()/161
            area = bounds("bed", pts["bed"], scale).adjusted(0, -round(80*scale), 0, 0)
            for key, point in pts.items():
                if enabled(settings, key):
                    area = area.united(bounds(key, point, scale))
            area.adjust(-6, -4, 6, 5)
            factor = min(img.width()/area.width(), img.height()/area.height())
            p.translate((img.width()-area.width()*factor)/2, (img.height()-area.height()*factor)/2)
            p.scale(factor, factor)
            p.translate(-area.topLeft())
            for key, point in pts.items():
                if enabled(settings, key):
                    paint_item(p, settings, key, point, pet.width()/161, full=self.corner.full(key))
            p.translate(pts["bed"])
            p.scale(pet.width()/161, pet.width()/161)
            cx, bottom = 0, -23
        else:
            p.scale(3, 3)
            p.translate(0, 54)
            left = settings.side == "left"
            if active:
                if settings.bowls:
                    for x, kind in ((279, "food"), (339, "water")):
                        p.save()
                        p.translate(x if left else 376-x, 96)
                        draw_bowl(p, kind, full=self.corner.full(kind))
                        p.restore()
                p.translate((0 if left else 116) if settings.bowls else 58, 0)
                furniture(p, settings, True)
            cx, bottom = ((100 if left else 160), 77) if active else (188, 96)
        p.drawPixmap(QRectF(cx-80.5, bottom-127, 161, 127), self.dog, QRectF(self.dog.rect()))
        p.end()
        ratio = self.devicePixelRatioF()
        img = img.scaled(round(390*ratio), round(self.scene.height()*ratio),
                         Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        img.setDevicePixelRatio(ratio)
        self.scene.setPixmap(img)

    def done(self, result):
        if self.supplies:
            self.corner.stock_changed.disconnect(self.preview)
            self.supplies.clear()
        super().done(result)

    def save(self):
        try:
            if self.draft != self.corner.settings:
                self.corner.commit(self.draft)
        except (sqlite3.Error, OSError):
            self.note.setText("未能保存，原布置已保留。请检查磁盘空间或写入权限后重试。")
            return
        self.accept()
