"""提醒调度（T3.4 + P0-3 免打扰）：喝水 / 久坐。全屏/静默/免打扰时段自动延后。"""

from __future__ import annotations

import datetime

DEFAULT_REMINDERS = {
    "water": {"every_min": 45, "message": "汪！陪你去接杯水嘛…", "enabled": True},
    "rest": {"every_min": 60, "message": "盯屏幕很久啦，站起来伸个懒腰！", "enabled": True},
}


def in_dnd(cfg: dict | None, now: datetime.datetime) -> bool:
    """免打扰时段判定；支持跨午夜窗口（如 23:00-08:00）。cfg: {enabled,start,end}"""
    if not isinstance(cfg, dict) or not cfg.get("enabled"):
        return False
    try:
        start = datetime.time.fromisoformat(str(cfg.get("start", "23:00")))
        end = datetime.time.fromisoformat(str(cfg.get("end", "08:00")))
    except ValueError:
        return False
    if start.tzinfo or end.tzinfo:  # 配置只接受本地钟表时间
        return False
    cur = now.time()
    if start <= end:
        return start <= cur < end
    return cur >= start or cur < end  # 跨午夜


class ReminderScheduler:
    def __init__(self, pack_sense_cfg: dict | None, t0: float = 0.0):
        cfg = pack_sense_cfg.get("reminders") if isinstance(pack_sense_cfg, dict) else None
        self.items: dict[str, dict] = {}
        for kind, default in DEFAULT_REMINDERS.items():
            item = dict(default)
            override = cfg.get(kind) if isinstance(cfg, dict) else None
            if isinstance(override, dict):
                item.update(override)
            try:
                minutes = float(item["every_min"])
            except (TypeError, ValueError, OverflowError):
                minutes = 0
            if not 0 < minutes <= 2**31 - 1:  # QSpinBox 接受有符号 32 位整数
                minutes = default["every_min"]
            item["every_min"] = minutes
            item["every_s"] = minutes * 60
            if not isinstance(item["message"], str) or not item["message"].strip():
                item["message"] = default["message"]
            item["next"] = t0 + item["every_s"]
            self.items[kind] = item

    def restore(self, saved, now: float) -> None:
        for kind, item in self.items.items():
            prior = saved.get(kind) if isinstance(saved, dict) else None
            deadline = prior.get("next_at") if isinstance(prior, dict) else None
            if (self.is_enabled(kind) and type(deadline) in (int, float)
                    and 0 < deadline <= now + max(600, item["every_s"])):
                item["next"] = deadline

    def snapshot(self) -> dict:
        return {kind: {"enabled": item["enabled"], "every_min": item["every_min"],
                       "next_at": item["next"] if item["enabled"] else None}
                for kind, item in self.items.items()}

    def set_enabled(self, kind: str, enabled: bool, now: float | None = None) -> None:
        if kind in self.items:
            if enabled and not self.is_enabled(kind) and now is not None:
                self.mark_fired(kind, now)
            self.items[kind]["enabled"] = enabled

    def is_enabled(self, kind: str) -> bool:
        return bool(self.items.get(kind, {}).get("enabled", False))

    def due(self, now: float) -> list[tuple[str, str]]:
        """到期的提醒。调用方若因全屏/静默跳过，不要调 mark_fired → 下个周期继续到期（延后语义）。"""
        return [(kind, it["message"]) for kind, it in self.items.items()
                if it.get("enabled", True) and now >= it["next"]]

    def respond(self, kind: str, now: float, *, snooze: bool) -> bool:
        if not self.is_enabled(kind):
            return False
        item = self.items[kind]
        item["next"] = now + (600 if snooze else item["every_s"])
        return True

    def mark_fired(self, kind: str, now: float) -> None:
        if kind in self.items:
            self.items[kind]["next"] = now + self.items[kind]["every_s"]
