"""仅保留本地自然日和允许的互动次数。日记与偏好共用一份可删除的记录。"""
from __future__ import annotations

from copy import copy
from datetime import date, timedelta

KEY = "companion_journal.v1"
LABELS = {
    "pet": "摸摸头", "stroke": "轻抚脸颊", "play_ball": "玩球", "shake": "握手",
    "bath": "洗澡", "feed": "喂食", "drink": "喂水", "food_refill": "添粮",
    "water_refill": "加水", "focus_done": "完成专注",
}
SOCIAL = ("pet", "play_ball", "shake")
RETENTION = 90
WINDOW = 14
DAILY_CAP = 3
MAX_COUNT = 9999


def _today():
    return date.today()


def _mapping(value):
    return value if isinstance(value, dict) else {}


class Journal:
    def __init__(self, save):
        self._save = save
        raw = _mapping(save.get(KEY))
        self.enabled = raw.get("enabled", True) is True
        self._days = {}
        self._replies = {}
        days = _mapping(raw.get("days"))
        replies = _mapping(raw.get("replies"))
        today = _today()
        # 只查询这 90 个有效键，过滤未来日期、非标准日期和任意输入。
        for age in range(RETENTION):
            day = (today - timedelta(days=age)).isoformat()
            entries = _mapping(days.get(day))
            counts = {key: n for key in LABELS
                      if type(n := entries.get(key)) is int and 0 < n <= MAX_COUNT}
            if not counts:
                continue
            self._days[day] = counts
            total = sum(counts.get(key, 0) for key in SOCIAL)
            n = replies.get(day)
            if type(n) is int and 0 < n <= total:
                self._replies[day] = n

    def _snapshot(self, today):
        # 统一使用同一天，避免午夜跨日时回应次数与当天互动分离。
        start = (today - timedelta(days=RETENTION-1)).isoformat()
        end = today.isoformat()
        days = {day: counts.copy() for day, counts in self._days.items() if start <= day <= end}
        replies = {day: count for day, count in self._replies.items() if day in days}
        return {"enabled": self.enabled, "days": days, "replies": replies}

    @property
    def data(self):
        return self._snapshot(_today())

    @property
    def days(self):
        return self.data["days"]

    @property
    def replies(self):
        return self.data["replies"]

    def record(self, kind, *, responding=False):
        """生成草稿。调用方将其 data 和养成数值同时提交，成功后再替换实例。"""
        today = _today()
        data = self._snapshot(today)
        draft = copy(self)
        draft._days, draft._replies = data["days"], data["replies"]
        if not self.enabled or type(kind) is not str or kind not in LABELS:
            return draft
        day = today.isoformat()
        counts = draft._days.setdefault(day, {})
        if counts.get(kind, 0) < MAX_COUNT:
            counts[kind] = counts.get(kind, 0) + 1
            if responding is True and kind in SOCIAL:
                draft._replies[day] = draft._replies.get(day, 0) + 1
        return draft

    def _commit(self, data):
        self._save.set(KEY, data)
        self.enabled = data["enabled"]
        self._days, self._replies = data["days"], data["replies"]
        return True

    def set_enabled(self, on):
        if type(on) is not bool or self.enabled == on:
            return False
        return self._commit({**self.data, "enabled": on})

    def forget(self, day):
        if isinstance(day, date):
            day = day.isoformat()
        data = self.data
        if type(day) is not str or day not in data["days"]:
            return False
        del data["days"][day]
        data["replies"].pop(day, None)
        return self._commit(data)

    def clear(self):
        # 即使可见记录为空，也覆盖库中可能尚未清掉的过期数据。
        return self._commit({"enabled": self.enabled, "days": {}, "replies": {}})

    @property
    def preference(self):
        """近两周越新权重越大。两日三次才算习惯，领先不足自身分数的两成不判。"""
        if not self.enabled:
            return None
        today = _today()
        scores = dict.fromkeys(SOCIAL, 0)
        active = scores.copy()
        totals = scores.copy()
        for age in range(WINDOW):
            counts = self._days.get((today - timedelta(days=age)).isoformat())
            if not counts:
                continue
            for kind in SOCIAL:
                n = counts.get(kind, 0)
                if kind == "pet":
                    n += counts.get("stroke", 0)
                n = min(n, DAILY_CAP)
                if n:
                    active[kind] += 1
                    totals[kind] += n
                    scores[kind] += n * (WINDOW-age)
        best, second, _ = sorted(SOCIAL, key=scores.get, reverse=True)
        if active[best] < 2 or totals[best] < 3 or scores[second] * 5 > scores[best] * 4:
            return None
        return best
