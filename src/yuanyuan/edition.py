"""Local identity and user-initiated release checks. No automatic downloads."""
import json
import re
import sys
import threading
import urllib.request
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QMessageBox
import psutil
from .profile import EDITION

API = "https://api.github.com/repos/ZLX0071/yuanyuan-pet/releases/latest"


def identity(version):
    revision = getattr(sys, "_yy_build", "源码运行")
    return f"{version} · {EDITION.stage} · {revision}"


def other_copy(pid):
    """Never signal a different frozen Mac build to take over this launch."""
    if not getattr(sys, "frozen", False) or sys.platform != "darwin":
        return False
    try:
        executable = Path(psutil.Process(pid).exe())
        return executable.name == "YuanyuanPet" and executable.resolve() != Path(sys.executable).resolve()
    except (psutil.Error, OSError):
        return False


def explain_switch(version):
    QMessageBox.information(None, "缘缘已经在运行",
        f"另一份缘缘正在使用存档。\n\n请先从菜单栏退出正在运行的缘缘，再打开 {version}。"
        "\n本次没有切换版本。")


def latest_release():
    from .ai.provider import _NoRedirect, _validate_url
    _validate_url(API)
    req = urllib.request.Request(API, headers={"User-Agent": "yuanyuan-pet"})
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=5) as response:
        payload = json.loads(response.read(65536))
    if not isinstance(payload, dict):
        raise ValueError
    return payload.get("tag_name")


def version(text):
    match = re.fullmatch(r"v?([0-9]{1,8})\.([0-9]{1,8})(?:\.([0-9]{1,8}))?", str(text))
    if not match:
        raise ValueError
    return tuple(int(v or 0) for v in match.groups())


class ReleaseCheck(QObject):
    finished = pyqtSignal(str, str)

    def __init__(self, current, announce):
        super().__init__()
        self.current, self.announce = current, announce
        self.busy = False
        self.finished.connect(self.complete)

    def start(self):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self.fetch, daemon=True).start()

    def fetch(self):
        try:
            tag = latest_release()
            if version(tag) > version(self.current):
                result = ("发现新版本", f"GitHub 已发布 {tag}，当前为 {self.current}。")
            else:
                result = ("检查更新", f"当前为 {self.current}，暂无更高版本的正式发布。")
        except Exception:
            result = ("检查更新", "暂时无法确认正式版本。请检查网络，稍后再试。")
        self.finished.emit(*result)

    def complete(self, title, body):
        self.busy = False
        self.announce(title, body)
