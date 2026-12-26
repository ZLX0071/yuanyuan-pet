"""只读 ICS 日历接入（M4.5-F-C + P2-2）：data/*.ics，开始前 15 分钟提醒一次，普通启动回看 30 分钟，静默恢复最多回看 24 小时。

支持浮动本地时间与 Z(UTC)；全天事件不提醒；RRULE 支持 FREQ=DAILY/WEEKLY
（可含 COUNT、UNTIL、INTERVAL 与 BYDAY，BYDAY 仅在 WEEKLY 下生效），每次 occurrence 只报一次。
文件每 5 分钟重扫一次。
"""

from __future__ import annotations

import datetime
import hashlib
from pathlib import Path

_WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def parse_ics(text: str) -> list[dict]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    unfolded: list[str] = []
    for ln in lines:
        if ln[:1] in (" ", "\t") and unfolded:
            unfolded[-1] += ln[1:]
        else:
            unfolded.append(ln)
    events: list[dict] = []
    cur: dict | None = None
    for ln in unfolded:
        if ln.startswith("BEGIN:VEVENT"):
            cur = {}
        elif ln.startswith("END:VEVENT"):
            if cur and cur.get("dtstart") and not cur.get("cancelled"):
                events.append(cur)
            cur = None
        elif cur is not None and ":" in ln:
            key, _, val = ln.partition(":")
            key = key.split(";")[0].upper()
            val = val.strip()
            if key == "STATUS" and val.upper() == "CANCELLED":
                cur["cancelled"] = True
            elif key == "UID":
                cur["uid"] = val
            elif key == "SUMMARY":
                cur["summary"] = val
            elif key == "DTSTART":
                cur["dtstart"] = val
            elif key == "RRULE":
                cur["rrule"] = val
    return events


def _expand_rrule(rrule: str, start: datetime.datetime,
                  now: datetime.datetime, horizon_days: int = 7) -> list[datetime.datetime]:
    """展开未来 horizon_days 天内的重复事件（DAILY/WEEKLY，支持 INTERVAL/BYDAY）。"""
    parts = {}
    for chunk in rrule.split(";"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            parts[k.strip().upper()] = v.strip().upper()
    freq = parts.get("FREQ", "")
    try:
        interval = int(parts.get("INTERVAL", "1"))
        count = int(parts["COUNT"]) if "COUNT" in parts else None
    except ValueError:
        return []
    if interval < 1 or freq not in ("DAILY", "WEEKLY"):
        return []
    until = None
    if "UNTIL" in parts:
        value = parts["UNTIL"]
        until = _parse_dt(value + "T235959" if len(value) == 8 else value)
        if until is None:
            return []

    weekdays = sorted({_WEEKDAYS[d] for d in parts.get("BYDAY", "").split(",")
                       if d in _WEEKDAYS})
    if "BYDAY" in parts and not weekdays:
        return []
    weekdays = weekdays or [start.weekday()]
    skipped = sum(day < start.weekday() for day in weekdays)

    # 只检查窗口内的日期。旧日历不必从首次发生日逐天重放。
    out: list[datetime.datetime] = []
    horizon = now + datetime.timedelta(days=horizon_days)
    for offset in range(horizon_days + 1):
        occ = datetime.datetime.combine(now.date() + datetime.timedelta(days=offset), start.time())
        if occ < start or occ < now or occ >= horizon or (until and occ > until):
            continue
        days = (occ.date() - start.date()).days
        if freq == "DAILY":
            index, remainder = divmod(days, interval)
            if remainder:
                continue
        else:
            # 周一为周首。首周早于 DTSTART 的 BYDAY 不占 COUNT。
            week = (days + start.weekday()) // 7
            if week % interval or occ.weekday() not in weekdays:
                continue
            index = week // interval * len(weekdays) + weekdays.index(occ.weekday()) - skipped
        if count is None or index < count:
            out.append(occ)
    return out


def _parse_dt(value: str) -> datetime.datetime | None:
    v = value.strip()
    try:
        if v.endswith("Z"):
            # 转本地时间并去掉 tzinfo：与调用方的 naive now 保持同一口径
            return datetime.datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(
                tzinfo=datetime.timezone.utc).astimezone().replace(tzinfo=None)
        if "T" in v:
            return datetime.datetime.strptime(v, "%Y%m%dT%H%M%S")
    except (ValueError, OverflowError, OSError):
        return None
    return None  # 全天日期（8 位）不提醒


class CalendarWatch:
    def __init__(self, data_dir: Path, lead_min: float = 15.0, rescan_s: float = 300.0, *, save=None):
        self.data_dir = Path(data_dir)
        self.lead_s = lead_min * 60
        self.rescan_s = rescan_s
        self._events: list[dict] = []
        self._save = save
        self._seen = save.get("calendar_seen", {}) if save is not None else {}
        if not isinstance(self._seen, dict):
            self._seen = {}
        since = save.get("calendar_quiet_since") if save is not None else None
        self.quiet_since = since if type(since) in (int, float) and 0 < since < 253402300800 else None
        self._grace = datetime.timedelta(minutes=30)
        self._last_scan = -1e18
        self.batch = []
        self._titles = {}

    @staticmethod
    def _ref(event):
        identity = event.get("uid") or f"{event.get('summary') or '日程'}|{event.get('dtstart', '')}"
        return hashlib.sha256(str(identity).encode()).hexdigest()

    def title(self, ref):
        return self._titles.get(ref.split(":")[0])

    def defer(self, stamp):
        """静默期间只记首次时间，不缓存日程内容。"""
        if self.quiet_since is not None and self.quiet_since <= stamp:
            return
        if self._save is not None:
            self._save.set("calendar_quiet_since", stamp)
        self.quiet_since = stamp

    def refresh(self, stamp: float):
        """读取日历标题时不消费尚未推送的事件。"""
        if stamp - self._last_scan >= self.rescan_s or stamp < self._last_scan:
            self._seen = {k: t for k, t in self._seen.items()
                          if type(t) in (float, int) and t >= stamp - 86400}
            self._last_scan = stamp
            self._events = []
            for f in self.data_dir.glob("*.ics"):
                try:
                    self._events += parse_ics(f.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    pass
            self._titles = {self._ref(e): e.get("summary") for e in self._events}

    def scan(self, now: datetime.datetime) -> list[tuple[str, datetime.datetime]]:
        """返回新进入提醒窗口的事件 (summary, start)；每个事件只报一次。"""
        self.batch = []
        earliest = now - self._grace
        if self.quiet_since is not None:
            start = min(now.timestamp(), self.quiet_since)
            earliest = datetime.datetime.fromtimestamp(max(now.timestamp() - 86400,
                                                            start - self._grace.total_seconds()))
            # 用户可能在静默期间取消了日程。恢复时重新读取文件。
            self._last_scan = -1e18
        self.refresh(now.timestamp())
        out: list[tuple[str, datetime.datetime]] = []
        for ev in self._events:
            summary = ev.get("summary") or "日程"
            base_uid = str(ev.get("uid") or f"{summary}|{ev.get('dtstart', '')}")
            start = _parse_dt(str(ev.get("dtstart", "")))
            if start is None:
                continue
            # P2-2：重复事件展开未来 occurrence，每个只报一次
            occurrences = _expand_rrule(str(ev.get("rrule", "")), start, earliest) \
                if ev.get("rrule") else [start]
            for occ in occurrences:
                # 去重键不在本地存档中复制日程正文。
                uid = hashlib.sha256(f"{base_uid}|{occ.isoformat()}".encode()).hexdigest()
                if uid in self._seen:
                    continue
                delta = (occ - now).total_seconds()
                if earliest <= occ and delta <= self.lead_s:
                    self._seen[uid] = occ.timestamp()
                    self.batch.append((self._ref(ev) + ":" + uid, occ.timestamp()))
                    out.append((summary, occ))
        return sorted(out, key=lambda pair: pair[1])

    def delivery_fields(self):
        return {"calendar_seen": self._seen, "calendar_quiet_since": None}

    def rollback_batch(self):
        for ref, _ in self.batch:
            self._seen.pop(ref.split(":")[-1], None)
        self.batch = []

    def delivered(self):
        if self._save is not None:
            self._save.set_many(self.delivery_fields())
        self.quiet_since = None
