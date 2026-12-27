"""仅保留本地自然日和允许的互动次数。日记与偏好共用一份可删除的记录。"""
from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from datetime import date, timedelta

from .moments import BONDS, LIMIT, read_pins, scene_for
from .aftercare import KEY as CARE_KEY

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


def recent_week(data, today):
    """Seven local dates including today, with gaps kept and paused recall off."""
    if not data["enabled"]:
        return {}
    dates = ((today - timedelta(days=i)).isoformat() for i in range(6, -1, -1))
    return {day: data["days"].get(day, {}).copy() for day in dates}


def _today():
    return date.today()


def _mapping(value):
    return value if isinstance(value, dict) else {}


@dataclass(frozen=True)
class Manner:
    """A derived expression, never an extra saved profile."""
    style: str = ""
    strength: float = 0.
    days: int = 0

    @property
    def established(self):
        return self.strength >= .45


NEUTRAL = Manner()
HORIZON = 42


def _manner(days, today):
    # Share one vote across a day's activities. A hundred clicks in an
    # afternoon must not outweigh weeks spent playing together.
    scores = dict.fromkeys(SOCIAL, 0.)
    active = dict.fromkeys(SOCIAL, 0)
    for age in range(HORIZON):
        row = days.get((today - timedelta(days=age)).isoformat())
        if not row:
            continue
        counts = {k: min(DAILY_CAP, row.get(k, 0) + (row.get("stroke", 0) if k == "pet" else 0))
                  for k in SOCIAL}
        total = sum(counts.values())
        if total:
            for k, n in counts.items():
                active[k] += int(n > 0)
                scores[k] += n / total * (1-age/HORIZON)
    first, second, _ = sorted(SOCIAL, key=scores.get, reverse=True)
    lead = scores[first] - scores[second]
    if active[first] < 4 or scores[first] < 2 or lead < scores[first]*.2:
        return NEUTRAL
    return Manner(first, min(1., lead/12), active[first])


class Journal:
    def __init__(self, save):
        self._save = save
        self._manner_cache = None
        raw = _mapping(save.get(KEY))
        self.enabled = raw.get("enabled", True) is True
        self._days = {}
        self._replies = {}
        days = _mapping(raw.get("days"))
        replies = _mapping(raw.get("replies"))
        today = _today()
        self._pins = read_pins(_mapping(raw.get("pins")), today)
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

        growth = _mapping(raw.get("growth"))
        self._growth = {day: growth[day] for day in self._days
                        if isinstance(growth.get(day), str) and growth[day] in BONDS}

    def _snapshot(self, today):
        # 统一使用同一天，避免午夜跨日时回应次数与当天互动分离。
        start = (today - timedelta(days=RETENTION-1)).isoformat()
        end = today.isoformat()
        days = {day: counts.copy() for day, counts in self._days.items() if start <= day <= end}
        replies = {day: count for day, count in self._replies.items() if day in days}
        data = {"enabled": self.enabled, "days": days, "replies": replies}
        growth = {d: k for d, k in self._growth.items() if d in days}
        if growth:
            data["growth"] = growth
        if self._pins:
            data["pins"] = self._pins.copy()
        return data

    @property
    def pins(self):
        return self._pins.copy()

    def pin(self, day, keep):
        data = self.data
        pins = data.setdefault("pins", {})
        if type(day) is not str or type(keep) is not bool or (day in pins) == keep:
            return False
        if keep:
            if not self.enabled or day not in data["days"] or len(pins) >= LIMIT:
                return False
            pins[day] = (data.get("growth", {}).get(day)
                         or scene_for(data["days"][day], day in data["replies"]))
        else:
            del pins[day]
            if not pins:
                del data["pins"]
        return self._commit(data)

    @property
    def data(self):
        return self._snapshot(_today())

    @property
    def days(self):
        return self.data["days"]

    @property
    def replies(self):
        return self.data["replies"]

    def record(self, kind, *, responding=False, growth=""):
        """生成草稿。调用方将其 data 和养成数值同时提交，成功后再替换实例。"""
        today = _today()
        data = self._snapshot(today)
        draft = copy(self)
        draft._manner_cache = None
        draft._days, draft._replies = data["days"], data["replies"]
        if not self.enabled or type(kind) is not str or kind not in LABELS:
            return draft
        day = today.isoformat()
        draft._growth = data.get("growth", {})
        if growth in BONDS:
            draft._growth[day] = growth
        counts = draft._days.setdefault(day, {})
        if counts.get(kind, 0) < MAX_COUNT:
            counts[kind] = counts.get(kind, 0) + 1
            if responding is True and kind in SOCIAL:
                draft._replies[day] = draft._replies.get(day, 0) + 1
        return draft

    def _commit(self, data, *, forget_day=None, clear_care=False):
        # Privacy changes and cancellation must survive a crash together.
        care = self._save.get(CARE_KEY)
        if care is not None and (clear_care or (forget_day and _mapping(care).get("day") == forget_day)):
            self._save.set_many({KEY: data, CARE_KEY: None})
        else:
            self._save.set(KEY, data)
        self._manner_cache = None
        self.enabled = data["enabled"]
        self._growth = data.get("growth", {})
        self._pins = data.get("pins", {})
        self._days, self._replies = data["days"], data["replies"]
        return True

    def set_enabled(self, on):
        if type(on) is not bool or self.enabled == on:
            return False
        return self._commit({**self.data, "enabled": on}, clear_care=not on)

    def forget(self, day):
        if isinstance(day, date):
            day = day.isoformat()
        data = self.data
        if type(day) is not str or (day not in data["days"] and day not in self._pins):
            return False
        data["days"].pop(day, None)
        for key in ("pins", "growth"):
            if key in data:
                data[key].pop(day, None)
                if not data[key]:
                    del data[key]
        data["replies"].pop(day, None)
        return self._commit(data, forget_day=day)

    def clear(self):
        # 即使可见记录为空，也覆盖库中可能尚未清掉的过期数据。
        return self._commit({"enabled": self.enabled, "days": {}, "replies": {}}, clear_care=True)

    @property
    def manner(self):
        if not self.enabled:
            return NEUTRAL
        today = _today()
        if self._manner_cache is None or self._manner_cache[0] != today:
            self._manner_cache = today, _manner(self._days, today)
        return self._manner_cache[1]

    @property
    def favorite(self):
        """Recent choices lead. An established habit bridges a gap in visits."""
        return self.preference or (self.manner.style if self.manner.established else None)

    def comfort_gain(self, kind, mood):
        # Use the pre-commit day's count. A failed save never spends the bonus.
        manner = self.manner
        if not manner.established or manner.style != kind or mood >= 70:
            return 0
        if self._days.get(_today().isoformat(), {}).get(kind):
            return 0
        return round((3 if mood < 45 else 2) * manner.strength)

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
