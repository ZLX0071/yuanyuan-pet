"""只匹配用户发出的简短中文句子。无网络、日志或持久化。"""
from __future__ import annotations

from datetime import timedelta
import re

from . import journal as diary
from .journal import Journal
from .recall import chat_style

# 全句白名单，避免把转述、引用、条件句、提醒或长消息中的关键词当作指令。
_STOP = re.compile(r"(?:请|先)?(?:停(?:一下|下来|止(?:动作|互动)?)?|我想静静|安静一下|"
                   r"我?不玩了|我?(?:别|不要|不用|不想)(?:再)?(?:来|过来|打扰我|玩球|握手|蹭蹭我?|抱抱我?|动)了?)")
_TIRED = re.compile(r"(?:我)?(?:今天|现在|这会儿)?(?:我)?(?:(?:工作|上班|加班)(?:了?一天)?)?(?:感觉|觉得)?"
                    r"(?:真的?)?(?:好|很|有点儿?|有些|太|特别|实在太)?(?:累|疲惫|难过|不开心|心情不好)"
                    r"(?:了|死了)?(?:(?:想让你|想你)?(?:过来|来)?(?:陪陪我|抱抱我|蹭蹭我)|想休息一下)?")
_INVITE = re.compile(r"(?:今天|现在)?(?:我们|咱们|我?想要?|你能不能|可以|能|请你?)?"
                     r"(?:再|一起|来|陪我|和我|跟我|陪你|和你|跟你|过来|帮我){0,3}"
                     r"(玩(?:一会儿?|一下|个)?小?球球?|握(?:一握|个|握|下)?手|"
                     r"(?:蹭蹭|抱抱|陪陪)我?|给我(?:个|一个)抱抱)")
_FETCH = re.compile(r"(?:请你?|帮我)?(?:把小?球球?叼(?:给我|过来|回来)|叼小?球球?(?:给我|过来|回来))")
_PAW = re.compile(r"(?:请你?)?(?:伸出|给我)(?:你的小?|一只小?)?爪爪?")
_REPEAT = re.compile(r"(?:我们|咱们|我)?(?:还想|想|一起|陪我|来){0,2}再(?:一起)?(?:来一次|来一回|玩(?:一次|一会儿?|会儿?|一下)?)")

_YESTERDAY = re.compile(r"(?:你?还?记得|你还?记不记得|我还?记得|我想起了?|说起|聊到)?"
                        r"(?:我们俩?|咱们|我和你|你和我)?(?:昨天|昨日)(?:我们俩?|咱们|我和你|你和我)?"
                        r"(?:一起|陪我|陪你)?(.+?)(?:你?还记得)?")
_BALL = re.compile(r"(?:玩(?:过|了|过了)?的?(?:那[个颗只])?|的|那[个颗只])小?球球?(?:真好玩|真开心|好开心|好好玩|好有趣|还在)?"
                   r"|玩(?:了|过)?(?:几次)?小?球球?(?:了|过|了几次)?")
_ACTIONS = {
    "bring": _BALL,
    "paw": re.compile(r"握(?:过|了)?(?:几次)?握?手(?:了|过)?"),
    "cuddle": re.compile(r"摸(?:过|了)?摸?(?:几次)?(?:你的?)?(?:头头?|脑袋)(?:了|过)?"),
    "stroke": re.compile(r"轻抚(?:了|过)?脸颊"),
}
_GENERAL = re.compile(r"玩(?:了|过|过了)?(?:些)?(?:什么|啥|哪些游戏)|怎么互动的?|有哪些互动")


def _clean(text):
    if not isinstance(text, str) or not text or len(text) > 96:
        return ""
    text = re.sub(r"[\s，,。！？!?~～…]", "", text)
    text = re.sub(r"^(?:缘缘|元元)", "", text).rstrip("呀啊呢啦嘛吧")
    return text.removesuffix("好不好").removesuffix("好吗").removesuffix("吗")


def yesterday_ball_topic(text) -> bool:
    """不查日记，用于无记录或暂停时也能在本地回答明确的昨日玩球问题。"""
    match = _YESTERDAY.fullmatch(_clean(text))
    return bool(match and _BALL.fullmatch(match[1]))


def replay(text) -> bool:
    """意愿本身不指明项目。由调用方验证上下文，不能据此猜测玩过什么。"""
    return bool(_REPEAT.fullmatch(_clean(text)))


def _remember(action, journal):
    if not journal or not journal.enabled:
        return None
    yesterday = (diary._today() - timedelta(days=1)).isoformat()
    row = journal.days.get(yesterday, {})
    counts = {"bring": row.get("play_ball", 0), "paw": row.get("shake", 0),
              "cuddle": row.get("pet", 0), "stroke": row.get("stroke", 0)}
    if _GENERAL.fullmatch(action):
        # 与回忆分享预览一致，摸头和轻抚都对应蹭蹭。
        counts["cuddle"] += counts.pop("stroke")
        most = max(counts, key=counts.get)
        return most if counts[most] else None
    for key, pattern in _ACTIONS.items():
        if counts[key] and pattern.fullmatch(action):
            return "cuddle" if key == "stroke" else key
    return None


def cue(text: str, journal: Journal | None = None) -> str | None:
    phrase = _clean(text)
    if not phrase or text.strip(" ！!。～~") in ("玩球", "握手", "摸摸", "散步", "晚安"):
        return None
    if _STOP.fullmatch(phrase):
        return "stop"
    if match := _YESTERDAY.fullmatch(phrase):
        return _remember(match[1], journal)
    if _TIRED.fullmatch(phrase) and not re.search(r"[?？吗]", text):
        return "cuddle"
    if _FETCH.fullmatch(phrase):
        return "bring"
    if _PAW.fullmatch(phrase):
        return "paw"
    if match := _INVITE.fullmatch(phrase):
        return {"玩": "bring", "握": "paw"}.get(match[1][0], "cuddle")
    return None


# 只为明确的日常互动换句说法。倾诉、安慰、拒绝和停止不使用性格台词。
_DEFAULT_LINES = {
    "greet": "你来啦！我一直在等你。",
    "hello": "你回来啦！我一直在等你。",
    "celebrate": "我也跟着你开心起来啦！",
    "bring": "一说到小球，我的尾巴就想摇起来！",
    "paw": "爪爪和你的手，最有默契啦。",
    "shake": "给你爪爪！",
    "play_ball": "我去追球啦！",
    "pet": "再摸一下嘛。",
    "walk": "出发！",
    "home": "晚安，明天见。",
    "cuddle": "我在呢，陪你歇一会儿。",
    "stop": "好，我安静陪着你。",
}
_CHAT_LINES = {
    "pet": {
        "greet": "你来啦，让我挨着你坐一会儿吧。",
        "celebrate": "你一开心，我就想凑过来蹭蹭你。",
        "bring": "好呀，等我把球叼回来，再挨着你歇会儿。",
        "paw": "好呀，可以多牵一会儿吗？",
        "pet": "嗯，就是这里……再摸一下嘛。",
        "walk": "好呀，我想挨着你走。",
        "home": "晚安，梦里也让我靠一靠吧。",
    },
    "play_ball": {
        "greet": "你来啦！猜猜谁的尾巴先摇起来了？",
        "celebrate": "好耶！我的尾巴快摇成小风车啦！",
        "bring": "准备好啦！这次能不能抛远一点？",
        "paw": "左爪还是右爪？猜一个！",
        "pet": "嘿嘿，头顶有点痒，尾巴都跟着动啦！",
        "walk": "出发！看谁先找到一片好看的叶子！",
        "home": "晚安！小尾巴也要下班啦。",
    },
    "shake": {
        "greet": "你来啦。今天想聊什么？我听着呢。",
        "celebrate": "真替你开心。愿意讲给我听听吗？",
        "bring": "好呀。等你抛出去，我再去追。",
        "paw": "给你小爪子。我们轻轻握一下。",
        "pet": "谢谢你呀，这样轻轻摸就很舒服。",
        "walk": "好，我跟着你的步子慢慢走。",
        "home": "晚安，安心睡吧。明天见。",
    },
}
_ALIASES = {"hello": "greet", "shake": "paw", "play_ball": "bring"}


def offline_line(kind: str, journal: Journal | None = None) -> str:
    fallback = _DEFAULT_LINES.get(kind, "我在呢。")
    if kind in ("cuddle", "stop"):
        return fallback
    lines = _CHAT_LINES.get(chat_style(journal), {})
    return lines.get(_ALIASES.get(kind, kind), fallback)
