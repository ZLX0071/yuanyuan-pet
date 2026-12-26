"""提醒中心的有限操作记录。每次变更生成新列表，事务成功后才发布。"""
from __future__ import annotations

from dataclasses import dataclass, replace
import datetime as dt
import hashlib
import json
import math
from uuid import uuid4

from . import china_calendar, recurrence


def valid_time(value):
    return type(value) in (int, float) and 0 < value < 253402214400 and math.isfinite(value)


TIMING = ("due", "reminded", "snoozed", "awaiting_done")


def timing(note):
    """延后只保存时间与状态，用摘要检查正文或扩展字段是否已变化。"""
    data = json.dumps(note, sort_keys=True, ensure_ascii=False).encode()
    return {"digest": hashlib.sha256(data).hexdigest(), **{k: note[k] for k in TIMING if k in note}}


@dataclass(frozen=True)
class Change:
    before: dict
    after: dict
    positions: dict
    later: bool
    at: float
    token: str
    undoable: bool = True
    action: str = ""

    def subset(self, keys):
        def keep(data):
            return {k: v for k, v in data.items() if k in keys}
        return replace(self, before=keep(self.before), after=keep(self.after), positions=keep(self.positions))

    def valid(self):
        if not (isinstance(self.token, str) and len(self.token) == 32 and valid_time(self.at)
                and type(self.later) is bool and type(self.undoable) is bool
                and isinstance(self.positions, dict) and isinstance(self.before, dict)
                and isinstance(self.after, dict) and self.before.keys() == self.after.keys()):
            return False
        if self.action in ("新建记事", "编辑记事"):
            if not self.later or len(self.before) != 1:
                return False
            key, old = next(iter(self.before.items()))
            after = self.after[key]
            if not key.startswith("note:") or not isinstance(after, dict) or not isinstance(after.get("digest"), str):
                return False
            if self.action == "新建记事":
                return old is None
            return (isinstance(old, dict) and old.get("id") == key[5:]
                    and isinstance(old.get("text"), str))
        if self.action == "日历":
            if not self.later or self.before.keys() != {"work"}:
                return False
            return all(isinstance(state, dict) and china_calendar.valid(state.get("work"))
                       and isinstance(state.get("slots"), dict)
                       and all(k.startswith("repeat:") and valid_time(t) for k, t in state["slots"].items())
                       for state in (self.before["work"], self.after["work"]))
        if self.action not in ("", "新增", "修改", "跳过", "停止") or (self.action and not self.later):
            return False
        for key, value in self.before.items():
            if key.startswith("repeat:"):
                for pair, absent in ((value, self.action == "新增"), (self.after[key], self.action == "停止")):
                    if not isinstance(pair, list) or len(pair) != 2 or pair[1] is not None:
                        return False
                    if absent and pair[0] is not None:
                        return False
                    if not absent and not recurrence.valid_item(pair[0]):
                        return False
                continue
            if self.action:
                return False
            if key.startswith("note:"):
                pos = self.positions.get(key)
                if type(pos) is not int or not 0 <= pos < 2**31:
                    return False
                for note in ([value, self.after[key]] if self.later else [value]):
                    if not isinstance(note, dict):
                        return False
                    try:
                        if note.get("due") is not None:
                            dt.datetime.fromisoformat(note["due"]).timestamp()
                    except (TypeError, ValueError, OverflowError, OSError):
                        return False
                    if self.later:
                        if not isinstance(note.get("digest"), str):
                            return False
                    elif note.get("id") != key[5:] or not isinstance(note.get("text"), str):
                        return False
                if not self.later and self.after[key] is not None:
                    return False
                continue
            habit = key in ("water", "rest")
            if not habit and not key.startswith(("focus:", "calendar:")):
                return False
            for pair, exists in ((value, True), (self.after[key], self.later)):
                if not isinstance(pair, list) or len(pair) != 2:
                    return False
                item, schedule = pair
                if exists:
                    if not isinstance(item, dict) or not valid_time(item.get("at")):
                        return False
                elif item is not None:
                    return False
                if habit:
                    if not (isinstance(schedule, dict) and schedule.get("enabled") is True
                            and valid_time(schedule.get("next_at"))):
                        return False
                elif schedule is not None:
                    return False
        return True


def bounded(records):
    kept = []
    undo = completed = 0
    for record in reversed(records):
        if not record.before:
            continue
        if record.undoable:
            undo += 1
            if undo > 10:
                record = replace(record, undoable=False)
        if record.later:
            if not record.undoable:
                continue
        else:
            completed += 1
            if completed > 30:
                continue
        kept.append(record)
    return kept[::-1]


def load_records(raw):
    result = []
    seen = set()
    if isinstance(raw, list):
        for data in raw[-40:]:
            try:
                record = Change(**data)
            except TypeError:
                continue
            if record.valid() and record.token not in seen:
                result.append(record)
                seen.add(record.token)
    return bounded(result)


def append(records, before, after, positions, later, now, action=""):
    if action in ("新建记事", "编辑记事"):
        after = {key: timing(note) for key, note in after.items()}
    elif later:
        for key in before:
            if key.startswith("note:"):
                before[key] = timing(before[key])
                after[key] = timing(after[key])
    return bounded([*records, Change(before, after, positions, later, now, uuid4().hex, action=action)])
