"""Short-lived conversation cues. No transcript, vectors or per-user emotion history."""
from dataclasses import dataclass
from datetime import date
import re
import time


@dataclass(frozen=True)
class Response:
    line: str = ""
    action: str | None = None
    disclosure: bool = False


# Fixed instructions only. Never append locally inferred state or the user's diary.
LISTEN_STYLE = (
    "主人倾诉时，接住这次对话中具体的一件小事，先听，不急着给建议或评价谁对谁错。"
    "分清主人和转述中的人，尊重最新的转折、好转、想安静或只想被倾听的意思。"
    "不要诊断、假装知道未提供的事或宣称已执行桌面动作。"
)

_WORK = re.compile(r"客户|工作|领导|同事|老板|主管|项目|加班|汇报|评审|投标|方案|验收|交付|开会|会议|需求|提案|同组|同部门|上班|下班")
_SETBACK = re.compile(r"被.{0,8}(?:否定|批评|驳回|退回|拒绝|忽视|打断|责怪|误解|质疑)|白忙|白费|白干|没(?:有)?通过|"
                      r"没人(?:听|理|在意|认可)|不被认可|不领情|又.{0,6}(?:改|重做|返工|推翻)|全.{0,3}重来|推倒重来|还要重做|全部重做|被打回|不如预期|搞砸|没做成")
_EFFORT = re.compile(r"加班|熬夜|忙了|改了.{1,5}[次遍版]|准备了|好不容易|花了|从早|一整天|辛辛苦苦|连续|忙到|熬到|反复")
_DISTRESS = re.compile(r"不太?开心|没有成就感|高兴不起来|情绪.{0,3}低落|心情.{0,3}(?:不好|差|糟|低落)|"
                       r"难过|难受|伤心|委屈|失落|压抑|失望|沮丧|低落|崩溃|焦虑|挫败|"
                       r"心(?:里|口).{0,5}(?:堵|沉|闷|酸|空落)|堵得慌|想哭|没劲|泄气|"
                       r"好烦|烦躁|心烦|烦死|压力.{0,4}大|有点烦|心累|疲惫|疲倦|累(?:了|死|坏|得|啊|呀|透|$)|撑不住|提不起劲|有点丧|不想说话")
_RELIEF = re.compile(r"好多了|好些了|没事了|缓过来|不难过了|不累了|想开了|开心多了|释怀了|松了口气|心情好了|"
                     r"终于.{0,6}(?:搞定|过了|通过|解决|成功)|没有不开心|(?<!不)很开心|(?<!不)太开心|有成就感|心情不错|挺开心|不再.{0,3}(?:难过|生气|委屈)")
_SPACE = re.compile(r"别(?:再)?过来|不用(?:来|过来|安慰|陪)|别(?:来|动|安慰|打扰)|不想被打扰|不要(?:过来|安慰|陪)|我想(?:自己|一个人)?静静|想一个人待|想静一静|先让我静")
_LISTEN = re.compile(r"只想.{0,5}(?:听我|陪我|陪陪|说说|吐槽)|不(?:用|想听|需要).{0,3}建议|听我说就好|先听我说")
_TASK = re.compile(r"翻译|润色|改写|转述|仿写|写一段|写个故事|提取|举例|模拟对话|如果我|假如|假设|记一下|提醒我|帮我记|别忘了|帮我(?:写|分析|整理|总结|回复)|怎么安慰|如何安慰")
_OTHER = re.compile(r"(?:客户|同事|老板|领导|主管|朋友|家人|同学|他|她|你)(?:今天|最近|昨天|现在|也|自己|看起来|好像|特别|很|有点|说|觉得|心情|跟我说|告诉我|不开心|难过|委屈|累)")
_CHANGE = re.compile(r"换个话题|说点别的|不聊了|不说这个|聊点别的|忘了这件事")
_NEGATE = re.compile(r"(?:并没有|没有|并非|并不|不觉得|不是|没那么|不再|不太|不怎么|一点也不|不)(?:感到|觉得|感觉|很|特别|有点|那么|真的|太|再){0,3}$")
_QUOTED = re.compile(r'“[^”]*(?:”|$)|「[^」]*(?:」|$)|‘[^’]*(?:’|$)|"[^"]*(?:"|$)|`[^`]*(?:`|$)')
_SPLIT = re.compile(r"[，,。！!；;：:\n]+|(?:但是|不过|可是|然而|后来|但|可(?=我)|其实|只是|就是)")


def _feeling(part):
    for match in _DISTRESS.finditer(part):
        if not _NEGATE.search(part[:match.start()]) and not part[match.end():].startswith(("吗", "么")):
            return True
    return False


class Listening:
    def __init__(self):
        self.clear()

    def clear(self):
        self.topic = ""
        self.deadline = 0.
        self.day = None
        self.turns = 0
        self.comforted = 0

    def expire(self):
        if self.topic and (time.monotonic() >= self.deadline or date.today() != self.day):
            self.clear()

    def respond(self, text, journal=None):
        self.expire()
        if not text or len(text) > 12000:
            self.clear()
            return Response()
        line = _QUOTED.sub("", text).strip()
        if _TASK.search(line) or _CHANGE.search(line) or not line:
            self.clear()
            return Response()

        work = bool(_WORK.search(line))
        if not work and self.turns >= 2:
            self.clear()
        prior = self.topic
        effort = setback = feeling = relief = other = False
        for part in _SPLIT.split(line):
            part = part.strip()
            if not part:
                continue
            if re.search(r"我(?:自己|的心|心里|觉得|真的|有点|现在|也|却|到现在)|^我", part):
                other = False
            if _OTHER.search(part) and not re.search(r"(?:让我|我被|我自己|我的|我很|我感到|我觉得|我有点)", part):
                other = True
            if other or "？" in part or "?" in part:
                continue
            if _SPACE.search(part):
                self.clear()
                return Response("好，我就在这里，等你想聊的时候再叫我。", "stop", True)
            if _RELIEF.search(part):
                relief, feeling, setback = True, False, False
                continue
            effort |= bool(_EFFORT.search(part))
            if _SETBACK.search(part):
                setback = True
            if _feeling(part):
                feeling, relief = True, False

        if relief:
            self.clear()
            return Response("听你说好多了，我也松了一口气。慢慢来就好。" if prior else "听到这儿，我的尾巴也摇起来啦。", "stop", True)
        listening = bool(_LISTEN.search(line)) and not other
        context = work or prior in ("work", "effort", "setback")
        implicit = context and setback and (effort or prior in ("effort", "work", "setback"))
        follow = prior and re.fullmatch(r"(?:我)?(?:还是|真的|现在)?(?:挺|有点|很|好)?(?:堵得慌|提不起劲|想哭|觉得不值|缓不过来|有点丧|不是滋味|想静一静|说不上来)[啊呢呀。…！]*", line)
        if not (feeling or implicit or follow or listening or work):
            self.clear()
            return Response()
        self.turns = 0 if work else self.turns + 1
        self.topic = ("setback" if setback else "effort" if effort else "work") if work else self.topic or "listen"
        self.deadline = time.monotonic() + 600
        self.day = date.today()
        if not (feeling or implicit or follow or listening):
            if other:
                self.clear()
                return Response()
            return Response("听起来今天有不少事。你想从哪一件说起？" if not setback else
                            "事情没按预期走。你愿意说说当时发生了什么吗？")
        if listening:
            answer = "好，我先听，不急着出主意。你慢慢说，我在呢。"
        elif self.comforted:
            answer = ("嗯，我还在听。你不用一下子把话都说清楚。" if self.comforted % 2 else
                      "我把小爪子留在这儿。想歇一会儿也没关系。")
        elif context and re.search(r"还要重做|推倒重来|全部重做|又得重来", line):
            answer = "忙了这么久还得重来，换谁都会有点泄气。你已经很用心了。"
        elif context and re.search(r"被.{0,6}批评|当众|被.{0,4}否定", line):
            answer = "被这样说，心里一定不好受。你想从哪儿说起，我都听着。"
        elif context and (setback or prior == "setback"):
            answer = "费了心思却没得到期待的结果，确实不好受。想说的话，我慢慢听。"
        elif context:
            answer = "今天工作里的这些事，让你有点不好受吧。要不要先陪我歇一会儿？"
        else:
            answer = "我在呢，陪你歇一会儿。"
        if not self.comforted and not listening and journal and journal.enabled:
            from .recall import shared_hint
            hint = shared_hint(journal)
            if hint.startswith("昨天"):
                answer = answer.split("。")[0] + "。" + hint.split("。")[0] + "，今天换我陪你。"
        self.comforted += 1
        return Response(answer, "cuddle", True)
