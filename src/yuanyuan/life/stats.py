"""养成数值与时间演化（T2.1/T2.2/T2.4）

数值：hunger 饱食度 / hydration 水分 / mood 心情（0~100，随时间衰减）；intimacy 亲密度（只涨不跌）。
交互效果与成长阈值来自宠物包 life 段（数据驱动）；离线按经过时间补偿（上限 24h）。
"""

from __future__ import annotations

import datetime
import math
import time

from ..content.models import PetPack
from .moments import BONDS, bond_at
from .journal import Journal, KEY as JOURNAL_KEY

DEFAULT_DECAY = {"hunger": 4.0, "hydration": 5.0, "mood": 3.0}  # 每小时
DEFAULT_INTERACTIONS = {
    "feed": {"hunger": 35, "mood": 12, "intimacy": 1, "state": "eat", "duration_s": 4},
    "pet": {"mood": 6, "intimacy": 1, "state": "excited", "duration_s": 2},
}
DEFAULT_GROWTH = [{"stage": "幼年期", "min_intimacy": 0}]
MAX_OFFLINE_H = 24.0
STOCK_KEY = "bowl_stock.v1"


def _number(value, default: float, maximum: float = 100.0) -> float:
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return number if math.isfinite(number) and 0 <= number <= maximum else default


class Evolution:
    def __init__(self, pack: PetPack, save):
        self.pack = pack
        self.save = save
        self.journal = Journal(save) if getattr(getattr(pack, "path", None), "name", "") == "yuanyuan-silk" else None
        self._pruned_on = None
        st = save.get("stats")
        if not isinstance(st, dict):
            st = {}
        self.hunger = _number(st.get("hunger"), 80.0)
        self.hydration = _number(st.get("hydration"), 80.0)
        self.mood = _number(st.get("mood"), 80.0)
        self.intimacy = _number(st.get("intimacy"), 0.0)

        stock = save.get(STOCK_KEY)
        if not isinstance(stock, dict):
            stock = {}
        # 旧档或损坏项默认有一份，仅明确的布尔 False 表示空碗。
        self.stock = {kind: stock.get(kind) is not False for kind in ("food", "water")}

        self.stage = self._stage_for(self.intimacy)  # 先定阶段，离线播报要用
        self._init_companionship()

        last = _number(save.get("last_seen"), time.time(), math.inf)
        offline_h = min(max((time.time() - last) / 3600.0, 0.0), MAX_OFFLINE_H)
        if offline_h > 0.02:
            self._decay(offline_h)
            print(f"[养成] 离开 {offline_h:.1f} 小时后回来：{self.summary()}", flush=True)

        self.save_stats()

    # ---- 演化 ----
    def _decay(self, hours: float) -> None:
        rates = self.pack.life_decay if isinstance(self.pack.life_decay, dict) else {}

        def rate(key: str) -> float:
            return _number(rates.get(key), DEFAULT_DECAY[key], math.inf)

        hunger_rate = rate("hunger")
        # 只对饱食低于 25 的时间额外扣分，饱食归零后仍计时。
        hungry_hours = 0.0
        if self.hunger < 25:
            hungry_hours = hours
        elif hunger_rate > 0:
            hungry_hours = max(0.0, hours - (self.hunger - 25) / hunger_rate)

        self.hydration = max(0.0, self.hydration - rate("hydration") * hours)
        self.hunger = max(0.0, self.hunger - hunger_rate * hours)
        mood_loss = rate("mood") * hours + 2.0 * hungry_hours
        self.mood = max(0.0, min(100.0, self.mood - mood_loss))

    def tick(self, hours: float) -> None:
        if hours > 0 and math.isfinite(hours):
            self._decay(hours)

    def _priority(self, filled: bool | None) -> str | None:
        """同值时先吃饭。可按碗的状态分别决定寻食或求助。"""
        needs = (("food", self.hunger), ("water", self.hydration))
        for kind, value in sorted(needs, key=lambda item: item[1]):
            if value < 30 and (filled is None or self.stock[kind] is filled):
                return kind
        return None

    def need(self) -> str | None:
        return self._priority(None)

    def available_need(self) -> str | None:
        return self._priority(True)

    def missing_need(self) -> str | None:
        return self._priority(False)

    def _commit(self, changes, kind=None, *, responding=False):
        """Publish a new journal only after the matching interaction commits."""
        journal = self.journal
        if journal and journal.enabled and kind:
            next_bond = bond_at(changes.get("stats", {}).get("intimacy", self.intimacy))
            growth = next_bond if next_bond != bond_at(self.intimacy) else ""
            journal = journal.record(kind, responding=responding, growth=growth)
            changes[JOURNAL_KEY] = journal.data
        if changes:
            self.save.set_many(changes)
            self.journal = journal

    def stroke(self):
        self._commit({}, "stroke")

    def refill(self, kind: str) -> bool:
        """每碗最多一份，添满不会改变饱食、水分或互动奖励。"""
        if kind not in ("food", "water") or self.stock[kind]:
            return False
        stock = {**self.stock, kind: True}
        self._commit({STOCK_KEY: stock}, kind + "_refill")
        self.stock = stock
        return True

    def take_meal(self, kind: str) -> bool:
        """抵达时重查需求，同一事务内扣除一份并更新养成数值。"""
        if kind is None or kind != self.available_need():
            return False
        return self._restore(kind, 80.0, from_bowl=True)

    def consume(self, kind: str, *, manual: bool = False) -> bool:
        """自主补给不影响手动互动奖励与冷却。手动喂食仍走 do("feed")。"""
        if manual:
            if kind != "water" or self.hydration >= 100:
                return False
        elif kind is None or kind != self.need():
            return False
        return self._restore(kind, 100.0 if manual else 80.0, from_bowl=False, manual=manual)

    def _restore(self, kind: str, level: float, *, from_bowl: bool, manual=False) -> bool:
        stats = self.as_dict()
        stats["hunger" if kind == "food" else "hydration"] = level
        changes = {"stats": stats, "last_seen": time.time()}
        if from_bowl:
            changes[STOCK_KEY] = {**self.stock, kind: False}
        self._commit(changes, "drink" if manual else None)
        if from_bowl:
            self.stock = changes[STOCK_KEY]
        self.hunger, self.hydration = stats["hunger"], stats["hydration"]
        return True

    # ---- 陪伴仪式感（M2.5-N3）：天数 / 连续陪伴 / 每日首喂双倍 ----
    def _init_companionship(self) -> None:
        today = datetime.date.today()
        self.first_day = str(self.save.get("first_day") or today.isoformat())
        self.streak = max(1, int(self.save.get("streak", 1) or 1))
        try:
            last = datetime.date.fromisoformat(self.save.get("last_active_date"))
        except (TypeError, ValueError):
            last = None
        # A one-day rollback can be travel across midnight. Never count it twice.
        self._active_day = last if last and last <= today + datetime.timedelta(days=1) else None

    def day_count(self) -> int:
        try:
            first = datetime.date.fromisoformat(self.first_day)
            return max(1, (datetime.date.today() - first).days + 1)
        except ValueError:
            return 1

    def stage_scale(self) -> float:
        """当前成长阶段对应的体型倍率（N4 成长可视化）"""
        current: dict = {"scale": 1.0}
        for s in (self.pack.growth_stages or []):
            if self.intimacy >= float(s.get("min_intimacy", 0)):
                current = s
        return float(current.get("scale", 1.0))

    # ---- 交互（效果来自宠物包 life.interactions；hunger 可为负=消耗）----
    @property
    def bond(self):
        return BONDS.get(bond_at(self.intimacy), "慢慢熟悉")

    @property
    def feeling(self):
        if self.journal and self.journal.manner.established and not self.need():
            moods = {
                "pet": ("想靠一靠", "安心依偎", "甜甜撒娇"),
                "shake": ("想握握手", "安静守候", "满心期待"),
                "play_ball": ("想歇一歇", "悠闲自在", "跃跃欲试"),
            }
            return moods[self.journal.manner.style][int(self.mood >= 45) + int(self.mood >= 70)]
        return "想被抱抱" if self.mood < 45 else "兴高采烈" if self.mood >= 70 else "自在放松"

    @property
    def visit_delay(self):
        minutes = 20 if self.intimacy >= 80 else 25 if self.intimacy >= 40 else 30
        return 60 * minutes

    def do(self, interaction_id: str, *, responding=False) -> tuple[str, float] | None:
        """执行交互。返回 (state, duration)；冷却中返回 ("__cooldown__", 0)。"""
        cfg = (self.pack.life_interactions or {}).get(interaction_id) \
            or DEFAULT_INTERACTIONS.get(interaction_id)
        if not cfg:
            return None
        today = datetime.date.today().isoformat()
        changes = {}
        gain_mul = 1.0
        if interaction_id == "feed" and self.save.get("last_feed_date") != today:
            gain_mul = 2.0  # 每日首喂双倍亲密度（稀缺感）
            changes["last_feed_date"] = today
        cd_min = float(cfg.get("cooldown_min", 0) or 0)
        if cd_min > 0:
            last_use = float(self.save.get(f"last_use_{interaction_id}", 0) or 0)
            if time.time() - last_use < cd_min * 60:
                return ("__cooldown__", 0.0)
            changes[f"last_use_{interaction_id}"] = time.time()
        mood_gain = float(cfg.get("mood", 0))
        bonus = responding and interaction_id in ("pet", "play_ball", "shake")
        if self.mood < 30:
            mood_gain *= 0.5  # 心情低落：蔫了，互动效果减半（数值耦合）
        if self.journal and mood_gain > 0:
            mood_gain += self.journal.comfort_gain(interaction_id, self.mood)
        stats = {
            "hydration": self.hydration,
            "hunger": max(0.0, min(100.0, self.hunger + float(cfg.get("hunger", 0)))),
            "mood": max(0.0, min(100.0, self.mood + mood_gain + (5 if bonus else 0))),
            "intimacy": min(100.0, self.intimacy + float(cfg.get("intimacy", 0)) * gain_mul + int(bonus)),
        }
        self._commit({**changes, "stats": stats, "last_seen": time.time()},
                     interaction_id, responding=responding)
        self.hunger, self.mood, self.intimacy = stats["hunger"], stats["mood"], stats["intimacy"]
        state = cfg.get("state")
        duration = float(cfg.get("duration_s", 0)) or None
        return (state, duration) if state else None

    # ---- 成长阶段（T2.4）----
    def _stage_for(self, intimacy: float) -> str:
        stages = self.pack.growth_stages or DEFAULT_GROWTH
        current = stages[0]
        for s in stages:
            if intimacy >= float(s.get("min_intimacy", 0)):
                current = s
        return current.get("stage", "幼年期")

    def check_growth(self) -> str | None:
        """阶段变化时返回新阶段名，否则 None"""
        new = self._stage_for(self.intimacy)
        if new != self.stage:
            self.stage = new
            self.save_stats()
            return new
        return None

    # ---- 状态机接口 / 持久化 ----
    def as_dict(self) -> dict:
        return {"hunger": self.hunger, "hydration": self.hydration,
                "mood": self.mood, "intimacy": self.intimacy}

    def save_stats(self) -> None:
        changes = {"stats": self.as_dict(), "last_seen": time.time()}
        today = datetime.date.today()
        if self.journal and today != self._pruned_on:
            changes[JOURNAL_KEY] = self.journal.data
        if self._pruned_on is None:
            changes["first_day"] = self.first_day
        if self._active_day is None or today > self._active_day:
            streak = self.streak + 1 if self._active_day == today - datetime.timedelta(days=1) else 1
            changes.update(last_active_date=today.isoformat(), streak=streak)
        self.save.set_many(changes)
        if "streak" in changes:
            self.streak = changes["streak"]
            self._active_day = today
        self._pruned_on = today

    def summary(self) -> str:
        return f"饱食 {self.hunger:.0f} / 水分 {self.hydration:.0f} / 心情 {self.mood:.0f} / 亲密度 {self.intimacy:.0f}（{self.stage}）"
