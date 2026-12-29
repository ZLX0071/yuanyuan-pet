"""Try on a local outfit without touching the live animation or save until Apply."""
from dataclasses import replace
import sqlite3

from PyQt6.QtCore import Qt, QTimer, QSize
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QButtonGroup, QScrollArea, QWidget,
                             QComboBox, QToolButton, QSizePolicy)

from .looks import FAVORITES, LOOKS, change_favorite, describe, favorites
from . import rig
from .inbetweens import half_step
from .motion import CLIPS, EXPRESSIONS, GESTURES
from .portrait import paint_portrait
from .clothes import BODY
from .outfit import HEAD, NECK, DYES, Outfit, decorate


class Wardrobe(QDialog):
    def __init__(self, pack, current, commit, save=None):
        super().__init__()
        self.pack, self.current, self.commit = pack, current, commit
        self.store = save
        self.setWindowTitle("缘缘的衣橱")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet("""
            QDialog {background:#fffcf6;}
            QLabel {color:#514339; font-size:13px;}
            QComboBox {color:#514339; background:#faf5ed; border:1px solid #ebe4d9;
                border-radius:10px; min-height:32px; padding:0 5px; font-size:13px;}
            QComboBox:focus {border-color:#ad7542;}
            QComboBox QAbstractItemView {color:#514339; background:#fffcf6;
                selection-background-color:#376658; selection-color:white;}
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
        header.addWidget(QLabel("缘缘   /   " + rig.active.LABEL))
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
        # Measure with the dialog's font and button padding before sizing the viewport.
        content = QWidget(self)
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
                      dict(list(GESTURES.items())[:4]), dict(list(GESTURES.items())[4:8]),
                      {key: GESTURES[key] for key in EXPRESSIONS}):
            controls = row(preview)
            for key, name in group.items():
                b = button(controls, name, lambda _, k=key: self.play(k))
                b.setAccessibleName("试穿预览 · " + name)
                b.setCheckable(True)
                b.setObjectName("angle")
                self.pose_group.addButton(b)
                self.poses[key] = b
        self.poses["front"].setChecked(True)
        self.thumbnail = QPixmap(str(pack.states["idle"].frame_paths[0]))
        self.looks = {}
        heading = QLabel("精选套装")
        heading.setObjectName("label")
        options.addWidget(heading)
        columns = 3 if screen.width() < 940 else 6
        for index, (key, (name, outfit, tint)) in enumerate(LOOKS.items()):
            if index % columns == 0:
                cards = row(options)
            card = QToolButton()
            card.setObjectName("look_" + key)
            card.setText(name)
            card.setIcon(self.icon(outfit))
            if columns == 3 and not compact:
                card.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                card.setIconSize(QSize(44, 35))
            else:
                card.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                card.setIconSize(QSize(66, 52) if compact else QSize(88, 69))
            card.setMinimumWidth(card.fontMetrics().horizontalAdvance(name) + 16)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setCheckable(True)
            card.setAccessibleName("试穿套装 · " + name)
            card.setToolTip(describe(outfit))
            card.setStyleSheet("""
                QToolButton {background:%s; color:#514339; font-size:13px;
                    border:2px solid transparent; border-radius:12px; padding:3px 0;}
                QToolButton:hover, QToolButton:focus {border-color:#ba8b55;}
                QToolButton:checked {border-color:#397565; color:#244f40; font-weight:bold;}
            """ % tint)
            card.clicked.connect(lambda _, o=outfit: self.try_on(o))
            cards.addWidget(card, 1)
            self.looks[key] = card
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
            for index, (key, item) in enumerate(choices.items()):
                if compact and slot == "body" and index == 3:
                    line = row(options)
                    line.addSpacing(64)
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
        if save is not None:
            shelf = row(preview)
            label = QLabel("本机收藏")
            label.setObjectName("label")
            shelf.addWidget(label)
            shelf.addStretch()
            self.favorite = button(shelf, "收藏这套", self.add_favorite)
            self.favorite.setObjectName("favorite")
            actions = row(preview)
            self.collection = QComboBox()
            self.collection.setAccessibleName("本机收藏列表")
            self.collection.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.collection.setMinimumContentsLength(6)
            self.collection.setIconSize(QSize(40, 32))
            self.collection.currentIndexChanged.connect(self.selection_changed)
            actions.addWidget(self.collection, 4)
            self.recall = button(actions, "试穿", self.recall_favorite)
            self.remove = button(actions, "删除", self.delete_favorite)
            self.recall.setObjectName("recall")
            self.remove.setObjectName("remove")
            self.remove.setMinimumWidth(72)
            self.load_error = False
            try:
                items = favorites(save.get(FAVORITES, []))
            except (sqlite3.Error, OSError, ValueError):
                self.load_error = True
                items = []
            self.populate(items)
        content.ensurePolished()
        if screen.height() < (710 if compact else 600) or content.minimumSizeHint().height() > screen.height()-200:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget {background:#fffcf6;}")
            scroll.setWidget(content)
            margins = layout.contentsMargins()
            available = screen.width() - margins.left() - margins.right() - 12
            scroll.setMinimumWidth(min(available, content.minimumSizeHint().width() + 20))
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
        # adjustSize caps the initial width at two thirds of the screen. Keep
        # the viewport inside the dialog even on a short, 1024-wide desktop.
        baseline = min(448, screen.width()-12) if compact else 736
        self.setMinimumWidth(max(baseline, layout.minimumSize().width()))
        self.frame = ("idle", 0)
        self.update_draft(current)
        self.adjustSize()

    def icon(self, outfit):
        image = decorate(self.thumbnail, "idle", 0, outfit)
        return QIcon(image.scaledToHeight(144, Qt.TransformationMode.SmoothTransformation))

    def try_on(self, outfit):
        self.update_draft(outfit)
        self.play("front")

    def populate(self, items):
        self.items = items
        self.collection.clear()
        for outfit in items:
            name = next((name for name, look, _ in LOOKS.values() if look == outfit),
                        describe(outfit).split(" · ")[0])
            self.collection.addItem(self.icon(outfit), name)
            self.collection.setItemData(self.collection.count()-1, describe(outfit), Qt.ItemDataRole.ToolTipRole)
        if not items:
            self.collection.addItem("读取失败" if self.load_error else "暂无收藏")
        for widget in (self.collection, self.recall, self.remove):
            widget.setEnabled(bool(items))
        self.disarm()

    def disarm(self):
        self.remove.setText("删除")
        self.pending = None

    def selection_changed(self, index):
        self.disarm()
        self.collection.setToolTip(self.collection.currentData(Qt.ItemDataRole.ToolTipRole) or "")
        if index >= 0 and hasattr(self, "status") and self.items:
            self.status.setText("所选收藏 · " + self.collection.toolTip())

    def add_favorite(self):
        self.persist(self.draft, False)

    def recall_favorite(self):
        self.try_on(self.items[self.collection.currentIndex()])

    def delete_favorite(self):
        outfit = self.items[self.collection.currentIndex()]
        if self.pending != outfit:
            self.pending = outfit
            self.remove.setText("确认删除")
            self.status.setText("再点一次删除所选收藏，当前穿搭不变")
            return
        self.persist(outfit, True)

    def persist(self, outfit, remove):
        self.disarm()
        try:
            items = change_favorite(self.store, outfit, remove)
        except (sqlite3.Error, OSError, ValueError):
            self.status.setText("收藏未能更新，请检查本机存档后重试")
            return
        self.populate(items)
        self.update_draft(self.draft)
        self.status.setText("已删除收藏，当前穿搭不变" if remove else "已收藏到本机，取消试穿也会保留")

    def choose(self, slot, key):
        if self.frame[0] == "sleep" and slot in ("neck", "dye"):
            self.play("front")
        self.update_draft(replace(self.draft, **{slot: key}))

    def update_draft(self, outfit):
        self.draft = outfit
        for key, card in self.looks.items():
            card.setChecked(LOOKS[key][1] == outfit)
        if self.store is not None:
            self.disarm()
            saved = outfit in self.items
            self.favorite.setEnabled(not saved and not self.load_error)
            self.favorite.setText("已收藏" if saved else "收藏这套")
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
        self._expression = EXPRESSIONS.get(key, "")
        still = {"sleep": ("sleep", 0), "front": ("idle", 0), "side": ("walk", 0)}
        if key in still:
            self.frame = still[key]
            self.draw()
            return
        steps = CLIPS.get(key)
        if key == "run":
            steps = [("run", i, 35) for i in range(24)] * 3
        self.steps = iter(steps)
        self.advance()

    def advance(self):
        state, idx, duration = next(self.steps, ("idle", 0, 0))
        if not duration:
            self._expression = ""
        self.frame = (state, idx)
        self.draw()
        if duration:
            self.timer.start(duration)
        else:
            self.poses["front"].setChecked(True)

    def draw(self):
        state, idx = self.frame
        middle = state == "run" and idx % 2
        if state == "run":
            idx //= 2
        pm = QPixmap(str(self.pack.states[state].frame_paths[idx]))
        pm = decorate(pm, state, idx, self.draft)
        if middle:
            pm = half_step(pm, state, idx)
        elif getattr(self, "_expression", "") and state in ("idle", "pet"):
            preview = QPixmap(pm.size())
            preview.fill(Qt.GlobalColor.transparent)
            p = QPainter(preview)
            p.translate(pm.width()/2, pm.height())
            paint_portrait(p, pm, state, idx, 0., expression=self._expression)
            p.end()
            pm = preview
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
