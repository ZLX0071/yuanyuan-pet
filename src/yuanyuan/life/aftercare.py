"""本机倾诉后的一次回访。只保留用户确认的自然日、宽泛类别和问候状态。"""
from datetime import date, datetime
import re
import sqlite3

KEY = "aftercare.v1"
KINDS = ("rest", "blue", "stress")
ERRORS = (OSError, sqlite3.Error)

# 只接纳直接说自己的短句，不从转述、任务、否定或有转折的长消息里摘出关键词。
_WHEN = r"(?:今天|今晚|现在|最近|这几天|这两天|这会儿|这阵子)"
_DEGREE = r"(?:有点儿?|有些|很|好|太|挺|特别|非常|实在太|蛮|比较)"
_FEELING = re.compile(
    rf"(?:缘缘，?)?(?:{_WHEN}，?)?我(?:{_WHEN}，?)?"
    r"(?:(?:工作|上班|开会|加班|忙)(?:了?一天|到很晚|到现在|被批评了?)?，?我?)?"
    rf"(?:其实|还是|真的?)?(?:感到|感觉|觉得)?(?:真的?)?{_DEGREE}?"
    r"(?:(?P<rest>累(?:坏|透)?|疲惫|疲倦|心累|提不起劲)"
    rf"|(?P<blue>难过|难受|委屈|伤心|失落|沮丧|不开心|想哭|心里堵得慌|(?:心情|情绪){_DEGREE}?(?:低落|不好|差|糟))"
    rf"|(?P<stress>焦虑|压力{_DEGREE}?大|压力山大|烦躁|心烦|撑不住))"
    r"了?[呀啊呢啦]?(?:，?(?:想休息一下|想歇一会儿?|想让你陪陪我|陪陪我))?[。！~～…]*"
)
# 自动撤销比识别倾诉更窄。“开心”“事情解决了”都不足以代表本人明确好转。
_RELIEF = re.compile(
    r"(?:缘缘，?)?(?:谢谢你?，)?(?:现在|今天)?我?(?:现在|今天)?(?:真的?|感觉)?(?:已经)?"
    r"(?:好多了|好些了|没事了|缓过来了|心情好多了|心情好了|不难过了|不累了|不焦虑了)"
    r"[呀啊呢啦]?(?:，?谢谢你?)?[。！~～…]*"
)


def _phrase(text):
    if not isinstance(text, str) or not text or len(text) > 96:
        return ""
    return "".join(text.split()).translate(str.maketrans(",!.", "，！。"))


def detect(text: str) -> str | None:
    if not isinstance(text, str) or len(text) > 12000:
        return None
    # A long disclosure can end with a standalone first-person sentence.
    # Never strip a quote or a task prefix to manufacture that sentence.
    phrase = _phrase(text)
    if re.fullmatch(r"(?:今天|最近|这两天)(?:有点|好|很|特别)(?:累|难过|疲惫|焦虑|不开心)[。！]*", phrase):
        phrase = "我" + phrase
    if not _FEELING.fullmatch(phrase) and not re.search(
            r'[“”「」‘’"：:？?]|如果|假如|假设|引用|说过|转述|改写|翻译|润色|别问|不想聊|举例|帮我|提醒|记一下|模拟', text):
        last = re.split(r"[。！!；;\n]+", text.strip().rstrip("。！!；;"))[-1].strip()
        if last.startswith("我"):
            phrase = _phrase(last)
    match = _FEELING.fullmatch(phrase)
    return match.lastgroup if match else None


def reported_relief(text: str) -> bool:
    return bool(_RELIEF.fullmatch(_phrase(text)))


class Aftercare:
    def __init__(self, save, clock=None):
        self.save = save
        self.clock = clock or datetime.now
        self.offer = self.item = None
        self.failed = False
        self._today = self.clock().date()
        try:
            data = save.get(KEY)
        except ERRORS:
            self.failed = True
            return
        if data is None:
            return
        if (isinstance(data, dict) and set(data) == {"day", "kind", "shown"}
                and type(data["shown"]) is bool
                and data["kind"] in KINDS and isinstance(data["day"], str)):
            try:
                day = date.fromisoformat(data["day"])
            except ValueError:
                pass
            else:
                if day.isoformat() == data["day"] and 0 <= (self._today - day).days <= 3:
                    self.item = data
                    return
        self.forget()

    def _write(self, data):
        self.leave()
        try:
            self.save.set(KEY, data)
        except ERRORS:
            self.failed = True
            return False
        self.failed = False
        self.item = data
        return True

    def leave(self):
        self.offer = None

    def forget(self):
        """包括读写出错后的显式重试。失败后不再自动写入或发起回访。"""
        return self._write(None)

    def expire(self):
        today = self.clock().date()
        if today == self._today:
            return
        self.leave()
        rollback = today < self._today
        self._today = today
        if self.item and not self.failed:
            if rollback or (today - date.fromisoformat(self.item["day"])).days > 3:
                self.forget()

    def suggest(self, kind="blue"):
        self.expire()
        if self.failed or self.item or kind not in KINDS:
            self.leave()
            return False
        self.offer = kind
        return True

    def confirm(self):
        self.expire()
        if not self.offer or self.failed or self.item:
            return False
        return self._write({"day": self._today.isoformat(), "kind": self.offer, "shown": False})

    def ready(self):
        self.expire()
        return bool(self.item and not self.failed and self.item["day"] < self._today.isoformat())

    def _current(self, *, unseen=False):
        """显示前再次核对存档，拒绝已被消费或替换的旧约定。"""
        if not self.ready() or (unseen and self.item["shown"]):
            return False
        try:
            if self.save.get(KEY) != self.item:
                self.item = None
                return False
        except ERRORS:
            self.failed = True
            return False
        return True

    def mark_shown(self):
        """先持久化桌面问候状态，保留在本机聊天展开的机会。"""
        return self._current(unseen=True) and self._write(dict(self.item, shown=True))

    def consume(self):
        """先落盘清除，成功后调用方才显示具体问题。"""
        return self._current() and self.forget()
