"""本地日历周期。slot 是原定时刻，at 是本次实际提醒时刻。"""
import datetime as dt

WEEK = "一二三四五六日"


def valid_rule(rule):
    if not isinstance(rule, dict):
        return False
    try:
        start = dt.datetime.fromisoformat(rule["start"])
    except (KeyError, ValueError, TypeError):
        return False
    step, days = rule.get("step"), rule.get("days")
    return (start.tzinfo is None and 1970 <= start.year <= 9900
            and type(step) is int and 1 <= step <= 365 and isinstance(days, list)
            and len(days) <= 7 and all(type(day) is int and 0 <= day <= 6 for day in days)
            and days == sorted(set(days)))


def valid_item(item):
    if not isinstance(item, dict) or not valid_rule(item.get("rule")):
        return False
    try:
        year = dt.datetime.fromtimestamp(item.get("slot")).year
    except (ValueError, TypeError, OverflowError, OSError):
        return False
    return (isinstance(item.get("text"), str) and 0 < len(item["text"].strip()) <= 200
            and type(item.get("later")) is bool
            and all(type(item.get(k)) in (int, float) and 0 < item[k] < 253402214400
                    for k in ("at", "slot")) and year <= 9980)


def describe(rule):
    days, step = rule["days"], rule["step"]
    if not days:
        return "每天" if step == 1 else f"每 {step} 天"
    if step == 1 and days == list(range(5)):
        return "工作日"
    return ("每周" if step == 1 else f"每 {step} 周 · 周") + "、".join(WEEK[i] for i in days)


def occurrence(rule, reference, *, previous=False):
    """按本地日期直接定位所在周期，返回下一次，或最近一次（含当前）。"""
    start = dt.datetime.fromisoformat(rule["start"])
    days = rule["days"]
    anchor = start.date() - dt.timedelta(days=start.weekday() if days else 0)
    period = rule["step"] * (7 if days else 1)
    delta = (dt.datetime.fromtimestamp(reference).date() - anchor).days
    block = max(0, delta // period)
    candidates = []
    for i in (block, block - 1 if previous else block + 1):
        if i < 0:
            continue
        for offset in days or [0]:
            day = anchor + dt.timedelta(days=i * period + offset)
            value = dt.datetime.combine(day, start.time())
            if value >= start:
                stamp = value.timestamp()
                if (stamp <= reference) == previous:
                    candidates.append(stamp)
    if not candidates:
        raise ValueError("无有效提醒日期")
    return max(candidates) if previous else min(candidates)


def planned(text, rule, now):
    if not valid_rule(rule) or not isinstance(text, str) or not 0 < len(text.strip()) <= 200:
        raise ValueError("请检查提醒内容与周期")
    slot = occurrence(rule, now)
    return dict(text=text.strip(), rule=rule, slot=slot, at=slot, later=True)


def advance(item, now):
    return planned(item["text"], item["rule"], max(item["slot"], now))


def due(item, now):
    """未处理的旧期合并到最新一期，跨期延后以用户选择的时刻为准。"""
    if item["later"]:
        if item["at"] > now:
            return None
    elif now < item["slot"] or occurrence(item["rule"], item["slot"]) > now:
        return None
    slot = item["slot"]
    if now >= slot and occurrence(item["rule"], slot) <= now:
        slot = occurrence(item["rule"], now, previous=True)
    at = slot if slot > item["slot"] and slot > item["at"] else item["at"]
    return {**item, "slot": slot, "at": at, "later": False}
