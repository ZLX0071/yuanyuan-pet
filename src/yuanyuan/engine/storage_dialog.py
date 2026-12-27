"""本机存档检查、手动备份与启动恢复。"""
from pathlib import Path
import shutil
import sqlite3

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
                             QPushButton, QVBoxLayout)

from .theme import STYLE
from ..life.save import InvalidArchive, Save, storage_message


def space_warning(folder):
    try:
        if shutil.disk_usage(folder).free < 64 * 1024 * 1024:
            return "磁盘可用空间不足 64 MB，建议尽快清理或备份到其他磁盘。"
    except OSError:
        pass
    return ""


class StorageDialog(QDialog):
    def __init__(self, folder, *, save=None, error=None, damaged=None, interrupted=False):
        super().__init__()
        self.folder, self.save, self.damaged = Path(folder), save, damaged
        self.setWindowTitle("缘缘 · 本地存档")
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE)
        self.setFixedWidth(490)
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        box.setSpacing(14)

        def label(text, style=""):
            field = QLabel()
            field.setTextFormat(Qt.TextFormat.PlainText)
            field.setText(text)
            field.setObjectName(style)
            field.setWordWrap(True)
            field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.addWidget(field)
            return field

        label("本地存档" if save else "暂时无法打开存档", "heading")
        description = storage_message(error) if error else save.problem or space_warning(folder)
        self.status = label(description or "存档已打开，可随时检查完整性和写入权限。", "mode")
        if description:
            self.status.setStyleSheet("QLabel#mode {background:#fff0d5;color:#834312;}")
        if interrupted:
            label("上次未正常退出。已检查数据库并载入最后提交的记录，请核对最近的修改。")
        if save:
            label("备份包含当前宠物的记事、聊天、提醒及养成数据。请保存在私人目录。"
                  "不包含服务配置、宠物资源或日历源文件。")
        else:
            label("已停止启动，未切换到空白存档。解决问题后可以重试。")
        label(str(self.folder))
        self.open_folder = QPushButton("打开存档位置")
        self.open_folder.clicked.connect(self.reveal)
        box.addWidget(self.open_folder)
        actions = QHBoxLayout()
        box.addLayout(actions)
        cancel = QPushButton("关闭" if save else "退出")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        actions.addStretch()
        if save:
            self.backup = QPushButton("导出备份…")
            self.backup.clicked.connect(self.export)
            actions.addWidget(self.backup)
        elif damaged:
            self.restore = QPushButton("从备份恢复…")
            self.restore.clicked.connect(self.recover)
            actions.addWidget(self.restore)
        self.retry = QPushButton("检查并试写" if save else "重新尝试")
        self.retry.setObjectName("primary")
        self.retry.clicked.connect(self.check if save else self.accept)
        actions.addWidget(self.retry)

    def reveal(self):
        root = next((p for p in (self.folder, *self.folder.parents) if p.is_dir()), None)
        if root is None or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(root))):
            self.status.setText("无法打开文件夹。可复制上面的路径，在文件管理器中查看。")

    def check(self):
        try:
            self.save.probe()
            self.status.setStyleSheet("")
            self.status.setText(space_warning(self.folder) or
                                "完整性和写入检查通过。此前失败的手动操作请重新执行。")
        except (OSError, sqlite3.Error) as exc:
            self.status.setText(storage_message(exc))

    def export(self):
        directory = QFileDialog.getExistingDirectory(self, "选择私人备份目录")
        if not directory:
            return
        try:
            path = self.save.export(directory)
            self.status.setText(f"已校验备份。请保留文件名。\n{path}")
        except (OSError, sqlite3.Error) as exc:
            self.status.setText("备份未完成。" + storage_message(exc))

    def recover(self):
        source, _ = QFileDialog.getOpenFileName(self, "选择同名存档备份", "", "缘缘存档 (*.db)")
        if not source:
            return
        choice = QMessageBox.question(
            self, "从备份恢复", "将保留原文件副本，并使用备份中的进度。只选择自己导出的文件。继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if choice != QMessageBox.StandardButton.Yes:
            return
        try:
            old = Save.restore(self.damaged, Path(source))
        except ValueError as exc:
            self.status.setText(str(exc))
        except InvalidArchive:
            self.status.setText("这份备份为空、损坏或格式不兼容。原存档未替换，请选择另一份同名备份。")
        except (OSError, sqlite3.Error) as exc:
            self.status.setText("未恢复，请检查备份或磁盘。" + storage_message(exc))
        else:
            QMessageBox.information(self, "恢复完成", f"原存档已保留为 {old.name}。")
            self.accept()


def open_save(path, smoke=False):
    while True:
        db = None
        try:
            db = Save(path, recover=False)
            db.probe()
            return db
        except (OSError, sqlite3.Error) as exc:
            if db:
                db.close()
            if smoke:
                raise
            broken = isinstance(exc, InvalidArchive) or getattr(exc, "sqlite_errorcode", 0) & 255 in (
                sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)
            if not StorageDialog(path.parent, error=exc, damaged=path if broken else None).exec():
                return None
