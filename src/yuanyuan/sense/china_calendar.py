"""离线放假及补班日期。国务院办公厅国办发明电〔2025〕7号、〔2026〕10号。
来源与更新方法见 docs/缘缘-Mac版.md。仅覆盖公告列出的日期。
"""
import datetime as dt

from .official_calendar import valid_source

# 各假期均为闭区间，补班日单独列出，不推测未公布的调休安排。
_HOLIDAYS = {
    2026: ((1, 1, 3, "元旦"), (2, 15, 23, "春节"), (4, 4, 6, "清明节"),
           (5, 1, 5, "劳动节"), (6, 19, 21, "端午节"), (9, 25, 27, "中秋节"),
           (10, 1, 7, "国庆节")),
    2027: ((1, 1, 3, "元旦"), (2, 5, 13, "春节"), (4, 3, 5, "清明节"),
           (5, 1, 5, "劳动节"), (6, 9, 9, "端午节"), (9, 15, 15, "中秋节"),
           (10, 1, 7, "国庆节")),
}
YEARS = tuple(_HOLIDAYS)
HOLIDAYS = {dt.date(year, month, day): name for year, ranges in _HOLIDAYS.items()
            for month, first, last, name in ranges for day in range(first, last + 1)}
WORKDAYS = frozenset(map(dt.date.fromisoformat, (
    "2026-01-04", "2026-02-14", "2026-02-28", "2026-05-09", "2026-09-20", "2026-10-10",
    "2027-01-31", "2027-02-14", "2027-05-08", "2027-09-26", "2027-10-09",
)))


def is_workday(day, work=None):
    if work:
        key = day.isoformat()
        if key in work["exceptions"]:
            return work["exceptions"][key]
        custom = work["years"].get(str(day.year))
        if custom is not None:
            return custom.get(key, day.weekday() < 5)
    return day in WORKDAYS or (day.weekday() < 5 and day not in HOLIDAYS)


def label(day, work=None):
    if work:
        key = day.isoformat()
        if key in work["exceptions"]:
            return "全局提醒" if work["exceptions"][key] else "全局跳过"
        custom = work["years"].get(str(day.year))
        if custom is not None:
            if key in custom:
                if custom[key]:
                    return "调休补班"
                return "官方放假" if str(day.year) in work.get("sources", {}) else "导入放假"
            return "工作日" if day.weekday() < 5 else "周末休息"
    if day in WORKDAYS:
        return "调休补班"
    if day in HOLIDAYS:
        return HOLIDAYS[day] + "放假"
    if day.year not in YEARS:
        return "仅按星期"
    return "工作日" if day.weekday() < 5 else "周末休息"


def annual(year, work=None):
    custom = (work or {}).get("years", {}).get(str(year))
    if custom is not None:
        return custom
    days = {d.isoformat(): False for d in HOLIDAYS if d.year == year}
    days.update({d.isoformat(): True for d in WORKDAYS if d.year == year})
    return days


def valid_dates(data, year=None):
    if not isinstance(data, dict):
        return False
    try:
        for key, value in data.items():
            day = dt.date.fromisoformat(key)
            if (type(value) is not bool or day.isoformat() != key or not 1970 <= day.year <= 9900
                    or (year is not None and str(day.year) != year)):
                return False
    except (TypeError, ValueError):
        return False
    return True


def valid(work):
    return (isinstance(work, dict) and set(work) in ({"years", "exceptions"}, {"years", "exceptions", "sources"})
            and valid_dates(work["exceptions"]) and isinstance(work["years"], dict)
            and isinstance(work.get("sources", {}), dict)
            and all(year in work["years"] and valid_source(year, source)
                    for year, source in work.get("sources", {}).items())
            and all(bool(data) and valid_dates(data, year) for year, data in work["years"].items()))


def read_year(path):
    """一个 UTF-8 CSV 对应一个年度。先完整验证，再允许用户应用。"""
    import csv
    import io
    from pathlib import Path

    path = Path(path)
    if path.suffix.lower() != ".csv" or not path.is_file():
        raise ValueError("请选择本地 CSV 文件。")
    with path.open("rb") as f:
        data = f.read(65537)
    if len(data) > 65536:
        raise ValueError("文件超过 64 KB，请按年度拆分。")
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if next(reader, None) != ["日期", "类型"]:
            raise ValueError("首行应为「日期,类型」，请参照年度模板。")
        dates = {}
        year = None
        for row in reader:
            if not row:
                continue
            line = reader.line_num
            if len(row) != 2 or row[1] not in ("放假", "补班"):
                raise ValueError(f"第 {line} 行需两列，类型只能是放假或补班。")
            key, kind = row
            if not valid_dates({key: True}):
                raise ValueError(f"第 {line} 行日期无效，请使用 YYYY-MM-DD。")
            if key in dates:
                raise ValueError(f"第 {line} 行日期重复或冲突，请检查 {key}。")
            if year and year != key[:4]:
                raise ValueError(f"第 {line} 行跨年，请每个文件只放一年。")
            year = key[:4]
            dates[key] = kind == "补班"
    except UnicodeDecodeError:
        raise ValueError("请将 CSV 存为 UTF-8 编码。") from None
    except csv.Error:
        raise ValueError("CSV 格式错误，请检查引号和分隔符。") from None
    if not dates:
        raise ValueError("没有日历数据，未替换任何日期。")
    return year, dates


def year_csv(dates):
    rows = ["日期,类型"] + [key + (",补班" if value else ",放假") for key, value in sorted(dates.items())]
    return ("\r\n".join(rows) + "\r\n").encode("utf-8-sig")


def missing_year(today, work):
    years = set(YEARS) | {int(y) for y in work["years"]}
    if today.year not in years:
        return str(today.year)
    if today.month >= 10 and today.year + 1 not in years:
        return str(today.year + 1)
    return None
