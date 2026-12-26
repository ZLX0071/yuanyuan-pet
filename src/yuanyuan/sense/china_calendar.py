"""离线放假及补班日期。国务院办公厅国办发明电〔2025〕7号、〔2026〕10号。
来源与更新方法见 docs/缘缘-Mac版.md。仅覆盖公告列出的日期。
"""
import datetime as dt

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


def is_workday(day):
    return day in WORKDAYS or (day.weekday() < 5 and day not in HOLIDAYS)


def label(day):
    if day in WORKDAYS:
        return "调休补班"
    if day in HOLIDAYS:
        return HOLIDAYS[day] + "放假"
    if day.year not in YEARS:
        return "仅按星期"
    return "工作日" if day.weekday() < 5 else "周末休息"
