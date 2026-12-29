"""开机自启（T5.3）：HKCU Run 注册表键，仅当前用户，无需管理员。"""

from __future__ import annotations

import sys
from .profile import EDITION
from typing import Literal

if sys.platform == "win32":
    import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = EDITION.directory


def get_autostart(command: str | None = None) -> bool | Literal["other"]:
    """区分未设置与其他启动路径。无法读取时将错误交给设置页处理。"""
    if sys.platform != "win32":
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            current, _ = winreg.QueryValueEx(k, RUN_NAME)
            if command is not None and current != command:
                return "other"
            return True
    except FileNotFoundError:
        return False


def set_autostart(enabled: bool, command: str) -> None:
    """command 为完整启动命令行（含引号参数）。"""
    if sys.platform != "win32":
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass
