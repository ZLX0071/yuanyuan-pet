"""Local postcard preview. Draw onto fresh pixels to omit source image metadata."""
from PyQt6.QtCore import QIODevice, QPointF, QRect, QRectF, QSaveFile, Qt
from PyQt6.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics, QImage, QLinearGradient,
                         QPainter, QPainterPath, QPen, QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)

from .looks import describe
from .outfit import DYES, decorate

PAPER = "#fffaf0"
INK = "#244d49"


def meadow(p, portrait):
    p.save()
    frame = QPainterPath()
    frame.addRoundedRect(QRectF(60, 60, 716, 840), 24, 24)
    p.setClipPath(frame)
    sky = QLinearGradient(0, 60, 0, 600)
    sky.setColorAt(0, QColor("#87cbd6"))
    sky.setColorAt(1, QColor("#fff4ce"))
    p.fillPath(frame, sky)
    p.setPen(Qt.PenStyle.NoPen)

    def oval(x, y, rx, ry, color):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(x, y), rx, ry)

    oval(629, 194, 78, 78, "#ffdf89")
    for x, y in ((124, 206), (733, 280), (249, 134)):
        for dx, dy, r in ((-43, 0, 23), (0, -12, 35), (38, 1, 22)):
            oval(x+dx, y+dy, r, r, "#fffdf0")
        oval(x, y+10, 78, 15, "#fffdf0")
    oval(83, 690, 465, 249, "#92be95")
    oval(752, 760, 530, 341, "#72ac94")
    oval(340, 983, 910, 437, "#c3d889")
    oval(418, 714, 225, 38, "#a1bd74")
    p.drawPixmap(QRect(0, 118, 836, 660), portrait)
    for x, y, r in ((114, 620, 12), (178, 757, 17), (302, 828, 10),
                    (662, 710, 12), (719, 587, 10), (605, 811, 20), (96, 857, 22)):
        p.save()
        p.translate(x, y)
        p.rotate(x % 50)
        for _ in range(6):
            oval(0, -r, r*.55, r*.88, "#fffdf0")
            p.rotate(60)
        oval(0, 0, r*.64, r*.64, "#edaf47")
        p.restore()
    p.restore()


def stamp(p, color):
    p.save()
    p.translate(1260, 170)
    p.rotate(9)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawRect(-84, -96, 168, 192)
    p.setBrush(QColor(PAPER))
    for side in (-1, 1):
        for x in range(-72, 73, 24):
            p.drawEllipse(QPointF(x, side*96), 6, 6)
        for y in range(-84, 85, 24):
            p.drawEllipse(QPointF(side*84, y), 6, 6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(PAPER), 3))
    p.drawRect(-68, -80, 136, 160)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(PAPER))
    for x, y in ((-39, -10), (-15, -34), (15, -34), (39, -10)):
        p.drawEllipse(QPointF(x, y), 11, 16)
    for x, y in ((0, 13), (-15, 27), (15, 27)):
        p.drawEllipse(QPointF(x, y), 21, 20)
    p.restore()
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#99506a60"), 4))
    for y in (196, 214, 232):
        line = QPainterPath(QPointF(1006, y))
        line.cubicTo(1060, y-42, 1130, y+42, 1208, y)
        p.drawPath(line)
    p.restore()


def render_card(base, look, title, code):
    if base.isNull():
        raise ValueError("missing portrait")
    portrait = decorate(base, "idle", 0, look)
    accent = QColor(DYES[look.dye if look.head or look.neck else look.fabric][1])
    image = QImage(1440, 960, QImage.Format.Format_RGB32)
    image.fill(QColor(PAPER))
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)

    def line(text, y, size, color=INK, bold=False, mono=False):
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont) if mono else QFont()
        font.setBold(bold)
        font.setPixelSize(size)
        while QFontMetrics(font).horizontalAdvance(text) > 530 and font.pixelSize() > 20:
            font.setPixelSize(font.pixelSize()-1)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(838, y, text)

    try:
        p.setPen(Qt.PenStyle.NoPen)
        for x in range(-20, 1440, 72):
            p.setBrush(QColor("#528b86") if x % 144 == 52 else QColor("#db7964"))
            for y in (0, 942):
                p.drawPolygon(QPolygonF([QPointF(x+dx, y+dy) for dx, dy in
                                         ((16, 0), (56, 0), (40, 18), (0, 18))]))
        meadow(p, portrait)
        stamp(p, accent)
        line("缘缘的穿搭邮局", 136, 32, bold=True)
        line(title, 386, 74, bold=True)
        line(describe(look), 456, 30)
        p.setPen(QPen(QColor("#b3bfae"), 2, Qt.PenStyle.DashLine))
        p.drawLine(838, 515, 1368, 515)
        line("今天的好心情，分你一半。", 603, 36)
        line("穿搭分享码", 736, 28, bold=True)
        line(code, 806, 54, accent.darker(120), True, True)
        line("在缘缘桌宠的穿搭工坊输入，试穿同款。", 871, 26)
    finally:
        p.end()
    return image


def choose_png(parent):
    picker = QFileDialog(parent, "保存穿搭明信片")
    picker.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    picker.setNameFilter("PNG 图片 (*.png)")
    picker.setDefaultSuffix("png")
    picker.selectFile("缘缘穿搭明信片.png")
    path = picker.selectedFiles()[0] if picker.exec() else ""
    picker.deleteLater()
    return path


class Postcard(QDialog):
    def __init__(self, parent, image, code):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("穿搭明信片")
        self.image = image
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        box.setSpacing(12)
        self.preview = QLabel()
        self.preview.setAccessibleName("明信片预览，穿搭分享码 " + code)
        screen = parent.screen().availableGeometry()
        width = min(720, screen.width()-60, max(360, (screen.height()-165)*3//2))
        self.preview.setFixedSize(width, width*2//3)
        self.preview.setScaledContents(True)
        self.preview.setPixmap(QPixmap.fromImage(image))
        box.addWidget(self.preview)
        self.status = QLabel("仅保存到本机，图片含穿搭分享码，不含个人资料。")
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        row = QHBoxLayout()
        box.addLayout(row)
        row.addWidget(QLabel("PNG   ·   1440 × 960"))
        row.addStretch()
        self.cancel = QPushButton("返回工坊")
        self.cancel.setObjectName("back")
        self.cancel.clicked.connect(self.reject)
        row.addWidget(self.cancel)
        self.export = QPushButton("保存 PNG")
        self.export.setObjectName("export")
        self.export.setStyleSheet("background:#305e51; color:white; font-weight:bold;")
        self.export.clicked.connect(self.save_png)
        row.addWidget(self.export)

    def save_png(self):
        path = choose_png(self)
        if not path:
            self.status.setText("已取消保存，明信片仍可预览。")
            return
        if not path.lower().endswith(".png"):
            self.status.setText("请使用 .png 文件名重新保存。")
            return
        dest = QSaveFile(path)
        if (dest.open(QIODevice.OpenModeFlag.WriteOnly)
                and self.image.save(dest, "PNG") and dest.commit()):
            self.status.setText("明信片已保存到本机。")
        else:
            self.status.setText("保存失败，请检查磁盘空间或换一个可写目录重试。")
