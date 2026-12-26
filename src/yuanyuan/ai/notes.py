"""对话式记事（M4.5-F-B）：聊天里说"周三交 PRD"→ LLM 抽取结构化事项 → 本地存储 → 到期提醒。

隐私：记事只存本地 SQLite。抽取是额外一次 LLM 调用，先过启发式闸门（含"记/提醒"等词才触发）。
"""

from __future__ import annotations

import datetime
import json
import re
import uuid

from .provider import Provider, AIError

NOTE_HINTS = re.compile(r"记|提醒|别忘了|记得|要交|开会|交稿|买|预约|deadline|ddl", re.I)
NOTE_VIEW_RE = re.compile(r"看(一?下)?记事|我的记事|记事列表|有什么记事")

_EXTRACT_SYS = (
    "从用户消息中提取待办事项。今天是 {today}（{weekday}）。"
    '只输出一个 JSON 对象：{{"is_note": true/false, "text": "事项简述(20字内)", '
    '"due": "YYYY-MM-DD HH:MM 或 null"}}。'
    "相对时间（周三/明天下午三点）按今天推算成具体日期时间；没有明确时间就是 null；"
    "如果用户不是在记事或要提醒，is_note 为 false。不要输出 JSON 以外的任何内容。"
)


def looks_like_note(text: str) -> bool:
    return bool(NOTE_HINTS.search(text)) and len(text) <= 120


def extract_note(provider: Provider, user_text: str) -> dict | None:
    """抽取记事；不是记事/解析失败返回 None（fail-open，不影响正常聊天）。"""
    if not looks_like_note(user_text):
        return None
    today = datetime.date.today()
    weekday = "周" + "一二三四五六日"[today.weekday()]
    reply, _ = provider.chat([
        {"role": "system", "content": _EXTRACT_SYS.format(today=today.isoformat(), weekday=weekday)},
        {"role": "user", "content": user_text},
    ])
    match = re.search(r"\{.*\}", reply, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if data.get("is_note") is not True or not isinstance(data.get("text"), str) or not data["text"].strip():
        return None
    note = {
        "id": uuid.uuid4().hex[:8],
        "text": data["text"].strip()[:80],
        "due": data.get("due") if isinstance(data.get("due"), str) else None,
        "created": datetime.datetime.now().isoformat(timespec="minutes"),
        "reminded": False,
    }
    if note["due"]:
        try:
            datetime.datetime.fromisoformat(str(note["due"]))
        except ValueError:
            note["due"] = None
    return note


def local_note_reply(save, text: str, now: datetime.datetime | None = None) -> str:
    """显式记事口令只在本机解析，支持相对时长、今天/明天和完整日期。"""
    now = now or datetime.datetime.now()
    body = text.strip().removeprefix("记一下").lstrip(" ：:")
    relative = re.match(r"(\d+)\s*(分钟|小时)后", body)
    absolute = re.match(r"(?:(今天|明天|\d{4}-\d{2}-\d{2})\s*)?(\d+)[:：](\d+)", body)
    due = None
    try:
        if relative:
            amount, unit = relative.groups()
            minutes = int(amount) * (60 if unit == "小时" else 1)
            due = now + datetime.timedelta(minutes=minutes)
            body = body[relative.end():].strip()
        elif absolute:
            day, hour, minute = absolute.groups()
            if day in (None, "今天", "明天"):
                date = now.date() + datetime.timedelta(days=int(day == "明天"))
            else:
                date = datetime.date.fromisoformat(day)
            if len(hour) > 2 or len(minute) != 2:
                raise ValueError
            due = datetime.datetime.combine(date, datetime.time(int(hour), int(minute)), now.tzinfo)
            body = body[absolute.end():].strip()
    except (ValueError, OverflowError):
        return "时间格式有误，未保存。试试「记一下 明天 09:30 开会」。"
    if due and due <= now:
        return "请选择未来的时间，未保存。试试「记一下 10分钟后 喝水」。"
    if not body:
        return "还缺记事内容，试试「记一下 买狗粮」。"
    stamp = due.isoformat(" ", timespec="seconds" if relative else "minutes") if due else None
    add_note(save, {"id": uuid.uuid4().hex, "text": body, "due": stamp,
                    "created": now.isoformat(), "reminded": False})
    return f"记在本机啦，{stamp} 提醒你。" if stamp else "记在本机啦，这条没有定时提醒。"


# ---- 存储（Save KV；全部本地）----

def _needs_defaults(note):
    return (isinstance(note, dict)
            and (isinstance(note.get("text"), str) or local_due(note) is not None)
            and (not note.get("id") or not note.get("text")))


def _with_defaults(note):
    if not _needs_defaults(note):
        return note
    return dict(note, id=note.get("id") or uuid.uuid4().hex, text=note.get("text") or "未命名记事")


def restore_note_ids(save):
    """早期存档可能只有日期。首次装载时补齐字段，在写入锁内重新读取。"""
    notes = save.get("notes")
    if isinstance(notes, list) and any(map(_needs_defaults, notes)):
        with save.edit_list("notes") as changes:
            changes["notes"] = [_with_defaults(note) for note in changes["notes"]]


def add_note(save, note: dict) -> None:
    with save.edit_list("notes") as changes:
        changes["notes"].append(_with_defaults(note))


def pending_notes(save) -> list[dict]:
    notes = save.get("notes", [])
    if not isinstance(notes, list):
        return []
    return [n for n in notes if isinstance(n, dict) and isinstance(n.get("id"), str)
            and n["id"] and isinstance(n.get("text"), str)
            and (not n.get("reminded") or n.get("awaiting_done"))]


def local_due(note):
    """旧数据可能包含 UTC、时区偏移、无时间或无效字符串。"""
    try:
        value = datetime.datetime.fromisoformat(note.get("due"))
        return datetime.datetime.fromtimestamp(value.timestamp())
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def due_notes(save, now: datetime.datetime) -> list[dict]:
    out = []
    for n in pending_notes(save):
        if n.get("reminded") or not n.get("due"):
            continue
        try:
            due = datetime.datetime.fromisoformat(str(n["due"]).replace("Z", "+00:00"))
            # 旧记录为本机时间，部分模型返回带 UTC 偏移的时间。
            if due.tzinfo is not None or now.tzinfo is not None:
                due = due.astimezone()
                now = now.astimezone()
            if due <= now:
                out.append(n)
        except (ValueError, OverflowError, OSError):
            continue
    return out


def mark_reminded(save, note_id: str, *, keep_pending: bool = False) -> None:
    mark_many_reminded(save, {note_id}, keep_pending=keep_pending)


def mark_many_reminded(save, ids: set[str], *, keep_pending: bool = False) -> None:
    """一次更新同批到期的记事，避免大量积压时重复写整份列表。"""
    with save.edit_list("notes") as changes:
        for n in changes["notes"]:
            if isinstance(n, dict) and isinstance(n.get("id"), str) and n["id"] in ids:
                n["reminded"] = True
                n.pop("snoozed", None)
                n["awaiting_done"] = keep_pending


def reschedule(note: dict, due: datetime.datetime) -> None:
    note.update(due=due.isoformat(" ", timespec="seconds"), reminded=False, snoozed=True)
    note.pop("awaiting_done", None)


def snooze_note(save, note_id: str, now: datetime.datetime) -> bool:
    """从点击时刻重新安排十分钟后的提醒，保留原 ID 和扩展字段。"""
    with save.edit_list("notes") as changes:
        for note in changes["notes"]:
            if note.get("id") == note_id:
                reschedule(note, now + datetime.timedelta(minutes=10))
                return True
    return False


def delete_note(save, note_id: str) -> None:
    """完成/删除：直接从列表移除。"""
    with save.edit_list("notes") as changes:
        changes["notes"] = [n for n in changes["notes"] if n.get("id") != note_id]
