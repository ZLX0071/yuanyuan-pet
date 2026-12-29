"""Offline look exchange for the silk rig. No names, files or URLs in codes."""
import sqlite3
from zlib import crc32

from . import rig
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QDialog, QGridLayout,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QToolButton, QVBoxLayout)

from .postcard import Postcard, render_card
from .outfit import BODY, DYES, HEAD, NECK, RIG, Outfit, decorate

KEY = f"workshop.v1.{RIG}"
# Freeze wire order independently of wardrobe display order.
FIELDS = (
    ("head", HEAD, ("", "bow", "daisy", "cap")),
    ("neck", NECK, ("", "scarf", "tie", "bell")),
    ("dye", DYES, ("berry", "lake", "pine", "grape", "honey")),
    ("body", BODY, ("", "sailor", "knit", "denim", "moon", "heart")),
    ("fabric", DYES, ("berry", "lake", "pine", "grape", "honey")),
)
EXAMPLES = (
    ("莓果画家", Outfit("cap", "tie", "berry", "sailor", "lake")),
    ("雏菊野餐", Outfit("daisy", "scarf", "honey", "denim", "pine")),
    ("葡萄汽水", Outfit("bow", "bell", "grape", "knit", "grape")),
    ("海风来信", Outfit("cap", "scarf", "lake", "sailor", "pine")),
    ("樱桃派", Outfit("bow", "tie", "berry", "denim", "berry")),
    ("松林散步", Outfit("daisy", "bell", "pine", "knit", "lake")),
)
TINT = {"honey": "#fbebc9", "berry": "#fae7e1", "lake": "#e2eff6", "pine": "#e1efe4", "grape": "#efe7f7"}
PAGE = 6
LIMIT = 60


def encode(outfit):
    digits = ""
    for slot, allowed, ids in FIELDS:
        value = getattr(outfit, slot)
        if value not in allowed:
            raise ValueError(slot)
        digits += str(ids.index(value))
    return f"YY1-{digits}-{crc32(digits.encode('ascii')) & 0xffff:04X}"


def decode(code):
    if not isinstance(code, str) or len(code) != 14:
        raise ValueError("invalid code")
    values = {}
    for digit, (slot, _, ids) in zip(code[4:9], FIELDS):
        if digit not in "0123456789" or int(digit) >= len(ids):
            raise ValueError(slot)
        values[slot] = ids[int(digit)]
    outfit = Outfit(**values)
    if encode(outfit) != code:
        raise ValueError("invalid code")
    return outfit


STYLE = """
QDialog {background:#fffcf6;}
QLabel, QPushButton, QToolButton, QLineEdit {color:#493e35; font-size:13px;}
QLabel#title {font-size:23px; font-weight:bold;}
QLabel#name {font-size:18px; font-weight:bold;}
QLabel#note {color:#49695f; font-size:12px;}
QPushButton, QLineEdit {background:#fff; border:1px solid #ded8ce;
    border-radius:10px; padding:7px 12px;}
QToolButton {border:2px solid transparent; border-radius:15px; font-weight:bold;}
QPushButton:hover, QToolButton:hover {border-color:#66988b;}
QPushButton:checked {background:#dcece3; color:#245648; font-weight:bold;}
QToolButton:checked {border-color:#306959; color:#245648;}
QPushButton#apply {background:#305e51; color:white; font-weight:bold;}
QPushButton#apply:hover {background:#204638;}
QPushButton:disabled, QPushButton#apply:disabled {background:#efebe4; color:#80796e;}
QPushButton:focus, QToolButton:focus, QLineEdit:focus {border-color:#aa6034;}
QLineEdit#code {background:#f1f4ed; color:#245648; font-weight:bold;}
"""


def button(box, key, text, action):
    b = QPushButton(text)
    b.setObjectName(key)
    b.setAutoDefault(False)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(action)
    box.addWidget(b)
    return b


def note(text):
    label = QLabel(text)
    label.setObjectName("note")
    return label


class Workshop(QDialog):
    def __init__(self, pack, current, commit, save):
        super().__init__()
        if pack.path.name != RIG:
            raise ValueError("仅支持" + rig.active.LABEL)
        self.current, self.commit, self.store = current, commit, save
        self.base = QPixmap(str(pack.states["idle"].frame_paths[0]))
        self.saved = []
        self.readable = True
        try:
            raw = save.get(KEY, [])
            if not isinstance(raw, list) or len(raw) > LIMIT:
                raise ValueError
            for code in raw:
                look = decode(code)
                if look not in self.saved:
                    self.saved.append(look)
        except (ValueError, OSError, sqlite3.Error):
            self.readable = False

        self.setWindowTitle("缘缘的社区工坊")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(12)
        header = QHBoxLayout()
        outer.addLayout(header)
        title = QLabel("穿搭工坊")
        title.setObjectName("title")
        header.addWidget(title)
        header.addWidget(note("  " + rig.active.LABEL))
        header.addStretch()
        header.addWidget(note("离线画廊  ·  分享码只含穿搭编号"))
        body = QHBoxLayout()
        body.setSpacing(20)
        outer.addLayout(body)
        gallery, detail = QVBoxLayout(), QVBoxLayout()
        body.addLayout(gallery)
        body.addLayout(detail)
        tabs = QHBoxLayout()
        gallery.addLayout(tabs)
        group = QButtonGroup(self)
        self.examples = button(tabs, "examples", "内置示例", lambda: self.browse(False))
        self.local = button(tabs, "local", "本机导入", lambda: self.browse(True))
        for tab in (self.examples, self.local):
            tab.setCheckable(True)
            group.addButton(tab)
        tabs.addStretch()
        self.mine = button(tabs, "mine", "我的穿搭", lambda: self.preview(current, "当前穿搭"))
        grid = QGridLayout()
        grid.setSpacing(10)
        for col in range(3):
            grid.setColumnMinimumWidth(col, 138)
        for row in range(2):
            grid.setRowMinimumHeight(row, 146)
        gallery.addLayout(grid, 1)
        self.cards = []
        for i in range(PAGE):
            card = QToolButton()
            card.setObjectName(f"look{i}")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            card.setIconSize(QSize(126, 102))
            card.setFixedSize(138, 146)
            card.clicked.connect(lambda _, n=i: self.select(n))
            self.cards.append(card)
            grid.addWidget(card, i // 3, i % 3)
        self.empty = note("还没有收藏。输入分享码预览，再点「收藏到本机」。")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gallery.addWidget(self.empty, 1)
        self.grid = grid
        nav = QHBoxLayout()
        gallery.addLayout(nav)
        self.prev = button(nav, "prev", "上一页", lambda: self.browse(True, self.page-1))
        self.count = note("")
        self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nav.addWidget(self.count, 1)
        self.next = button(nav, "next", "下一页", lambda: self.browse(True, self.page+1))
        entry = QHBoxLayout()
        gallery.addLayout(entry)
        self.entry = QLineEdit()
        self.entry.setObjectName("entry")
        self.entry.setMaxLength(64)
        self.entry.setPlaceholderText("手动粘贴分享码  YY1-xxxxx-xxxx")
        self.entry.setAccessibleName("输入穿搭分享码")
        self.entry.returnPressed.connect(self.import_code)
        entry.addWidget(self.entry, 1)
        self.check = button(entry, "preview", "预览分享码", self.import_code)

        self.stage = QLabel()
        self.stage.setFixedSize(292, 222)
        self.stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail.addWidget(self.stage)
        detail.addStretch()
        self.name = QLabel()
        self.name.setObjectName("name")
        detail.addWidget(self.name)
        self.parts = note("")
        detail.addWidget(self.parts)
        detail.addStretch()
        share = QHBoxLayout()
        detail.addLayout(share)
        self.code = QLineEdit()
        self.code.setObjectName("code")
        self.code.setAccessibleName("预览穿搭的分享码")
        self.code.setReadOnly(True)
        share.addWidget(self.code, 1)
        self.copy = button(share, "copy", "复制分享码", self.copy_code)
        actions = QHBoxLayout()
        detail.addLayout(actions)
        self.favorite = button(actions, "favorite", "收藏到本机", self.toggle)
        self.apply = button(actions, "apply", "确认穿上", self.wear)
        footer = QHBoxLayout()
        outer.addLayout(footer)
        self.status = note("")
        footer.addWidget(self.status, 1)
        self.postcard = button(footer, "postcard", "制作明信片", self.show_postcard)
        self.cancel = button(footer, "cancel", "关闭", self.reject)
        self.browse(False)
        self.adjustSize()
        self.setMinimumWidth(self.width())
        if not self.readable:
            self.status.setText("收藏读取异常，已暂停收藏和移除。请检查存档后重开工坊。")

    def browse(self, local, page=0):
        self.local.setChecked(local)
        self.examples.setChecked(not local)
        self.page = page
        start = page * PAGE
        self.items = [(f"本机收藏 {n+1:02}", look) for n, look in
                      enumerate(self.saved[start:start+PAGE], start)] if local else EXAMPLES
        self.empty.setVisible(not self.items)
        for row in range(2):
            self.grid.setRowMinimumHeight(row, 146 if self.items else 0)
        for i, card in enumerate(self.cards):
            card.setVisible(i < len(self.items))
            if i < len(self.items):
                name, look = self.items[i]
                card.setText(name)
                card.setIcon(QIcon(decorate(self.base, "idle", 0, look)))
                card.setStyleSheet(f"QToolButton {{background:{TINT[look.dye]};}}")
        self.prev.setVisible(local and len(self.saved) > PAGE)
        self.next.setVisible(local and len(self.saved) > PAGE)
        self.prev.setEnabled(page > 0)
        self.next.setEnabled(start + PAGE < len(self.saved))
        self.count.setText(f"本机收藏  {len(self.saved)} / {LIMIT}" if local
                           else "点选作品试穿，确认后才会更换")
        if self.items:
            self.select(0)
        else:
            self.preview(self.current, "当前穿搭")

    def select(self, index):
        name, look = self.items[index]
        self.preview(look, name)

    def preview(self, look, name):
        self.draft = look
        for i, card in enumerate(self.cards):
            card.setCheckable(True)
            card.setChecked(i < len(self.items) and self.items[i][1] == look)
        self.name.setText(name)
        self.parts.setText("  ·  ".join(filter(None, (
            DYES[look.fabric][0] + BODY[look.body] if look.body else "",
            HEAD[look.head] if look.head else "", NECK[look.neck] if look.neck else "",
            DYES[look.dye][0] + "配饰" if look.head or look.neck else ""))) or "原装毛色")
        self.code.setText(encode(look))
        self.apply.setEnabled(look != self.current)
        self.favorite.setEnabled(self.readable)
        self.favorite.setText("移除收藏" if look in self.saved else "收藏到本机")
        self.status.setText("缘缘正在穿这套。" if look == self.current else
                            "想分享身上的搭配？点「我的穿搭」，再复制分享码。")
        self.stage.setAccessibleName(name + "试穿预览")
        self.stage.setStyleSheet(f"background:{TINT[look.dye]}; border-radius:20px;")
        canvas = QPixmap(584, 444)
        canvas.fill(Qt.GlobalColor.transparent)
        p = QPainter(canvas)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(QPen(QColor("#ffffff"), 3, Qt.PenStyle.DashLine))
        p.drawRoundedRect(14, 14, 556, 416, 32, 32)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(70, 45, 30, 26))
        p.drawEllipse(136, 344, 312, 40)
        p.drawPixmap(24, 10, 536, 423, decorate(self.base, "idle", 0, look))
        p.end()
        canvas.setDevicePixelRatio(2)
        self.stage.setPixmap(canvas)

    def import_code(self):
        try:
            look = decode(self.entry.text())
        except ValueError:
            self.status.setText("分享码无效，预览未更换。请检查完整的 14 位分享码。")
            return
        self.preview(look, "分享码预览")
        self.status.setText("这套已在本机收藏中。" if look in self.saved else "预览成功。点「收藏到本机」保存这套穿搭。")

    def show_postcard(self):
        look = self.draft
        title = next((name for name, sample in EXAMPLES if sample == look), rig.active.LABEL)
        code = encode(look)
        try:
            image = render_card(self.base, look, title, code)
        except ValueError:
            self.status.setText(f"无法生成明信片，请检查{rig.active.LABEL}素材。")
            return
        card = Postcard(self, image, code)
        self.finished.connect(card.reject)
        card.open()

    def copy_code(self):
        QApplication.clipboard().setText(encode(self.draft))
        self.status.setText("已复制这套穿搭的分享码，可手动发给朋友。")

    def toggle(self):
        updated = self.saved.copy()
        removing = self.draft in updated
        if removing:
            updated.remove(self.draft)
        elif len(updated) >= LIMIT:
            self.status.setText("收藏已满，请先移除一套。")
            return
        else:
            updated.insert(0, self.draft)
        try:
            self.store.set(KEY, [encode(item) for item in updated])
        except (OSError, sqlite3.Error):
            self.status.setText("收藏未更新，请检查存档写入权限和磁盘空间后重试。")
            return
        self.saved = updated
        self.browse(True, max(0, min(self.page, (len(updated)-1)//PAGE)) if removing else 0)
        self.status.setText("已移除收藏，身上的穿搭不变。" if removing else "已收藏到本机，身上的穿搭不变。")

    def wear(self):
        try:
            if self.commit(self.draft) is not False:
                self.accept()
                return
        except Exception:
            # The host owns the write and may report failure by exception or False.
            pass
        self.status.setText("未能穿上，请检查存档后重试。")
