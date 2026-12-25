"""Render the application's moonlit badge at each macOS icon size."""
from pathlib import Path
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QGuiApplication, QColor, QPainter, QPixmap, QLinearGradient, QPainterPath

app = QGuiApplication([])
folder = Path('build/yuanyuan.iconset')
folder.mkdir(parents=True, exist_ok=True)
dog = QPixmap('pets/yuanyuan-silk/sprites/idle/00.png')
assert not dog.isNull()
for size in (16, 32, 128, 256, 512):
    for scale in (1, 2):
        w = size * scale
        canvas = QPixmap(w, w)
        canvas.fill(Qt.GlobalColor.transparent)
        p = QPainter(canvas)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(w/512, w/512)
        path = QPainterPath()
        path.addRoundedRect(QRectF(48, 48, 416, 416), 96, 96)
        gradient = QLinearGradient(0,48,0,464)
        gradient.setColorAt(0,QColor('#23394a'))
        gradient.setColorAt(1,QColor('#679990'))
        p.fillPath(path, gradient)
        p.setClipPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#ffdb8c'))
        p.drawEllipse(77, 89, 113, 113)
        p.drawEllipse(366, 109, 10, 10)
        p.drawEllipse(395, 157, 15, 15)
        p.drawPixmap(QRectF(-32,31,576,576*dog.height()/dog.width()),dog,QRectF(dog.rect()))
        p.end()
        suffix = '@2x' if scale == 2 else ''
        assert canvas.save(str(folder / f'icon_{size}x{size}{suffix}.png'))
