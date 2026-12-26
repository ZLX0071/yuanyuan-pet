"""跨重启的待处理提醒。记事沿用原存档，日历标题只从本机 ICS 读取。"""
from __future__ import annotations

import datetime as dt
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from uuid import uuid4

from yuanyuan.ai.notes import local_due, pending_notes, reschedule, restore_note_ids

from . import china_calendar, recurrence
from .calendar_updates import CalendarUpdates, LOG
from . import reminder_history as journal
from .reminder_history import valid_time as _valid_time


class ReminderInbox:
    WORK = "work_calendar_v1"
    JOURNAL = "reminder_history_v1"
    KEY = "reminder_inbox"
    HABITS = {"water": "喝杯水", "rest": "起身活动一下"}

    def __init__(self, save, reminders, calendar):
        self.save = save
        restore_note_ids(save)
        self.reminders = reminders
        self.calendar = calendar
        self.items = {}
        work = save.get(self.WORK)
        self.work = work if china_calendar.valid(work) else {"years": {}, "exceptions": {}}
        raw = save.get(self.JOURNAL, {})
        self.keep_history = isinstance(raw, dict) and raw.get("keep", True) is True
        self.updates = CalendarUpdates(save, self.keep_history)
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

    def record(self, focus, habits, calendar_batch, *, target=None):
        target = self.items if target is None else target
        if focus:
            deadline = focus["deadline"]
            target[f"focus:{deadline}"] = {"at": deadline, "count": focus["count"]}
        for kind, _ in habits:
            target[kind] = {"at": self.reminders.items[kind]["next"]}
        for uid, stamp in calendar_batch:
            target["calendar:" + uid] = {"at": stamp}

    def _ready(self, now):
        """唤醒日历、专注和重复事项。日常和记事由各自的调度器触发。"""
        ready = {}
        for key, item in self.items.items():
            if key.startswith("repeat:"):
                updated = recurrence.due(item, now, self.work)
                if updated:
                    ready[key] = updated
            elif key not in self.HABITS and item.get("later") and item["at"] <= now:
                ready[key] = {**item, "later": False}
        return ready

    def wake(self, now):
        ready = self._ready(now)
        self.items.update(ready)
        return list(ready)

    def collect_due(self, now, focus, habits, notes):
        """将一批到期项与日程去重状态一起提交。失败时保持内存和数据库一致。"""
        ready = self._ready(now)
        calendar = self.calendar
        if not (focus or habits or notes or ready or calendar.batch or calendar.quiet_since is not None):
            return []
        keys = {kind for kind, _ in habits} | {"note:" + n["id"] for n in notes}
        try:
            with self._edit(keys) as (items, timers, stored, changes):
                items.update(ready)
                self.record(focus, habits, calendar.batch, target=items)
                for kind, _ in habits:
                    timers[kind]["next_at"] = now + self.reminders.items[kind]["every_s"]
                for note in stored:
                    if isinstance(note, dict) and "note:" + str(note.get("id")) in keys:
                        note.update(reminded=True, awaiting_done=True)
                        note.pop("snoozed", None)
                changes.update(calendar.delivery_fields(), focus_notice=None)
        except Exception:
            calendar.rollback_batch()
            raise
        calendar.quiet_since = None
        return list(ready)

    def persist(self, **changes):
        items = self.items.copy()
        for kind in self.HABITS:
            if not self.reminders.is_enabled(kind):
                items.pop(kind, None)
            elif items.get(kind, {}).get("later"):
                items[kind] = dict(items[kind], at=self.reminders.items[kind]["next"])
        self.save.set_many({self.KEY: items, "reminders": self.reminders.snapshot(), **changes})
        self.items = items

    @property
    def history(self):
        return [record for record in self.records if record.undoable]

    def _payload(self, records):
        return {"keep": self.keep_history, "records": [vars(r) for r in records] if self.keep_history else []}

    def enable_history(self):
        self.save.set_many({self.JOURNAL: {"keep": True, "records": [vars(r) for r in self.records]},
                            LOG: self.updates.events})
        self.updates.keep = True
        self.keep_history = True

    def clear_history(self, keep):
        self.save.set_many({self.JOURNAL: {"keep": keep, "records": []}, LOG: []})
        self.updates.keep = keep
        self.updates.events = []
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

    def rows(self, *, scheduled=False):
        rows = []
        for key, item in self.items.items():
            rows.append((key, key.partition(":")[0], self._title(key, item), item["at"], bool(item.get("later"))))
        for note in pending_notes(self.save):
            if not (scheduled or note.get("awaiting_done") or note.get("snoozed")):
                continue
            try:
                stamp = dt.datetime.fromisoformat(note["due"]).timestamp()
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                continue
            rows.append(("note:" + note["id"], "note", note["text"], stamp, not note.get("awaiting_done")))
        return sorted(rows, key=lambda row: (row[4], row[3]))

    def upcoming(self):
        """只看已排期的下一次，不提前触发或改变待处理数量。"""
        return [row for row in self.rows(scheduled=True) if row[4]]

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
        by_id = {"note:" + str(n.get("id")): n for n in notes if isinstance(n, dict)}
        return {k: deepcopy(by_id.get(k) if k.startswith("note:") else [items.get(k), habits.get(k)])
                for k in keys}

    def change_note(self, action, now, original=None, *, text=None, due=None):
        """记事窗与提醒中心共用事务和撤销栈。只处理用户实际看到的版本。"""
        creating = action == "新建记事"
        if creating != (original is None) or action not in ("新建记事", "编辑记事", "完成", "延后", "删除"):
            raise ValueError("记事操作无效。")
        note_id = uuid4().hex if creating else original["id"]
        key = "note:" + note_id
        with self._edit({key}) as (_, _, notes, changes):
            found = [i for i, n in enumerate(notes) if isinstance(n, dict) and n.get("id") == note_id]
            if not creating and (len(found) != 1 or notes[found[0]] != original):
                raise ValueError("记事已变化，请重新查看。")
            pos = len(notes) if creating else found[0]
            value = deepcopy(original)
            if action in ("新建记事", "编辑记事"):
                if not isinstance(text, str) or not text.strip() or len(text.strip()) > 500:
                    raise ValueError("请输入 1 到 500 个字。")
                if creating:
                    value = dict(id=note_id, created=dt.datetime.fromtimestamp(now).isoformat(),
                                 reminded=False, due=None)
                value["text"] = text.strip()
                if due != value.get("due"):
                    if due is not None:
                        target = local_due({"due": due})
                        if target is None or target.timestamp() <= now:
                            raise ValueError("提醒时间已经过去，请重新选择。")
                    value.update(due=due, reminded=False)
                    value.pop("awaiting_done", None)
                    value.pop("snoozed", None)
                if value == original:
                    return note_id
                notes[pos:pos+1] = [value]
            elif action == "延后":
                reschedule(value, dt.datetime.fromtimestamp(now + 600))
                notes[pos] = value
            else:
                notes.pop(pos)
                value = None
            if action == "删除":
                records = journal.bounded([r.subset(r.before.keys() - {key}) for r in self.records])
            else:
                kind = action if action in ("新建记事", "编辑记事") else ""
                records = journal.append(self.records, {key: original}, {key: value}, {key: pos},
                                         action != "完成", now, kind)
            changes[self.JOURNAL] = self._payload(records)
        self.records = records
        return note_id

    def change_repeat(self, action, now, *, key=None, text=None, rule=None):
        if action == "新增":
            key = "repeat:" + uuid4().hex
        elif not key or not key.startswith("repeat:") or key not in self.items:
            raise ValueError("重复事项已变化")
        with self._edit({key}) as (items, habits, notes, changes):
            before = self._states({key}, items, habits, notes)
            if action in ("新增", "修改"):
                items[key] = recurrence.planned(text, deepcopy(rule), now, original=items.get(key), work=self.work)
            elif action == "跳过":
                items[key] = recurrence.advance(items[key], now, self.work)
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

    def apply_many(self, keys, later, now, *, remember=True, target=None, scheduled=False):
        """target 为统一的绝对时间。省略时保留原有逐条顺延十分钟的行为。"""
        if target is not None:
            if not later or not _valid_time(target) or int(target) <= now:
                raise ValueError("改期必须指定未来时间")
            target = int(target)
        keys = set(keys)
        visible = {row[0]: row for row in (self.upcoming() if scheduled else self.rows())}
        if remember:
            keys.intersection_update(visible)
            if target is not None:
                keys = {k for k in keys if not visible[k][4] or visible[k][3] != target}
        if not keys:
            return 0
        with self._edit(keys) as (items, habits, notes, changes):
            before = self._states(keys, items, habits, notes)
            positions = {"note:" + str(n.get("id")): i for i, n in enumerate(notes)
                         if isinstance(n, dict) and "note:" + str(n.get("id")) in keys}
            for key in keys:
                row = visible.get(key)
                base = max(now, row[3]) if row and row[4] else now
                deadline = target if target is not None else base + 600
                if key.startswith("note:"):
                    if later and key in positions:
                        reschedule(notes[positions[key]], dt.datetime.fromtimestamp(deadline))
                    continue
                if key.startswith("repeat:") and not later:
                    items[key] = recurrence.advance(items[key], now, self.work)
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

    def missing_work_year(self, today):
        if any(item.get("rule", {}).get("calendar") == "CN" for item in self.items.values()):
            missing = china_calendar.missing_year(today, self.work)
            if missing not in self.updates.pending(self.work, today):
                return missing
        return None

    def update_work(self, work, now):
        if not china_calendar.valid(work):
            raise ValueError("日历数据异常")
        if self.work == work:
            return 0
        work = deepcopy(work)
        updates = recurrence.calendar_changes(self.items, self.work, work, now)
        before = {"work": {"work": self.work, "slots": {k: self.items[k]["slot"] for k in updates}}}
        after = {"work": {"work": work, "slots": {k: v["slot"] for k, v in updates.items()}}}
        records = journal.append(self.records, before, after, {}, True, now, "日历")
        self._commit_work(work, updates, records, now)
        return len(updates)

    def _commit_work(self, work, updates, records, now, undo=False):
        items = {**self.items, **updates}
        changes = {self.WORK: work, self.KEY: items, self.JOURNAL: self._payload(records)}
        self.updates.applied(self.work, work, now, len(updates), undo, changes)
        self.work, self.items, self.records = work, items, records

    def _undo_work(self, record, now):
        old, new = record.before["work"], record.after["work"]
        if self.work != new["work"]:
            raise ValueError("日历已变化")
        updates = recurrence.calendar_changes(self.items, self.work, old["work"], now, undo=True)
        skipped = 0
        for key, slot in old["slots"].items():
            item = self.items.get(key)
            if (item and item["later"] and item["slot"] == item["at"] == new["slots"].get(key)
                    and slot > now and item["at"] > now):
                updates[key] = {**item, "slot": slot, "at": slot}
            else:
                skipped += 1
        self._commit_work(old["work"], updates, [r for r in self.records if r is not record], now, undo=True)
        return 1, skipped

    def undo(self, now=None):
        if not self.history:
            return 0, 0
        record = self.history[-1]
        if record.action == "日历":
            return self._undo_work(record, record.at if now is None else now)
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
            indices = {"note:" + str(n.get("id")): i for i, n in enumerate(notes) if isinstance(n, dict)}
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
                    if record.action == "新建记事":
                        notes.pop(indices[key])
                        continue
                    if record.later and not record.action:
                        note = current[key]
                        for field in journal.TIMING:
                            note.pop(field, None)
                            if field in before:
                                note[field] = before[field]
                        before = note
                    if not undo and local_due(before) is not None:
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
