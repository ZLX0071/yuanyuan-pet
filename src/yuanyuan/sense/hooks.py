"""Windows 全局键鼠与前台轮询；macOS 仅读取空闲时长与全屏标志。

约定：pynput 回调运行在监听线程——回调里只入队/写时间戳，绝不触碰 Qt。
鼠标移动事件频率极高，只原子更新时间戳，不进队列。
隐私：全部在内存，无任何落盘。
"""

from __future__ import annotations

import ctypes
import queue
import sys
import time


def _mac_last_input():
    """将 CoreGraphics 提供的空闲秒数换算为进程单调时间戳。"""
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    idle = cg.CGEventSourceSecondsSinceLastEventType
    idle.argtypes = (ctypes.c_int32, ctypes.c_uint32)
    idle.restype = ctypes.c_double
    last = time.monotonic()

    def last_move() -> float:
        nonlocal last
        # kCGEventSourceStateHIDSystemState / kCGAnyInputEventType
        stamp = time.monotonic() - idle(1, 0xFFFFFFFF)
        # 过滤两次独立读时钟造成的微小漂移，以免误报“回来了”。
        if stamp > last + 0.05:
            last = stamp
        return last

    return last_move


def _mac_fullscreen():
    """仅在 Qt 主线程读取 AppKit 的系统演示选项，无需枚举或捕获窗口。"""
    kit = ctypes.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
    app = ctypes.c_void_p.in_dll(kit, "NSApp")
    selector = kit.sel_registerName
    selector.argtypes = (ctypes.c_char_p,)
    selector.restype = ctypes.c_void_p
    options = selector(b"currentSystemPresentationOptions")
    send = kit.objc_msgSend
    send.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    send.restype = ctypes.c_ulong
    fullscreen = 1 << 10  # NSApplicationPresentationFullScreen
    return lambda: bool(app.value and send(app, options) & fullscreen)


def start_hooks(raw_q: "queue.Queue") -> dict:
    """返回 last_move() 时间戳回调及可选的 Windows 监听句柄。"""
    if sys.platform == "darwin":
        return {"last_move": _mac_last_input()}
    from pynput import keyboard, mouse

    state = {"last_move": time.monotonic()}

    def on_press(_key) -> None:
        raw_q.put(("key", time.monotonic()))

    def on_click(_x, _y, _button, pressed) -> None:
        if pressed:
            raw_q.put(("click", time.monotonic()))

    def on_scroll(*_args) -> None:
        raw_q.put(("scroll", time.monotonic()))

    def on_move(_x, _y) -> None:
        state["last_move"] = time.monotonic()  # GIL 下浮点赋值原子，够用

    kb = keyboard.Listener(on_press=on_press)
    kb.start()
    ms = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
    ms.start()
    hot = keyboard.GlobalHotKeys({"<ctrl>+<alt>+y": lambda: raw_q.put(("hotkey_silent", time.monotonic()))})
    hot.start()
    return {"keyboard": kb, "mouse": ms, "hotkeys": hot,
            "last_move": lambda: state["last_move"]}


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong),
                ("rcMonitor", _RECT), ("rcWork", _RECT),
                ("dwFlags", ctypes.c_ulong)]


class ForegroundPoller:
    """轮询前台窗口（判全屏 + app_switch）。4Hz 轮询成本可忽略。"""

    def __init__(self):
        self.user32 = ctypes.windll.user32 if sys.platform == "win32" else None
        if self.user32 is not None:
            # ctypes 默认返回 32 位 int，Win64 的 HWND/HMONITOR 必须按指针传递。
            pointer = ctypes.c_void_p
            for name in ("GetForegroundWindow", "GetShellWindow", "GetDesktopWindow"):
                fn = getattr(self.user32, name)
                fn.argtypes = []
                fn.restype = pointer
            self.user32.GetWindowRect.argtypes = [pointer, ctypes.POINTER(_RECT)]
            self.user32.MonitorFromWindow.argtypes = [pointer, ctypes.c_uint]
            self.user32.MonitorFromWindow.restype = pointer
            self.user32.GetMonitorInfoW.argtypes = [pointer, ctypes.POINTER(_MONITORINFO)]
            self.user32.GetClassNameW.argtypes = [pointer, ctypes.c_wchar_p, ctypes.c_int]
        self._fullscreen = None
        if sys.platform == "darwin":
            try:
                self._fullscreen = _mac_fullscreen()
            except (OSError, AttributeError, ValueError):
                pass  # 未加载 AppKit 时保持普通窗口逻辑
        self._last_hwnd = None

    def poll(self) -> tuple[int | None, bool]:
        if self.user32 is None:
            return None, False
        hwnd = self.user32.GetForegroundWindow()
        if self._last_hwnd is None:
            changed = False  # 首次观测不算切换
        else:
            changed = hwnd != self._last_hwnd
        self._last_hwnd = hwnd
        return hwnd, changed

    def is_fullscreen(self, hwnd: int | None) -> bool:
        """macOS 读取系统全屏标记，Windows 对比前台窗口与显示器边界。"""
        if self._fullscreen is not None:
            return self._fullscreen()
        if self.user32 is None or not hwnd:
            return False
        if hwnd in (self.user32.GetShellWindow(), self.user32.GetDesktopWindow()):
            return False
        name = ctypes.create_unicode_buffer(64)
        if self.user32.GetClassNameW(hwnd, name, len(name)) and name.value in ("WorkerW", "Progman", "Shell_TrayWnd"):
            return False
        rect = _RECT()
        if not self.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        monitor = self.user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if not monitor or not self.user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            return False
        m, r = mi.rcMonitor, rect
        return (abs(m.left - r.left) <= 2 and abs(m.top - r.top) <= 2
                and abs(m.right - r.right) <= 2 and abs(m.bottom - r.bottom) <= 2)
