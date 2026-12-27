"""One explicitly chosen follow-up per profile. No transcript or presence timestamps."""
from datetime import datetime, timedelta
import re
import sqlite3

from .tomorrow import QUESTIONS, detect

KEY = "checkin.v1"
INVITE = "回来啦！昨天说的事，想聊聊吗？右键打开聊天吧。"
LABELS = {"report": "汇报", "exam": "考试", "demo": "演示", "interview": "面试", "defense": "答辩"}
CANCEL = re.compile(r"^(?:那件事|今天的事|明天的事|汇报|考试|演示|面试|答辩)?(?:改期了?|取消了?|改到.+了?|不用问(?:我)?了?|别再?问(?:我)?了?|忘了吧|不想聊了?)[呀吧啦。！!]*$")
ERRORS = (OSError, sqlite3.Error)


class CheckIn:
    def __init__(self, save, clock=None):
        self.save = save
        self.clock = clock or datetime.now
        self.offer = self.item = None
        self.failed = False
        self.suppressed = False
        self.asked = False
        try:
            data = save.get(KEY)
        except ERRORS:
            self.failed = True
            return
        if data is not None:
            if (isinstance(data, dict) and set(data) == {"day", "kind", "shown"}
                    and isinstance(data["kind"], str) and data["kind"] in QUESTIONS
                    and isinstance(data["day"], str) and type(data["shown"]) is bool):
                self.item = data
                self.expire()
            else:
                self.forget()

    def _write(self, data):
        try:
            self.save.set(KEY, data)
        except ERRORS:
            self.failed = True
            return False
        self.failed = False
        self.item = data
        return True

    def forget(self):
        self.offer = None
        self.suppressed = True
        self.asked = False
        return self._write(None)

    def leave(self):
        self.offer = None
        self.asked = False

    def expire(self):
        today = self.clock().date()
        tomorrow = (today + timedelta(days=1)).isoformat()
        if self.offer and self.offer["day"] != tomorrow:
            self.offer = None
        if self.item and self.item["day"] not in (today.isoformat(), tomorrow) and not self.failed:
            self.forget()

    def incoming(self, text):
        self.expire()
        if (self.item or self.offer) and CANCEL.fullmatch(text.strip()):
            if self.item:
                self.forget()
            else:
                self.offer = None
            return "好，这次就不问啦。" if not self.failed else "本次已暂停，请重试清除。"
        self.offer = None
        kind = detect(text)
        if kind and not self.item and not self.failed:
            self.offer = dict(day=(self.clock().date()+timedelta(days=1)).isoformat(), kind=kind, shown=False)
        return None

    def confirm(self):
        self.expire()
        if self.offer and self._write(self.offer):
            self.offer = None
            self.suppressed = False
            return True
        return False

    def ready(self):
        now = self.clock()
        return bool(self.item and not self.suppressed and not self.failed
                    and self.item["day"] == now.date().isoformat() and now.hour >= 17)

    def welcome(self):
        # Consume the desktop greeting before display, even across a forced quit.
        if (self.ready() and self.clock().hour < 22 and not self.item["shown"]
                and self._write(dict(self.item, shown=True))):
            return INVITE

    def question(self):
        if self.ready():
            kind = self.item["kind"]
            if self.forget():
                self.asked = True
                return QUESTIONS[kind]

    def answer(self, text):
        if not self.asked:
            return None
        self.asked = False
        if re.fullmatch(r"(?:我)?(?:不想说了?|不想聊了?|算了|跳过|以后再说|下次吧)[。！!]*", text.strip()):
            return "好，今天就不问啦。我陪你安静一会儿。", "stop"
        if re.fullmatch(r"(?:今天|结果|还|挺|很|特别|非常|蛮|一切)*(?:顺利|不错|通过|成功|过了|搞定|超出预期)(?:了|呀|的|啦|哦|！|!|。)*", text.strip()):
            return "太好啦！昨天你说起这件事，今天就有了好消息。让我也跟着摇摇尾巴！", "stop"
        if re.fullmatch(r"(?:今天|结果|还是|有点|很|挺)*(?:没过|没通过|搞砸了?|不顺利|不太顺利|不太好|不理想|失败了?)[。！!]*", text.strip()):
            return "昨天还惦记着，今天没能如愿，心里不好受吧。我陪你缓一缓。", "cuddle"
