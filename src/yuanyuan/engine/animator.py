"""动画状态机（T1.5）—— 切换规则完全来自宠物包，引擎不内置任何具体宠物"""

from __future__ import annotations

import random
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QPixmap

from ..content.models import Behavior, PetPack
from ..life.journal import NEUTRAL
from .motion import greeting, CLIPS, EXPRESSIONS, GESTURES as GESTURES, available_gestures, idle_timing

EVENT_TRIGGERS = {"click", "double_click", "drag_start", "drag_end"}
AUTO_TRIGGERS = {"random", "idle_time", "stat"}
AUTO_DWELL_S = 3.0  # 全局最短停留：任何切换后 3s 内不做自动决策（防高频抖动，成熟桌宠惯例）


# Only reuse the existing spontaneous slot. Slow down held poses, not blinks
# or the frames entering/leaving a pose. Manual clips keep their original timing.
_ROUTINES = {
    "morning": (("stretch", "sniff", "peek"), 1.15),
    "noon": (("nap", "savor"), 1.7),
    "evening": (("savor", "nuzzle", "sniff"), 1.35),
    "night": (("nap",), 2.5),
}


def _local_hour():
    return time.localtime().tm_hour


class StateMachine(QObject):
    state_changed = pyqtSignal(str, str)  # old, new

    def __init__(self, pack: PetPack, pixmaps: dict[str, list[QPixmap]], stats_getter=None):
        super().__init__()
        self.pack = pack
        self.pixmaps = pixmaps
        self.stats_getter = stats_getter  # 返回养成数值 dict；None = 养成层未接入
        self.current = pack.startup_state or pack.default_state
        self._frame_t0 = time.monotonic()
        self._last_interaction = time.monotonic()
        self._behavior_until: float | None = (
            time.monotonic() + pack.startup_duration if pack.startup_state else None
        )
        self._locked = False  # 拖拽中：只允许 drag_end
        self.roaming = True
        self.idle_action = None
        self.doze_after = next((float(b.trigger.params["s"]) for b in pack.behaviors
                                if b.to_state == "dozy" and b.trigger.type == "idle_time"
                                and isinstance(b.trigger.params.get("s"), (int, float))), 120.)
        self.quiet_company = None
        self._last_auto = 0.0
        self.focus = None     # FocusTimer（M4.5 专注陪伴）：非 None 且 on 时不做自动决策
        self.gestures = available_gestures(pack, pixmaps)
        self._spontaneous = tuple(k for k in self.gestures if k not in EXPRESSIONS)
        self.subtle_motion = pack.path.name == "yuanyuan-silk"
        self.journal_source = None
        self._idle_cycle = None
        self._gesture = self._idle_clip = None
        self._next_gesture = self._frame_t0 + random.uniform(55, 95) if self._spontaneous else float("inf")
        self._decision_timer = QTimer(self)
        self._decision_timer.timeout.connect(self._tick)
        self._decision_timer.start(100)  # 10Hz 决策

    # ---- 播放 ----
    @property
    def gesturing(self) -> bool:
        return self._gesture is not None

    @property
    def manner(self):
        if not self.subtle_motion or not self.journal_source or (self.focus and self.focus.on):
            return NEUTRAL
        journal = self.journal_source()
        return journal.manner if journal else NEUTRAL

    @property
    def expression(self) -> str:
        return EXPRESSIONS.get(self._gesture, "")

    def play_gesture(self, key: str) -> bool:
        """手动点播计作一次交互，自动小动作不延后打盹。"""
        if not self._start_gesture(key, time.monotonic()):
            return False
        self._last_interaction = self._frame_t0
        return True

    def can_play_gesture(self, key: str) -> bool:
        return (key in self.gestures and self.current == "idle" and not self._locked
                and (not self.gesturing or self._idle_clip is not None) and self._behavior_until is None
                and not (self.focus is not None and self.focus.on))

    def _start_gesture(self, key: str, now: float) -> bool:
        if not self.can_play_gesture(key):
            return False
        self._idle_clip = None
        self._gesture = key
        self._last_auto = self._frame_t0 = now
        self._next_gesture = now + random.uniform(55, 95)
        return True

    def _gesture_frame(self, now: float) -> QPixmap | None:
        if self._gesture is None:
            return None
        quiet = self._idle_clip is not None and self.quiet_company and self.quiet_company.active(now)
        if not quiet and not (self.focus and self.focus.on):
            ms = (now - self._frame_t0) * 1000
            steps = (greeting(self.manner, self.pixmaps) if self._gesture == "greet"
                     else self._idle_clip if self._idle_clip and self.subtle_motion
                     else CLIPS[self._gesture])
            for name, index, duration in steps:
                if ms < duration:
                    return self.pixmaps[name][index]
                ms -= duration
        if self.expression:
            self._last_auto = now
        self._gesture = self._idle_clip = None
        self._frame_t0 = now
        return None

    def current_pixmap(self) -> QPixmap:
        if self.gesturing:
            frame = self._gesture_frame(time.monotonic())
            if frame is not None:
                return frame
        frames = self.pixmaps[self.current]
        state = self.pack.states[self.current]
        if len(frames) == 1 or state.fps <= 0:
            return frames[0]
        elapsed = time.monotonic() - self._frame_t0
        if state.timeline:
            ms = max(0, int(elapsed * 1000))
            timeline = state.timeline
            if state.loop:
                cycle, ms = divmod(ms, sum(duration for _, duration in timeline))
                if self.subtle_motion and self.current == "idle":
                    if cycle != self._idle_cycle:
                        self._idle_timing = idle_timing(timeline, cycle)
                        self._idle_cycle = cycle
                    timeline = self._idle_timing
            for index, duration in timeline:
                if ms < duration:
                    return frames[index]
                ms -= duration
            return frames[state.timeline[-1][0]]
        idx = int(elapsed * state.fps)
        if state.loop:
            idx %= len(frames)
        else:
            idx = min(idx, len(frames) - 1)
        return frames[idx]

    # ---- 引擎事件入口（窗口层调用）----
    def note_interaction(self) -> None:
        """用户产生了交互（点击/拖拽/菜单喂食），重置闲置计时"""
        self._last_interaction = time.monotonic()
        self._gesture = self._idle_clip = None

    def on_event(self, event: str) -> None:
        self.note_interaction()
        if event == "drag_end":
            self._locked = False
        for b in self.pack.behaviors:
            if b.trigger.type == event and self._can_fire(b):
                self.fire(b)
                return

    def on_sense(self, name: str) -> None:
        """感知事件（聚合器产出，主线程调用）→ 匹配宠物包里的 sense 行为"""
        if self.focus is not None and self.focus.on:
            return
        if self.quiet_company and self.quiet_company.active(time.monotonic()):
            return
        now = time.monotonic()
        if self.gesturing or self._behavior_until is not None or not self._dwell_ok(now):
            return
        for b in self.pack.behaviors:
            if (b.trigger.type == "sense" and b.trigger.params.get("event") == name
                    and self._cooldown_ok(b, now) and self._can_fire(b)):
                self.fire(b)
                return

    def _dwell_ok(self, now: float) -> bool:
        return now - self._last_auto >= AUTO_DWELL_S

    def _cooldown_ok(self, b: Behavior, now: float) -> bool:
        return now - getattr(b, "_last_fired", -1e18) >= b.cooldown

    # ---- 决策 ----
    def _idle_choices(self):
        # Bias the existing low-frequency slot, never schedule another visit.
        manner = self.manner
        preferred = {"pet": ("nuzzle", "savor"), "play_ball": ("stretch", "peek"),
                     "shake": ("wave", "thanks")}.get(manner.style, ())
        extra = tuple(k for k in preferred if k in self._spontaneous)
        return self._spontaneous + extra * round(manner.strength*2)

    def _daypart(self):
        if not self.subtle_motion or self.pack.path.name != "yuanyuan-silk":
            return None
        hour = _local_hour()
        if hour < 6 or hour >= 22:
            return "night"
        if hour < 9:
            return "morning"
        if 12 <= hour < 14:
            return "noon"
        if hour >= 20:
            return "evening"
        return None

    @property
    def resting_hours(self):
        return self._daypart() in ("noon", "night")

    def _start_idle(self, now):
        choices = self._idle_choices()
        routine = _ROUTINES.get(self._daypart())
        if routine:
            allowed, scale = routine
            choices = tuple(key for key in choices if key in allowed)
            if not choices:
                # Incomplete packs skip this slot instead of substituting a lively clip.
                self._next_gesture = now + random.uniform(55, 95)
                return
        key = random.choice(choices)
        if not self._start_gesture(key, now):
            return
        self._idle_clip = CLIPS[key]
        if routine:
            self._idle_clip = tuple(
                (name, i, round(ms*scale) if ms >= 270 and name != "idle"
                 and (name != "settle" or i == 4) else ms)
                for name, i, ms in self._idle_clip
            )

    def _tick(self) -> None:
        now = time.monotonic()
        if self.gesturing and self._gesture_frame(now) is not None:
            return
        if self._behavior_until is not None and now >= self._behavior_until:
            self._behavior_until = None
            self._transition(self.pack.default_state)
            return
        if self.focus is not None and self.focus.on:
            return  # 专注模式：安静陪坐，不做自动决策（点击/拖拽等事件不受限）
        if self._behavior_until is not None or not self._dwell_ok(now):
            return  # 最短停留期内不做自动决策
        if self.quiet_company and self.quiet_company.active(now):
            if self.current == "idle" and now-self._last_interaction > 5 and "dozy" in self.pixmaps:
                self._transition("dozy")
            return
        if (self.idle_action and self.current in ("idle", "hungry", "dozy", "sleep")
                and self.idle_action(self._last_interaction, now - self._last_interaction)):
            return
        for b in self.pack.behaviors:
            if b.trigger.type not in AUTO_TRIGGERS:
                continue
            if not self._cooldown_ok(b, now):
                continue  # 行为冷却中
            t = b.trigger.type
            if t == "random":
                every = b.trigger.params.get("every_s") or [60, 180]
                nxt = getattr(b, "_next_fire", None)
                if nxt is None:
                    b._next_fire = now + random.uniform(*map(float, every))  # noqa: B010
                    continue
                if now >= nxt:
                    b._next_fire = now + random.uniform(*map(float, every))
                    if b.to_state in ("walk", "excited") and self.resting_hours:
                        continue
                    if self._can_fire(b):
                        self.fire(b)
                        return
            elif t == "idle_time":
                if now - self._last_interaction >= float(b.trigger.params.get("s", 300)):
                    if self._can_fire(b):
                        self.fire(b)
                        return
            elif t == "stat":
                # 条件满足且可触发时立即触发；不满足（如被拖拽锁定）下个周期重试
                if self._stat_met(b.trigger.params) and self._can_fire(b):
                    self.fire(b)
                    return
        if (self._spontaneous and self.current == "idle" and now >= self._next_gesture
                and 25 <= now - self._last_interaction < self.doze_after - 5):
            self._start_idle(now)

    def _can_fire(self, b: Behavior) -> bool:
        if self._locked:
            return False
        if not self.roaming and self.pack.states[b.to_state].speed:
            return False
        if b.to_state == self.current:
            return False
        if not self._stat_met(b.require):
            return False
        return "*" in b.from_states or self.current in b.from_states

    def _stat_met(self, req: dict | None) -> bool:
        """数值条件判断（stat 触发器与 require 门槛共用）"""
        if not req:
            return True
        if self.stats_getter is None:
            return False
        vals = self.stats_getter()
        v = float(vals.get(req.get("stat"), 0.0))
        t = float(req.get("value", 0.0))
        op = req.get("op", "<")
        return {"<": v < t, "<=": v <= t, ">": v > t, ">=": v >= t, "==": v == t}[op]

    def force(self, state: str, duration: float | None = None) -> bool:
        """交互/系统强制切换（喂食动画、进化庆祝等）"""
        if self._locked or state not in self.pack.states:
            return False
        self._transition(state)
        self._behavior_until = time.monotonic() + duration if duration else None
        return True

    def fire(self, b: Behavior) -> None:
        self._transition(b.to_state)
        b._last_fired = time.monotonic()
        if b.duration:
            self._behavior_until = time.monotonic() + random.uniform(*b.duration)

    def _transition(self, new: str) -> None:
        self._gesture = self._idle_clip = None
        if new == self.current:
            return
        old, self.current = self.current, new
        now = time.monotonic()
        self._frame_t0 = now
        self._behavior_until = None
        self._last_auto = now  # 最短停留从这次切换起算
        if new == "drag":  # 进入拖拽态后锁住，直到 drag_end
            self._locked = True
        self.state_changed.emit(old, new)
