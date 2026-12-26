"""只读中国政府网国务院文件目录与年度通知。校验不通过时不生成日历。"""
from __future__ import annotations

import datetime as dt
from html.parser import HTMLParser
import json
import http.client
import re
import urllib.request

INDEX = "https://www.gov.cn/zhengce/zhengceku/gwywj/TONGYONGGAILAN.json"
ARTICLE = re.compile(r"https://www\.gov\.cn/zhengce/zhengceku/([0-9]{6})/content_[0-9]{6,10}\.htm")
WEEK = "一二三四五六日"
FESTIVALS = {"元旦", "春节", "清明节", "劳动节", "端午节", "中秋节", "国庆节"}


class InvalidNotice(ValueError):
    pass


class NotPublished(ValueError):
    pass


def require(condition):
    if not condition:
        raise InvalidNotice("来源或通知格式未通过校验")


def title(year):
    return f"国务院办公厅关于{year}年部分节假日安排的通知"


def valid_link(year, url, issued):
    if not isinstance(url, str) or not isinstance(issued, str):
        return False
    try:
        date = dt.date.fromisoformat(issued)
    except ValueError:
        return False
    match = ARTICLE.fullmatch(url)
    return bool(match and match[1] == date.strftime("%Y%m") and issued == date.isoformat()
                and str(date.year + 1) == str(year))


def valid_source(year, source):
    return (isinstance(source, dict) and set(source) == {"url", "issued", "number"}
            and valid_link(year, source["url"], source["issued"])
            and isinstance(source["number"], str)
            and bool(re.fullmatch(fr"国办发明电〔{int(year)-1}〕[0-9]{{1,3}}号", source["number"])))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise InvalidNotice("拒绝重定向")


def fetch(url):
    require(url == INDEX or ARTICLE.fullmatch(url))
    limit = 5_000_000 if url == INDEX else 512_000
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(url, timeout=7) as response:
        require(response.status == 200 and response.geturl() == url)
        data = response.read(limit + 1)
        require(0 < len(data) <= limit)
        return data.decode("utf-8-sig")


def lookup(index, year):
    rows = json.loads(index)
    require(isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows))
    matches = [r for r in rows if r.get("TITLE") == title(year)]
    if not matches:
        require(any("部分节假日安排的通知" in str(r.get("TITLE")) for r in rows))
        raise NotPublished
    require(len(matches) == 1)
    row = matches[0]
    require(valid_link(year, row.get("URL"), row.get("DOCRELPUBTIME")))
    return row["URL"], row["DOCRELPUBTIME"]


class ArticleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.body, self.header = [], []
        self.depth = self.count = 0

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            if dict(attrs).get("id") == "UCAP-CONTENT":
                self.count += 1
                self.depth = 1
            elif self.depth:
                self.depth += 1
        if self.depth:
            require(tag not in ("script", "style", "iframe"))

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        target = self.body if self.depth else self.header
        target.append("".join(data.split()))


def read_date(year, value, month=None):
    found = re.fullmatch(r"(?:(\d{1,2})月)?(\d{1,2})日（(?:农历[^（）]{1,12}、)?(?:周|星期)([一二三四五六日])）", value)
    require(found and (found[1] or month))
    date = dt.date(year, int(found[1] or month), int(found[2]))
    require(WEEK[date.weekday()] == found[3])
    return date


def parse_article(html, year, url, issued):
    parser = ArticleText()
    parser.feed(html)
    parser.close()
    require(parser.count == 1 and not parser.depth)
    header, body = "".join(parser.header), "".join(parser.body)
    require("发文机关：国务院办公厅" in header and title(year) in header)
    match = re.match(re.escape(title(year)) + r"(国办发明电〔[0-9]{4}〕[0-9]{1,3}号)", body)
    require(match and match[1] in header and len(body) <= 16000)
    source = dict(url=url, issued=issued, number=match[1])
    require(valid_source(year, source))
    signed = re.search(r"国务院办公厅([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})日$", body)
    require(signed and dt.date(*map(int, signed.groups())).isoformat() == issued)
    require(body.count("具体安排通知如下。") == 1)
    text = body.split("具体安排通知如下。")[1]
    text, sep, tail = text.partition("节假日期间，")
    require(sep and not re.search(r"\d日|上班|调休", tail.split("国务院办公厅")[0]))
    text = re.sub(r"鼓励[^。0-9]*。$", "", text)
    parts = re.split(r"([一二三四五六七])、(?=[^。]{1,12}：)", text)
    require(not parts[0] and len(parts) in (13, 15))
    dates, seen = {}, set()

    def put(day, work):
        require(day.year == int(year) and day.isoformat() not in dates)
        dates[day.isoformat()] = work

    for i, section in enumerate(parts[2::2]):
        require(parts[2*i+1] == "一二三四五六七"[i])
        name, _, schedule = section.partition("：")
        for festival in name.split("、"):
            require(festival in FESTIVALS and festival not in seen)
            seen.add(festival)
        holiday, dot, makeup = schedule.partition("。")
        require(dot)
        spec, _, count = holiday.partition("放假")
        duration = re.fullmatch(r"(?:调休)?(?:，共)?([1-9]|1[0-5])天(?:，不调休)?", count)
        require(duration)
        first, to, last = spec.partition("至")
        require(not to or last)
        start = read_date(int(year), first)
        end = read_date(int(year), last, start.month) if last else start
        require((end - start).days + 1 == int(duration[1]))
        if "元旦" in name:
            require(start.month == start.day == 1)
        if "国庆节" in name:
            require(start <= dt.date(int(year), 10, 1) <= end)
        for offset in range(int(duration[1])):
            put(start + dt.timedelta(days=offset), False)
        if makeup:
            require(makeup.endswith("上班。"))
            for value in makeup[:-3].split("、"):
                day = read_date(int(year), value)
                require(day.weekday() >= 5)
                put(day, True)
    require(seen == FESTIVALS and any(dates.values()) and 20 <= len(dates) <= 60)
    return dates, source


def check(year):
    url, issued = lookup(fetch(INDEX), year)
    return parse_article(fetch(url), year, url, issued)


def check_background(year, results):
    """后台线程只处理公开目录和通知，不接触桌宠存档或窗口。"""
    try:
        results.put((check(year), ""))
    except NotPublished:
        results.put((None, f"中国政府网目录暂未找到 {year} 年通知。请稍后再查，本地安排保留。"))
    except (OSError, http.client.HTTPException):
        results.put((None, "连接中国政府网失败，继续使用本地安排。可稍后重试或导入 CSV。"))
    except (ValueError, RecursionError, AssertionError, OverflowError):
        results.put((None, "官方来源或通知内容未通过校验，未采用更新。请保留本地安排或导入 CSV。"))
