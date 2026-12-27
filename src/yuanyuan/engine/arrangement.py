"""A draft-only desktop map, using the same work area and anchors as the pet."""
from dataclasses import replace

from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QWidget)

from .floorplan import ITEMS, anchors, bounds, enabled, paint_item


class Board(QWidget):
    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self.selected = "bed"
        self.offset = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("桌面缩略图，方向键移动选中的家具")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setMinimumSize(420, 180)

    def area(self):
        size = self.dialog.geo.size().scaled(self.width()-16, self.height()-16,
                                             Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRect(QPoint(), size)
        rect.moveCenter(self.rect().center())
        return rect

    def mapping(self):
        geo, area = self.dialog.geo, self.area()
        scale = area.width()/geo.width()
        pts = anchors(geo, self.dialog.pet_width, self.dialog.draft)
        return {k: area.topLeft()+(pt-geo.topLeft())*scale for k, pt in pts.items()
                if enabled(self.dialog.draft, k)}, scale*self.dialog.pet_width/161

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = self.area()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#e2eee7"))
        p.drawRoundedRect(area, 12, 12)
        p.setPen(QPen(QColor("#bed6c9"), 2))
        for x in range(area.left()+15, area.right(), 20):
            for y in range(area.top()+15, area.bottom(), 20):
                p.drawPoint(x, y)
        pts, scale = self.mapping()
        for key, pt in pts.items():
            paint_item(p, self.dialog.draft, key, pt, scale, full=self.dialog.corner.full(key))
        p.setPen(QPen(QColor("#256958"), 2, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(bounds(self.selected, pts[self.selected], scale).adjusted(-3,-3,3,3), 7, 7)

    def place(self, pt):
        area = self.area()
        pos = pt-area.topLeft()
        uv = (max(0., min(1., pos.x()/area.width())), max(0., min(1., pos.y()/area.height())))
        draft = self.dialog.draft
        self.dialog.change(replace(draft, positions={**draft.positions, self.selected: uv}))

    def mousePressEvent(self, event):
        pt = event.position().toPoint()
        if event.button() != Qt.MouseButton.LeftButton or not self.area().contains(pt):
            return
        pts, scale = self.mapping()
        self.dialog.remember()
        self.offset = QPoint()
        for key in reversed(pts):
            if bounds(key, pts[key], scale).adjusted(-4,-4,4,4).contains(pt):
                self.dialog.select(key)
                self.offset = pt-pts[key]
                break
        else:
            self.place(pt)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.offset is not None:
            self.place(event.position().toPoint()-self.offset)

    def mouseReleaseEvent(self, event):
        if self.offset is not None:
            pt = event.position().toPoint()-self.offset
            if pt != self.mapping()[0][self.selected]:
                self.place(pt)
            self.offset = None
            self.dialog.finish()
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def keyPressEvent(self, event):
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                 Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if event.key() not in steps:
            return super().keyPressEvent(event)
        self.dialog.remember()
        self.place(self.mapping()[0][self.selected]+QPoint(*steps[event.key()]))
        self.dialog.finish()


class Arrangement(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("自由摆放")
        self.corner = parent.corner
        self.geo = parent.corner.pet._current_geo()
        self.pet_width = parent.corner.pet.width()
        self.draft = parent.draft
        self.history = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,16)
        layout.setSpacing(10)
        title = QLabel("自由摆放")
        title.setObjectName("title")
        layout.addWidget(title)
        layout.addWidget(QLabel("拖动家具，或选中后点空白处移动。方向键微调，返回后点「保存布置」生效。"))
        self.board = Board(self)
        layout.addWidget(self.board, 1)
        choices = QHBoxLayout()
        layout.addLayout(choices)
        group = QButtonGroup(self)
        self.buttons = {}
        for key, label in ITEMS.items():
            if enabled(self.draft, key):
                b = QPushButton(label)
                b.setAutoDefault(False)
                b.setCheckable(True)
                b.clicked.connect(lambda _, k=key: self.select(k))
                group.addButton(b)
                self.buttons[key] = b
                choices.addWidget(b)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.undo = QPushButton("撤销")
        self.reset = QPushButton("恢复默认")
        self.apply = QPushButton("使用此摆放")
        self.apply.setObjectName("apply")
        cancel = QPushButton("取消")
        self.undo.clicked.connect(lambda: self.change(self.history.pop()))
        self.reset.clicked.connect(self.restore)
        self.apply.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        actions.addWidget(self.undo)
        actions.addWidget(self.reset)
        actions.addStretch()
        actions.addWidget(cancel)
        actions.addWidget(self.apply)
        self.apply.setDefault(True)
        self.resize(min(800,self.geo.width()-40), min(610,self.geo.height()-70))
        self.change(self.draft)
        self.select("bed")

    def select(self, key):
        self.board.selected = key
        self.buttons[key].setChecked(True)
        self.board.setFocus()
        self.board.update()

    def change(self, draft):
        self.draft = draft
        self.undo.setEnabled(bool(self.history))
        self.reset.setEnabled(bool(draft.positions))
        self.board.update()

    def remember(self):
        self.history = self.history[-49:]+[self.draft]

    def finish(self):
        if self.history and self.history[-1] == self.draft:
            self.history.pop()
        self.change(self.draft)

    def restore(self):
        self.remember()
        self.change(replace(self.draft, positions={}))
