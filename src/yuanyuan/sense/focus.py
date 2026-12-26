"""番茄钟专注陪伴（M4.5-F-D）：缘缘安静陪坐（引擎抑制自动行为），完成有庆祝。"""

from __future__ import annotations

import math


class FocusTimer:
    def __init__(self, duration_s: float = 1500.0):  # 25 分钟
        try:
            seconds = float(duration_s)
        except (ValueError, TypeError, OverflowError):
            seconds = 0.0
        self.duration = seconds if 0 < seconds <= (2**31 - 1) * 60 else 1500.0
        self.end: float | None = None
        self._left: float | None = None

    @property
    def on(self) -> bool:
        return self.end is not None or self.paused

    @property
    def paused(self) -> bool:
        return self._left is not None

    @property
    def running(self) -> bool:
        return self.end is not None

    def pause(self, now: float) -> bool:
        if self.end is None or now >= self.end:
            return False
        self._left = self.end - now
        self.end = None
        return True

    def resume(self, now: float) -> bool:
        if self._left is None:
            return False
        self.end = now + self._left
        self._left = None
        return True

    def clock(self, now: float) -> str:
        minutes, seconds = divmod(self.remaining_s(now), 60)
        return f"{minutes:02}:{seconds:02}"

    def start(self, now: float) -> float:
        self._left = None
        self.end = now + self.duration
        return self.duration

    def cancel(self) -> None:
        self._left = None
        self.end = None

    def poll(self, now: float) -> bool:
        """到点返回 True（仅一次）。"""
        if self.end is not None and now >= self.end:
            self.end = None
            return True
        return False

    def remaining_s(self, now: float) -> int:
        if self._left is not None:
            return math.ceil(self._left)
        return max(0, math.ceil(self.end - now)) if self.end is not None else 0
