"""可选的官方日历检查。后台只读公开信息，主线程保存候选和提醒进度。"""
import datetime as dt
import http.client
import queue
import sqlite3
import threading
import time

from . import china_calendar as china, official_calendar as official

DAY = 86400
KEY = "calendar_checks_v1"
LOG = "calendar_log_v1"
LIMIT = 60


def valid_time(value):
    return type(value) in (int, float) and 0 <= value <= 250000000000


def hidden(entry, now):
    until = entry.get("until", 0)
    return until == -1 or until > now


ERRORS = (OSError, http.client.HTTPException, ValueError, RecursionError, AssertionError, OverflowError)


def fetch_years(years, results, stop):
    found = {}
    failed = False
    if stop.is_set():
        return
    try:
        index = official.fetch(official.INDEX)
        for year in years:
            try:
                url, issued = official.lookup(index, year)
                if stop.is_set():
                    return
                dates, source = official.parse_article(official.fetch(url), year, url, issued)
                found[year] = {"dates": dates, "source": source}
            except official.NotPublished:
                continue
            except ERRORS:
                failed = True
    except ERRORS:
        failed = True
    results.put((found, failed))


def valid_cache(data):
    return (isinstance(data, dict) and len(data) <= 2
            and all(isinstance(entry, dict) and official.valid_source(year, entry.get("source"))
                    and (entry.get("until") == -1 or valid_time(entry.get("until", 0)))
                    and china.valid_dates(entry.get("dates"), year)
                    and 20 <= len(entry["dates"]) <= 60 and any(entry["dates"].values())
                    for year, entry in data.items()))


class CalendarUpdates:
    def __init__(self, save, keep=True):
        self.save = save
        self.keep = keep
        events = save.get(LOG) if keep else None
        self.events = [e for e in events[-LIMIT:] if isinstance(e, list) and len(e) == 3
                       and valid_time(e[0]) and all(isinstance(v, str) and len(v) <= 200 for v in e[1:])
                       ] if isinstance(events, list) else []
        raw = save.get(KEY)
        self.state = {}
        if (isinstance(raw, dict) and type(raw.get("enabled")) is bool
                and all(type(raw.get(k)) in (int, float) and 0 <= raw[k] <= 250000000000
                        for k in ("next", "last", "failures"))
                and valid_cache(raw.get("cache"))):
            self.state = raw
        self.results = None
        self.retry_after = 0

    @property
    def enabled(self):
        return self.state.get("enabled", False)

    def record(self, now, kind, detail, *, state=None, changes=None):
        """历史与对应业务写入同一事务，成功后才发布内存状态。"""
        events = (self.events + [[now, kind, detail[:200]]])[-LIMIT:]
        values = dict(changes or {})
        if self.keep:
            values[LOG] = events
        if state is not None:
            values[KEY] = state
        if values:
            self.save.set_many(values)
        self.events = events
        if state is not None:
            self.state = state

    def clear_log(self):
        self.save.set(LOG, [])
        self.events = []

    def write(self, state):
        self.save.set(KEY, state)
        self.state = state

    def toggle(self, enabled):
        # 显式要求的本地稍后提醒不依赖联网授权。
        saved = {y: e for y, e in self.state.get("cache", {}).items() if e.get("until")}
        self.write(dict(enabled=enabled, next=0, last=0, failures=0, cache=saved)
                   if enabled or saved else {})
        self.retry_after = 0
        if self.results is not None:
            self.stop.set()
            self.results = None

    def pending(self, work, today):
        return {year: entry for year, entry in sorted(self.state.get("cache", {}).items())
                if today.year <= int(year) <= today.year + 1
                and entry["dates"] != china.annual(int(year), work)}

    def visible(self, work, now):
        return {y: e for y, e in self.pending(work, dt.date.fromtimestamp(now)).items()
                if not hidden(e, now)}

    def decide(self, year, dates, until, now):
        entry = self.state.get("cache", {}).get(year)
        if not entry or entry["dates"] != dates:
            raise ValueError("该版本已变化，请重新查看更新。")
        if until == -1:
            detail = "已忽略本版"
        elif until == 0:
            detail = "已恢复提示"
        elif valid_time(until) and now < until <= now + 8 * DAY:
            detail = "稍后提醒 " + dt.datetime.fromtimestamp(until).strftime("%m-%d %H:%M")
        else:
            raise ValueError("请选择未来的提醒时间。")
        cache = dict(self.state["cache"])
        cache[year] = dict(entry, until=until, seen=until <= 0)
        self.record(now, "提醒设置", f"{year} 年 · {detail}", state=dict(self.state, cache=cache))

    def reviewed(self, year, dates, source, now, work):
        # 手动核对不会开启自动联网，仅为当前和下一年的差异保留离线预览。
        today = dt.date.fromtimestamp(now)
        different = dates != china.annual(int(year), work)
        state = None
        if today.year <= int(year) <= today.year + 1:
            cache = {y: e for y, e in self.state.get("cache", {}).items()
                     if today.year <= int(y) <= today.year + 1}
            old = cache.get(year, {})
            same = dates == old.get("dates")
            until = old.get("until", 0) if same and different else 0
            cache[year] = dict(dates=dates, source=source, seen=until <= 0, until=until)
            state = dict(self.state or dict(enabled=False, last=0, next=0, failures=0), cache=cache)
        result = "发现差异" if different else "与本地一致"
        self.record(now, "手动检查", f"{year} 年 · {result} · {source['number']}", state=state)

    def applied(self, before, work, now, count, undo, changes):
        years = sorted(y for y in before["years"].keys() | work["years"].keys()
                       if before["years"].get(y) != work["years"].get(y))
        detail = "、".join(years) + " 年" if years else "全局例外"
        if before["exceptions"] != work["exceptions"] and years:
            detail += "及全局例外"
        state = None
        cache = dict(self.state.get("cache", {}))
        for y in years:
            if y in cache and cache[y]["dates"] == china.annual(int(y), work):
                cache[y] = dict(cache[y], until=0, seen=True)
                state = dict(self.state, cache=cache)
        self.record(now, "撤销更新" if undo else "应用更新", f"{detail} · 调整 {count} 条计划",
                    state=state, changes=changes)

    def status(self):
        if not self.enabled:
            return "每周查看中国政府网，10 至 12 月每天检查。只提醒，不自动应用。"
        if self.retry_after:
            return "检查进度未保存，稍后自动重试。原日历不变。"
        if self.results is not None or not self.state["next"]:
            return "正在检查中国政府网 · 只提醒，不自动应用"
        when = dt.datetime.fromtimestamp(self.state["next"]).strftime("%m-%d %H:%M")
        if self.state["failures"]:
            return f"部分检查未完成，沿用本地安排 · {when} 重试"
        last = dt.datetime.fromtimestamp(self.state["last"]).strftime("%m-%d %H:%M")
        return f"上次检查 {last}  ·  下次 {when}"

    def tick(self, now, work, quiet=False):
        """返回应合并投递的年份。写盘成功后才允许通知，避免重启重复打扰。"""
        if not self.state or now < self.retry_after:
            return []
        self.retry_after = 0
        today = dt.date.fromtimestamp(now)
        years = (str(today.year), str(today.year + 1))
        try:
            if self.results is not None:
                try:
                    found, failed = self.results.get_nowait()
                except queue.Empty:
                    if time.monotonic() < self.deadline:
                        return []
                    self.stop.set()
                    found, failed = {}, True
                self.results = None
                cache = {y: entry for y, entry in self.state["cache"].items() if y in years}
                for y, entry in found.items():
                    if y in years:
                        same = entry["dates"] == cache.get(y, {}).get("dates")
                        if same:
                            entry["until"] = cache[y].get("until", 0)
                        entry["seen"] = (same and cache[y].get("seen") is True
                                         or entry["dates"] == china.annual(int(y), work))
                        cache[y] = entry
                failures = min(3, int(self.state["failures"]) + 1) if failed else 0
                interval = DAY if today.month >= 10 else 7 * DAY
                delay = (interval, 3600, 21600, DAY)[failures]
                state = dict(enabled=True, last=now, next=now + delay, cache=cache, failures=failures)
                details = []
                for y in years:
                    if y not in found:
                        result = "未完成，稍后重试" if failed else "未收录"
                    else:
                        result = "与本地一致" if found[y]["dates"] == china.annual(int(y), work) else "发现差异"
                    details.append(f"{y} 年{result}")
                self.record(now, "自动检查", " · ".join(details), state=state)
            elif self.enabled and (now >= self.state["next"] or now < self.state["last"]):
                self.results = queue.SimpleQueue()
                self.stop = threading.Event()
                self.deadline = time.monotonic() + 25
                threading.Thread(target=fetch_years, args=(years, self.results, self.stop), daemon=True).start()
                return []

            if not quiet:
                notify = [y for y, entry in self.visible(work, now).items() if entry.get("seen") is not True]
                if notify:
                    cache = dict(self.state["cache"])
                    for y in notify:
                        cache[y] = dict(cache[y], seen=True, until=0)
                    self.write(dict(self.state, cache=cache))
                    return notify
        except (OSError, sqlite3.Error, RuntimeError):
            self.retry_after = now + 3600
        return []
