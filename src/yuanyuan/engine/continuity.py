"""Short, explicitly requested follow-up. The desktop never names the feeling."""
from datetime import date, timedelta

from ..life.aftercare import Aftercare, detect, reported_relief

INVITE = "今天过得怎么样？点我可以在本机聊聊。"
LABEL = {"rest": "疲惫", "blue": "低落", "stress": "压力"}
ASK = {"rest": "你说有点累，这两天歇过来一点了吗？",
       "blue": "你说心里有点不好受，今天感觉怎么样？",
       "stress": "你提到压力有点大，这两天有没有松一口气？"}


class Continuity:
    def __init__(self, life, clock):
        self.life = life
        self.care = Aftercare(life.save, clock)
        self.declined = False
        self.asked = False
        if not life.journal.enabled:
            self.reset()

    def leave(self):
        self.care.leave()
        self.declined = self.asked = False

    def reset(self):
        self.leave()
        if self.care.item:
            self.care.forget()

    def reload(self):
        self.leave()
        self.care = Aftercare(self.life.save, self.care.clock)

    def listen(self, text):
        """Called in local mode only, before deciding whether to offer another check-in."""
        c = self.care
        c.leave()
        reply = text.strip(" ！!。～~")
        if (self.asked or c.item) and reply in ("不用问了", "别问了", "忘了吧", "取消关心",
                                               "不想聊了", "不想说", "跳过", "先不聊"):
            self.declined = True
            self.asked = False
            if c.item and not c.forget():
                return "我会先安静下来。清除没有成功，请重试。"
            return "好，不追问了。我在旁边陪你。"
        if (self.asked or c.item) and reported_relief(text):
            self.asked = False
            if c.item and not c.forget():
                return "听到你好些了，我也放心了。请重试清除这次关心。"
            return "听到你好些了，我也松了口气。今天就慢慢来吧。"
        if self.asked:
            self.asked = False
            if reply in ("还是那样", "还是不太好", "不太好", "没好", "没什么变化", "还没", "没好转"):
                return "嗯，还没缓过来也没关系。我陪你坐一会儿，想说的时候再说。"

    def suggest(self, text):
        if self.life.journal.enabled and not self.declined and (kind := detect(text)):
            self.care.suggest(kind)

    def due(self):
        c = self.care
        return (self.life.journal.enabled and c.ready() and not c.item["shown"]
                and 9 <= c.clock().hour < 22)

    def welcome(self):
        c = self.care
        if self.due() and c.mark_shown():
            return INVITE

    def question(self):
        c = self.care
        if self.life.journal.enabled and c.ready():
            kind = c.item["kind"]
            age = (c.clock().date() - date.fromisoformat(c.item["day"])).days
            if c.consume():
                self.asked = self.declined = True
                return ("昨天" if age == 1 else "前天" if age == 2 else "前几天") + ASK[kind] + " 不想聊也没关系。"

    def card(self):
        c = self.care
        c.expire()
        if c.failed:
            return "关心已暂停。存档不可用，请重试清除，避免重启后保留。", "", "重试清除"
        if not self.life.journal.enabled:
            return
        if c.offer:
            return (f"明天起三天内，问候你一次好吗？\n本机只记「{LABEL[c.offer]}」、日期和问候状态。",
                    "好，问我一次", "不用啦")
        if c.item:
            if c.ready():
                return "还记得那次约定吗？今天想在这里聊聊吗？", "本机聊聊", "跳过并忘记"
            end = date.fromisoformat(c.item["day"]) + timedelta(days=3)
            return f"约好啦，明天起到 {end.month} 月 {end.day} 日，只问候一次。", "", "取消关心"
