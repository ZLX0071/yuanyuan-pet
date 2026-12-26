"""跨重启的待处理提醒。记事沿用原存档，日历标题只从本机 ICS 读取。"""
from __future__ import annotations

import datetime as dt
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from uuid import uuid4

from yuanyuan.ai.notes import pending_notes, reschedule

from . import recurrence
from . import reminder_history as journal
from .reminder_history import valid_time as _valid_time


class ReminderInbox:
    JOURNAL = "reminder_history_v1"
    KEY = "reminder_inbox"
    HABITS = {"water": "喝杯水", "rest": "起身活动一下"}

    def __init__(self, save, reminders, calendar):
        self.save = save
        self.reminders = reminders
        self.calendar = calendar
        self.items = {}
        raw = save.get(self.JOURNAL, {})
        self.keep_history = isinstance(raw, dict) and raw.get("keep", True) is True
        self.records = journal.load_records(raw.get("records")) if self.keep_history else []
        saved = save.get(self.KEY)
        if not isinstance(saved, dict):
            return
        for key, item in saved.items():
            if not isinstance(item, dict) or not _valid_time(item.get("at")):
                continue
            if key.startswith("repeat:"):
                if recurrence.valid_item(item):
                    self.items[key] = item
                continue
            if key not in self.HABITS and not key.startswith(("calendar:", "focus:")):
                continue
            if key in self.HABITS and not reminders.is_enabled(key):
                continue
            self.items[key] = {"at": item["at"]}
            if "later" in item:
                self.items[key]["later"] = item["later"] is True
            if key in self.HABITS and self.items[key].get("later"):
                reminders.items[key]["next"] = item["at"]
            if key.startswith("focus:") and type(item.get("count")) is int:
                self.items[key]["count"] = item["count"]

    def record(self, focus, habits, calendar_batch):
        if focus:
            deadline = focus["deadline"]
            self.items[f"focus:{deadline}"] = {"at": deadline, "count": focus["count"]}
        for kind, _ in habits:
            self.items[kind] = {"at": self.reminders.items[kind]["next"]}
        for uid, stamp in calendar_batch:
            self.items["calendar:" + uid] = {"at": stamp}

    def wake(self, now):
        """唤醒日历、专注和重复事项。日常和记事由各自的调度器触发。"""
        ready = []
        for key, item in self.items.items():
            if key.startswith("repeat:"):
                updated = recurrence.due(item, now)
                if updated:
                    self.items[key] = updated
                    ready.append(key)
            elif key not in self.HABITS and item.get("later") and item["at"] <= now:
                item["later"] = False
                ready.append(key)
        return ready

    def persist(self, **changes):
        for kind in self.HABITS:
            if not self.reminders.is_enabled(kind):
                self.items.pop(kind, None)
            elif self.items.get(kind, {}).get("later"):
                self.items[kind]["at"] = self.reminders.items[kind]["next"]
        self.save.set_many({self.KEY: self.items, "reminders": self.reminders.snapshot(), **changes})

    @property
    def history(self):
        return [record for record in self.records if record.undoable]

    def _payload(self, records):
        return {"keep": self.keep_history, "records": [vars(r) for r in records] if self.keep_history else []}

    def enable_history(self):
        self.save.set(self.JOURNAL, {"keep": True, "records": [vars(r) for r in self.records]})
        self.keep_history = True

    def clear_history(self, keep):
        self.save.set(self.JOURNAL, {"keep": keep, "records": []})
        self.keep_history = keep
        self.records = []

    def _title(self, key, item):
        kind, _, ref = key.partition(":")
        if kind == "calendar":
            return self.calendar.title(ref) or "日历事项"
        if kind == "focus":
            return f"完成了 {item.get('count', 1)} 轮专注"
        if kind in ("note", "repeat"):
            return item["text"]
        return self.HABITS[key]

    def completed(self):
        rows = []
        for record in reversed(self.records):
            if not record.later:
                for key, state in record.before.items():
                    kind = key.partition(":")[0]
                    title = self._title(key, state if kind == "note" else state[0])
                    rows.append((record.token + "/" + key, kind, title, record.at, False))
        return rows

    def rows(self):
        rows = []
        for key, item in self.items.items():
            rows.append((key, key.partition(":")[0], self._title(key, item), item["at"], bool(item.get("later"))))
        for note in pending_notes(self.save):
            if not (note.get("awaiting_done") or note.get("snoozed")):
                continue
            try:
                stamp = dt.datetime.fromisoformat(note["due"]).timestamp()
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                continue
            rows.append(("note:" + note["id"], "note", note["text"], stamp, not note.get("awaiting_done")))
        return sorted(rows, key=lambda row: (row[4], row[3]))

    @contextmanager
    def _edit(self, keys):
        """事务提交成功后才更新内存计时器。记事与异步新增共用读写锁。"""
        items = self.items.copy()
        habits = self.reminders.snapshot()

        def stage(changes):
            changes.update({self.KEY: items, "reminders": habits})

        if any(key.startswith("note:") for key in keys):
            with self.save.edit_list("notes") as changes:
                notes = changes["notes"]
                yield items, habits, notes, changes
                stage(changes)
        else:
            changes = {}
            yield items, habits, [], changes
            stage(changes)
            self.save.set_many(changes)
        self.items = items
        for key in keys & self.HABITS.keys():
            self.reminders.items[key]["next"] = habits[key]["next_at"]

    @staticmethod
    def _states(keys, items, habits, notes):
        by_id = {"note:" + str(n.get("id")): n for n in notes}
        return {k: deepcopy(by_id.get(k) if k.startswith("note:") else [items.get(k), habits.get(k)])
                for k in keys}

    def change_repeat(self, action, now, *, key=None, text=None, rule=None):
        if action == "新增":
            key = "repeat:" + uuid4().hex
        elif not key or not key.startswith("repeat:") or key not in self.items:
            raise ValueError("重复事项已变化")
        with self._edit({key}) as (items, habits, notes, changes):
            before = self._states({key}, items, habits, notes)
            if action in ("新增", "修改"):
                items[key] = recurrence.planned(text, deepcopy(rule), now, original=items.get(key))
            elif action == "跳过":
                items[key] = recurrence.advance(items[key], now)
            elif action == "停止":
                del items[key]
            else:
                raise ValueError("无法识别的操作")
            after = self._states({key}, items, habits, notes)
            records = journal.append(self.records, before, after, {}, True, now, action)
            changes[self.JOURNAL] = self._payload(records)
        self.records = records
        return key

    def respond(self, key, later, now):
        # 托盘和记事窗口也可操作尚未到点的提醒，不进入提醒中心的撤销栈。
        self.apply_many([key], later, now, remember=False)

    def apply_many(self, keys, later, now, *, remember=True, target=None):
        """target 为统一的绝对时间。省略时保留原有逐条顺延十分钟的行为。"""
        if target is not None:
            if not later or not _valid_time(target) or int(target) <= now:
                raise ValueError("改期必须指定未来时间")
            target = int(target)
        keys = set(keys)
        visible = {row[0]: row for row in self.rows()}
        if remember:
            keys.intersection_update(visible)
            if target is not None:
                keys = {k for k in keys if not visible[k][4] or visible[k][3] != target}
        if not keys:
            return 0
        with self._edit(keys) as (items, habits, notes, changes):
            before = self._states(keys, items, habits, notes)
            positions = {"note:" + str(n.get("id")): i for i, n in enumerate(notes)
                         if "note:" + str(n.get("id")) in keys}
            for key in keys:
                row = visible.get(key)
                base = max(now, row[3]) if row and row[4] else now
                deadline = target if target is not None else base + 600
                if key.startswith("note:"):
                    if later and key in positions:
                        reschedule(notes[positions[key]], dt.datetime.fromtimestamp(deadline))
                    continue
                if key.startswith("repeat:") and not later:
                    items[key] = recurrence.advance(items[key], now)
                    continue
                if key in habits:
                    if not habits[key]["enabled"]:
                        continue
                    habits[key]["next_at"] = deadline if later else now + self.reminders.items[key]["every_s"]
                elif key not in items:
                    continue
                if later:
                    items[key] = {**items.get(key, {}), "at": deadline, "later": True}
                else:
                    items.pop(key, None)
            if not later:
                removed = set(positions.values())
                notes[:] = [n for i, n in enumerate(notes) if i not in removed]
            if remember:
                after = self._states(keys, items, habits, notes)
                ordered = [key for key in visible if key in keys and before[key] is not None]
                records = journal.append(self.records, {k: before[k] for k in ordered},
                                         {k: after[k] for k in ordered}, positions, later, now)
                changes[self.JOURNAL] = self._payload(records)
        if remember:
            self.records = records
        return len(keys)

    def _selected(self, ids):
        return [(r, k) for r in reversed(self.records) if not r.later
                for k in r.before if r.token + "/" + k in ids]

    def forget(self, ids):
        chosen = self._selected(ids)
        keys = {k for _, k in chosen}
        records = []
        for record in self.records:
            # 清除关联延后快照，也保留同批未选项与其他日期的同类记录。
            drop = keys if record.later else {k for k in keys if record.token + "/" + k in ids}
            records.append(record.subset(record.before.keys() - drop))
        records = journal.bounded(records)
        self.save.set(self.JOURNAL, self._payload(records))
        self.records = records
        return len(chosen)

    def undo(self):
        if not self.history:
            return 0, 0
        record = self.history[-1]
        return self._restore([(record, k) for k in record.before], undo=True)

    def reopen(self, ids):
        return self._restore(self._selected(ids), undo=False)

    def _restore(self, chosen, *, undo):
        """撤销精确回退。历史恢复直接进入待处理，保持当前日常周期。"""
        if not chosen:
            return 0, 0
        keys = {k for _, k in chosen}
        restored = {}
        with self._edit(keys) as (items, habits, notes, changes):
            current = self._states(keys, items, habits, notes)
            indices = {"note:" + str(n.get("id")): i for i, n in enumerate(notes)}
            insertions = []
            for record, key in chosen:
                if key in restored:
                    continue
                if not undo and key in self.HABITS:
                    if key in items or not habits[key]["enabled"]:
                        continue
                elif record.later and key.startswith("note:"):
                    if not current[key] or journal.timing(current[key]) != record.after[key]:
                        continue
                elif current[key] != record.after[key]:
                    continue
                restored[key] = record.token
                before = deepcopy(record.before[key])
                if key.startswith("note:"):
                    if record.later:
                        note = current[key]
                        for field in journal.TIMING:
                            note.pop(field, None)
                            if field in before:
                                note[field] = before[field]
                        before = note
                    if not undo:
                        before.update(reminded=True, awaiting_done=True)
                        before.pop("snoozed", None)
                    if key in indices:
                        notes[indices[key]] = before
                    else:
                        insertions.append((record.positions[key], before))
                else:
                    item, habit = before
                    if item is None:
                        items.pop(key, None)
                        continue
                    if not undo:
                        item["later"] = False
                    elif habit is not None:
                        habits[key] = habit
                    items[key] = item
            for pos, note in sorted(insertions, key=lambda pair: pair[0]):
                notes.insert(pos, note)
            records = []
            for r in self.records:
                remaining = {k for k in r.before if restored.get(k) != r.token}
                if undo and r is chosen[0][0]:
                    r = replace(r, undoable=False)
                records.append(r.subset(remaining))
            records = journal.bounded(records)
            changes[self.JOURNAL] = self._payload(records)
        self.records = records
        return len(restored), len(chosen) - len(restored)
