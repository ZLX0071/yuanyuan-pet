"""Shared quick refill control for the companion panel and living corner."""
import sqlite3

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QPushButton

from .bowls import draw_bowl


class SupplyButton(QPushButton):
    def __init__(self, kind, corner, feedback):
        super().__init__()
        self.kind, self.corner, self.feedback = kind, corner, feedback
        self.label, self.verb = ("饭盆", "添粮") if kind == "food" else ("水碗", "加水")
        self.setFixedHeight(34)
        self.setAutoDefault(False)
        self.clicked.connect(self.refill)
        self.refresh()

    def refresh(self):
        self.full = self.corner.full(self.kind)
        eating = self.corner.meal == self.kind
        state = ("进食中" if self.kind == "food" else "喝水中") if eating else (
            "已满" if self.full else "空")
        self.caption = self.label + " · " + state
        self.setEnabled(not eating and not self.full)
        self.setAccessibleName(self.caption + ("，" + self.verb if self.isEnabled() else ""))
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
        self.setToolTip("每碗一份，立即保存。缘缘饿了或渴了才会去吃喝。")
        self.update()

    def refill(self):
        try:
            if self.corner.refill(self.kind):
                settings = self.corner.settings
                ready = (settings.automatic and settings.bowls and settings.mode != "off"
                         and self.corner.pet.sm.roaming and self.corner.allowed()
                         and self.corner.life.available_need() == self.kind)
                if ready:
                    action = "吃饭" if self.kind == "food" else "喝水"
                    self.feedback("添好啦，收起面板我就去"+action+"。")
                else:
                    self.feedback(self.label+"添满啦！")
        except (sqlite3.Error, OSError):
            self.feedback("补给未保存，请检查存档。")
        self.refresh()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        food = self.kind == "food"
        ink = QColor("#8c472a" if food else "#235e78")
        p.setPen(QPen(ink, 1.6) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor("#fff0dd" if food else "#e2f2f7"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1), 10, 10)
        p.save()
        p.translate(23, 25)
        p.scale(.68, .68)
        draw_bowl(p, self.kind, full=self.full)
        p.restore()
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(ink)
        p.drawText(self.rect().adjusted(44,0,-3,0), Qt.AlignmentFlag.AlignVCenter, self.caption)
        if self.isEnabled():
            r = QRectF(self.width()-51, 5, 45, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ink.lighter(120) if self.underMouse() else ink)
            p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor("#ffffff"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.verb)
