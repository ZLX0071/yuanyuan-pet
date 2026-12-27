"""X1 作息还原：用户"教"缘缘自己的作息，缘缘按节奏自主生活（零 AI 成本）。

数据存在 Save（用户数据，不属于宠物包）：schedule = {"enabled": bool, "entries":
[{"time": "HH:MM", "state": 状态名, "label": 说明, "duration_s": 秒或 null(持续到互动)}]}。
每条目每天最多触发一次；跨天自动重置。
"""

from __future__ import annotations

import datetime
import math
import re

DEFAULT_SCHEDULE = {
    "enabled": False,
    "entries": [
        {"time": "07:30", "state": "idle", "label": "起床", "duration_s": 4},
        {"time": "12:00", "state": "eat", "label": "午饭", "duration_s": 6},
        {"time": "23:00", "state": "sleep", "label": "睡觉", "duration_s": None},
    ],
}


class ScheduleEngine:
    def __init__(self, save, pack_states: set[str]):
        self.save = save
        self.pack_states = pack_states
        self.reload()

    def reload(self) -> None:
        cfg = self.save.get("schedule")
        if not isinstance(cfg, dict):
            cfg = {}
        self.enabled = cfg.get("enabled") is True
        self.entries = []
        raw = cfg.get("entries", DEFAULT_SCHEDULE["entries"] if self.enabled else [])
        for item in raw if isinstance(raw, list) else ():
            if not isinstance(item, dict):
                continue
            stamp, state = item.get("time"), item.get("state")
            if (not isinstance(stamp, str) or not re.fullmatch(r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9]", stamp)
                    or not isinstance(state, str) or state == "drag" or state not in self.pack_states):
                continue
            duration = item.get("duration_s")
            if duration is not None:
                try:
                    duration = float(duration)
                except (TypeError, ValueError, OverflowError):
                    continue
                if not math.isfinite(duration) or duration <= 0:
                    continue
            label = item.get("label", "")
            self.entries.append(dict(time=stamp.zfill(5), state=state, duration_s=duration,
                                     label=label if isinstance(label, str) else ""))
        fired = self.save.get("schedule_fired")
        if not isinstance(fired, dict):
            fired = {}
        self._day = fired.get("day")
        keys = fired.get("keys")
        self._fired = {k for k in keys if isinstance(k, str)} if isinstance(keys, list) else set()

    def tick(self, now: datetime.datetime) -> list[dict]:
        """由高频定时器调用；返回当前这一分钟应当触发的条目（每条每天一次）。"""
        if not self.enabled:
            return []
        day = now.date().isoformat()
        if day != self._day:
            self._day = day
            self._fired = set()
        minute = now.strftime("%H:%M")
        out = []
        pending = set()
        for e in self.entries:
            key = f"{e['time']}|{e['state']}|{e.get('label', '')}"
            if e["time"] == minute and key not in self._fired and key not in pending:
                pending.add(key)
                out.append(e)
        if pending:
            # Publish all entries in this minute together. A failed write can retry.
            marked = self._fired | pending
            self.save.set("schedule_fired", {"day": day, "keys": sorted(marked)})
            self._fired = marked
        return out
