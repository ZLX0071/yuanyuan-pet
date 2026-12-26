"""番茄钟专注陪伴（M4.5-F-D）：缘缘安静陪坐（引擎抑制自动行为），完成有庆祝。"""

from __future__ import annotations

import datetime
import math
import time


class FocusTimer:
    def __init__(self, duration_s: float = 1500.0):  # 25 分钟
        try:
            seconds = float(duration_s)
        except (ValueError, TypeError, OverflowError):
            seconds = 0.0
        self.duration = seconds if 0 < seconds <= (2**31 - 1) * 60 else 1500.0
        self.end: float | None = None
        self._left: float | None = None

    @staticmethod
    def now() -> float:
        # Unix 时间包含退出和系统休眠，不能把进程单调时钟写进存档。
        return time.time()

    def snapshot(self) -> dict:
        if self.paused:
            return {"remaining": self._left}
        if self.running:
            return {"deadline": self.end}
        return {}

    def restore(self, state, now: float) -> None:
        self.cancel()
        if not isinstance(state, dict):
            return
        left, end = state.get("remaining"), state.get("deadline")
        if type(left) in (int, float) and 0 < left <= 86400:
            self._left = left
        elif type(end) in (int, float) and 0 < end <= now + 86400:
            self.end = end

    @staticmethod
    def pending_notice(save, now: float) -> dict:
        notice = save.get("focus_notice")
        if isinstance(notice, dict):
            end, count = notice.get("deadline"), notice.get("count")
            if (type(end) in (int, float) and 0 < end <= now + 86400
                    and type(count) is int and 0 < count < 1_000_000):
                return notice
        return {}

    def finish_due(self, save, now: float) -> str | None:
        """按原截止日记账。通知单独留存，允许静默结束后再送达。"""
        if self.end is None or now < self.end:
            return None
        finished = datetime.datetime.fromtimestamp(self.end)
        key = f"pomodoro_{finished:%Y%m%d}"
        old = save.get(key, 0)
        count = old + 1 if type(old) is int and old >= 0 else 1
        day = "今天" if finished.date() == datetime.datetime.fromtimestamp(now).date() else f"{finished:%m月%d日}"
        message = f"{day}已完成 {count} 个番茄钟！"
        notice = {"deadline": self.end, "count": self.pending_notice(save, now).get("count", 0) + 1}
        save.set_many({key: count, "focus_session": {}, "focus_notice": notice})
        self.cancel()
        return message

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
