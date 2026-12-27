"""仅在内存中比较系统空闲秒数，不监听输入，也不记录窗口或设备信息。"""
from __future__ import annotations

import ctypes
from functools import lru_cache
import math
import sys


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("dwTime", ctypes.c_uint32)]


@lru_cache(maxsize=1)
def _reader():
    if sys.platform == "darwin":
        core = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        idle = core.CGEventSourceSecondsSinceLastEventType
        idle.argtypes = (ctypes.c_int32, ctypes.c_uint32)
        idle.restype = ctypes.c_double
        return lambda: idle(1, 0xFFFFFFFF)  # HIDSystemState, any input event

    if sys.platform == "win32":
        last = ctypes.windll.user32.GetLastInputInfo
        last.argtypes = (ctypes.POINTER(_LastInputInfo),)
        last.restype = ctypes.c_int
        ticks = ctypes.windll.kernel32.GetTickCount
        ticks.argtypes = ()
        ticks.restype = ctypes.c_uint32

        def read():
            info = _LastInputInfo(ctypes.sizeof(_LastInputInfo))
            if not last(ctypes.byref(info)):
                return None
            # 两个 DWORD 用相同的 32 位计数，跨回绕相减。排除时间戳略晚于当前的异常值。
            elapsed = (ticks() - info.dwTime) & 0xFFFFFFFF
            return elapsed / 1000 if elapsed < 0x80000000 else None

        return read
    return None


def _valid(seconds):
    return type(seconds) in (float, int) and 0 <= seconds < 2**31 and math.isfinite(seconds)


def idle_seconds() -> float | None:
    """系统接口不可用时停用感知，不请求辅助功能权限或回退到键鼠监听。"""
    try:
        read = _reader()
        value = read() if read else None
        return value if _valid(value) else None
    except (AttributeError, OSError, ctypes.ArgumentError, OverflowError):
        return None


class Presence:
    """约每秒采样。只有观察到长空闲转为近期活动时才迎接一次。"""

    def __init__(self):
        self.away = False
        self._previous = None

    def update(self, idle: float | None, now: float) -> bool:
        previous = self._previous
        if not _valid(idle) or not _valid(now):
            self._previous = None
            self.away = False
            return False
        self.away = idle >= 120
        self._previous = (idle, now)
        if previous is None:
            return False
        duration, stamp = previous
        elapsed = now - stamp
        # GetLastInputInfo 偶尔返回更早的时间戳。丢弃不可能的突增，避免下一帧误迎接。
        if elapsed < 0 or idle > duration + elapsed + 2:
            self._previous = None
            return False
        # 不拿轮询暂停的时间充当离开证据。若恢复时已活动许久也不补打招呼。
        return duration >= 600 and idle <= 10


class QuietCompany:
    """Existing idle samples only. Never interpret a sampling gap as work."""
    def __init__(self):
        self.start = self.previous = None
        self.manual_until = self.auto_until = 0.

    def active(self, now):
        return now < max(self.manual_until, self.auto_until)

    def manual(self, on, now, minutes=30):
        self.manual_until = now + minutes * 60 if on else 0.
        self.auto_until = 0.
        self.start = None

    def observe(self, idle, now):
        if (not _valid(idle) or idle > 3 or self.previous is None
                or not 0 <= now-self.previous <= 4):
            self.start = None
        self.previous = now
        if _valid(idle) and idle <= 3:
            if self.start is None:
                self.start = now
            if now - self.start >= 60:
                self.auto_until = now + 30
