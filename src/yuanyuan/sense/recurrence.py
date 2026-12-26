"""本地日历周期。slot 是原定时刻，at 是本次实际提醒时刻。"""
import datetime as dt

from . import china_calendar as china

WEEK = "一二三四五六日"


def valid_rule(rule):
    if not isinstance(rule, dict):
        return False
    try:
        start = dt.datetime.fromisoformat(rule["start"])
    except (KeyError, ValueError, TypeError):
        return False
    step, days = rule.get("step"), rule.get("days")
    if rule.get("calendar", "") not in ("", "CN"):
        return False
    if rule.get("calendar") == "CN" and (days != list(range(5)) or step != 1):
        return False
    overrides = rule.get("exceptions", {})
    if not isinstance(overrides, dict):
        return False
    try:
        for key, include in overrides.items():
            if dt.date.fromisoformat(key).isoformat() != key or type(include) is not bool:
                return False
    except (TypeError, ValueError):
        return False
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
        return "大陆工作日" if rule.get("calendar") == "CN" else "周一至周五"
    return ("每周" if step == 1 else f"每 {step} 周 · 周") + "、".join(WEEK[i] for i in days)


def date_label(rule, day, work=None):
    override = rule.get("exceptions", {}).get(day.isoformat())
    if override is not None:
        return "指定提醒" if override else "指定跳过"
    return china.label(day, work) if rule.get("calendar") == "CN" else ""


def allowed(rule, day, work=None):
    override = rule.get("exceptions", {}).get(day.isoformat())
    if override is not None:
        return override
    return rule.get("calendar") != "CN" or china.is_workday(day, work)


def occurrence(rule, reference, *, previous=False, work=None):
    """例外优先于大陆工作日历和普通周期，增补日期不移动原周期。"""
    overrides = rule.get("exceptions", {})
    mainland = rule.get("calendar") == "CN"
    if not overrides and not mainland:
        return _regular(rule, reference, previous=previous)
    start = dt.datetime.fromisoformat(rule["start"])
    if mainland:
        # 按日查找，长假可能跨两个工作周。未收录的年份回退到周一至周五。
        day = dt.datetime.fromtimestamp(reference).date()
        if not previous:
            day = max(day, start.date())
        while day >= start.date():
            stamp = dt.datetime.combine(day, start.time()).timestamp()
            if (stamp <= reference) == previous and allowed(rule, day, work):
                return stamp
            day += dt.timedelta(days=-1 if previous else 1)
        raise ValueError("无有效提醒日期")

    # 不规则的额外提醒与常规周期独立计算，避免逐日遍历多年间隔。
    candidates = []
    for key, include in overrides.items():
        if include:
            value = dt.datetime.combine(dt.date.fromisoformat(key), start.time())
            if value >= start and (value.timestamp() <= reference) == previous:
                candidates.append(value.timestamp())
    cursor = reference
    while True:
        try:
            stamp = _regular(rule, cursor, previous=previous)
        except ValueError:
            break
        if allowed(rule, dt.datetime.fromtimestamp(stamp).date()):
            candidates.append(stamp)
            break
        cursor = stamp - 1 if previous else stamp
    if not candidates:
        raise ValueError("无有效提醒日期")
    return max(candidates) if previous else min(candidates)


def _regular(rule, reference, *, previous):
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


def planned(text, rule, now, *, original=None, work=None):
    if not valid_rule(rule) or not isinstance(text, str) or not 0 < len(text.strip()) <= 200:
        raise ValueError("请检查提醒内容与周期")
    if original and keep_current(original, rule, now):
        return {**original, "text": text.strip(), "rule": rule}
    slot = occurrence(rule, now, work=work)
    return dict(text=text.strip(), rule=rule, slot=slot, at=slot, later=True)


def keep_current(item, rule, now):
    """仅改其他日期时保留待处理、单次改期和已跳过的进度。"""
    old = item["rule"]
    if any(old.get(k) != rule.get(k) for k in ("calendar", "start", "step", "days")):
        return False
    before, after = old.get("exceptions", {}), rule.get("exceptions", {})
    slot = dt.datetime.fromtimestamp(item["slot"])
    actual = dt.datetime.fromtimestamp(item["at"])
    for key in before.keys() | after.keys():
        if before.get(key) == after.get(key):
            continue
        day = dt.date.fromisoformat(key)
        if day == slot.date() or (day == actual.date() and after.get(key) is False):
            return False
        if item["later"] and item["slot"] == item["at"] and day < slot.date():
            if dt.datetime.combine(day, slot.time()).timestamp() > now:
                return False
    return True


def advance(item, now, work=None):
    return planned(item["text"], item["rule"], max(item["slot"], now), work=work)


def due(item, now, work=None):
    """未处理的旧期合并到最新一期，跨期延后以用户选择的时刻为准。"""
    if item["later"]:
        if item["at"] > now:
            return None
    elif now < item["slot"] or occurrence(item["rule"], item["slot"], work=work) > now:
        return None
    slot = item["slot"]
    if now >= slot and occurrence(item["rule"], slot, work=work) <= now:
        slot = occurrence(item["rule"], now, previous=True, work=work)
    at = slot if slot > item["slot"] and slot > item["at"] else item["at"]
    return {**item, "slot": slot, "at": at, "later": False}


def should_notify(item, now, work=None):
    """休息日重启时旧期待办静默保留。用户主动改到今天的提醒照常送达。"""
    today = dt.datetime.fromtimestamp(now).date()
    return dt.datetime.fromtimestamp(item["at"]).date() == today or allowed(item["rule"], today, work)


def calendar_changes(items, old, new, now, *, undo=False):
    # 只重排尚未到期的正常时刻。已跳过的日期仅在从休息日改为工作日时才补入。
    dates = old["exceptions"].keys() | new["exceptions"].keys()
    for year in old["years"].keys() | new["years"].keys():
        dates.update(china.annual(int(year), old))
        dates.update(china.annual(int(year), new))
    added = []
    # 撤销时仅从原操作保存的时间恢复提前项，避免重新安排先前已跳过的日期。
    for key in ([] if undo else sorted(dates)):
        day = dt.date.fromisoformat(key)
        if china.is_workday(day, new) and not china.is_workday(day, old):
            added.append(day)
    updates = {}
    for key, item in items.items():
        if not key.startswith("repeat:") or item["rule"].get("calendar") != "CN":
            continue
        if not item["later"] or item["at"] != item["slot"] or item["at"] <= now:
            continue
        rule = item["rule"]
        start = dt.datetime.fromisoformat(rule["start"])
        slot = item["slot"]
        for day in added:
            candidate = dt.datetime.combine(day, start.time())
            if (candidate >= start and now < candidate.timestamp() < slot
                    and day.isoformat() not in rule.get("exceptions", {})):
                slot = candidate.timestamp()
                break
        if not allowed(rule, dt.datetime.fromtimestamp(slot).date(), new):
            slot = occurrence(rule, slot, work=new)
        if slot != item["slot"]:
            updates[key] = {**item, "at": slot, "slot": slot}
    return updates
