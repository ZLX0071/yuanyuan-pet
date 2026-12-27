"""用本地日记回答明确的回忆问题。给模型的提示另走固定短句白名单。"""
from __future__ import annotations

from datetime import timedelta
import re

from . import journal as diary
from .journal import Journal
from .moments import remember

# 只在本机使用计数。轻抚和摸头在偏好中合并，回顾当天时保持原动作。
_ACTIONS = {
    "play_ball": (r"玩(?:了|过|过了|没玩)?(?:几次)?(?:小)?球球?", "我们玩了{n}次球"),
    "shake": (r"握(?:了|过|过了|没握)?(?:几次)?(?:握)?手", "我们握了{n}次手"),
    "pet": (r"摸(?:了|过|没摸)?(?:摸)?(?:几次)?(?:你的?)?(?:头头?|脑袋)", "你摸了我{n}次头"),
    "stroke": (r"(?:轻抚|摸摸?)(?:了|过)?(?:几次)?脸颊?", "你轻抚了我{n}次脸颊"),
    "feed": (r"喂(?:了|过)?(?:几次)?(?:你)?(?:饭|食|狗粮)", "你给我喂了{n}次饭"),
    "drink": (r"喂(?:了|过)?(?:几次)?(?:你)?水", "你给我喂了{n}次水"),
    "bath": (r"洗(?:了|过)?(?:几次)?澡", "你帮我洗了{n}次澡"),
    "food_refill": (r"添(?:了|过)?(?:几次)?粮", "你给我添了{n}次粮"),
    "water_refill": (r"加(?:了|过)?(?:几次)?水", "你给我加了{n}次水"),
    "focus_done": (r"(?:完成(?:了|过)?)?(?:几次)?专注", "我陪你完成了{n}次专注"),
}
_PLAY = ("play_ball", "shake", "pet", "stroke")
_HABIT = {
    "play_ball": "我最近最喜欢和你玩球。",
    "shake": "我最近最喜欢和你握手。",
    "pet": "我最近最喜欢你摸摸我的头。",
}
# 语气仅描述说话方式，不能暗示主人喜欢什么，也不与近期活动偏好竞争。
_TONE = {
    "pet": "闲聊语气：亲昵，偶尔撒个娇。",
    "play_ball": "闲聊语气：轻快，带点俏皮。",
    "shake": "闲聊语气：乖巧，认真接话。",
}
_AGES = {"今天": 0, "昨天": 1, "前天": 2, "昨日": 1, "今日": 0}
_RECENT = ("这几天", "近七天", "最近一周", "最近七天", "最近7天", "最近")
_WHO = r"(?:我们俩?|咱们|我和你|你和我|我俩|你|我|缘缘)?"
_WHEN = re.compile(_WHO + r"(" + "|".join((*_AGES, *_RECENT)) + r")" + _WHO + r"(?:一起|陪你|陪我|给你|帮你)?(.+)")
_HABIT_Q = re.compile(r"(?:最近|现在|平时)?(?:你|缘缘)?(?:最近|现在|平时)?(?:的)?"
                      r"(?:(?:最|比较|更)?(?:爱|喜欢)(?:和我|跟我)?(?:一起)?(?:怎么互动|玩什么|玩啥|做什么|干嘛|什么互动|什么)"
                      r"|(?:有|有什么|养成了什么)?(?:什么)?(?:小)?(?:习惯|偏好)(?:是什么)?)")


def chat_style(journal: Journal | None) -> str:
    """与招呼动作共用门槛。关闭记忆立即退回原来的说话方式。"""
    if not journal or not journal.enabled:
        return ""
    manner = journal.manner
    return manner.style if manner.established and manner.style in _TONE else ""


def shared_hint(journal: Journal | None) -> str:
    """昨日一件事、近期偏好和闲聊语气。预览与主动分享使用完全相同的固定短句。"""
    if not journal or not journal.enabled:
        return ""
    yesterday = (diary._today() - timedelta(days=1)).isoformat()
    row = journal.days.get(yesterday, {})
    events = {
        "play_ball": "昨天我们一起玩了球。",
        "shake": "昨天我们握了手。",
        "pet": "昨天你摸了摸我的头。" if row.get("pet") else "昨天你轻抚了我的脸颊。",
    }
    counts = {key: row.get(key, 0) for key in events}
    counts["pet"] += row.get("stroke", 0)
    event = max(counts, key=counts.get)
    memory = (events[event] if counts[event] else "") + _HABIT.get(journal.preference, "")
    tone = _TONE.get(chat_style(journal), "")
    return "\n".join(part for part in (memory, tone) if part)


def local_reply(journal: Journal | None, text: str) -> str | None:
    """只接管明确问句，保留普通聊天、动作口令和记事。最近指含今天的七天。"""
    if not journal or not isinstance(text, str) or len(text) > 96:
        return None
    question = re.sub(r"[\s，,。！？!?~～、]", "", text)
    question = re.sub(r"^(?:缘缘|元元)?(?:你?还?记得|你还?记不记得|帮我回忆一下|说说)?", "", question)
    question = question.rstrip("吗呀啊呢啦嘛吧")
    question = question.removesuffix("来着")
    if re.fullmatch(r"(?:翻翻|看看|打开)?(?:我们|咱们|我俩)?的?(?:纪念册|共同回忆|珍藏的小事|有什么值得纪念的(?:小事|事|事情))", question):
        return remember(journal)
    milestone = re.fullmatch(r"(?:我们|咱们|我俩)是?(?:什么时候|哪天|哪一天)(?:成为|成了|变成|达到|变得)?了?(亲密伙伴|心有灵犀)的?", question)
    if milestone:
        return remember(journal, milestone[1])
    if _HABIT_Q.fullmatch(question):
        if not journal.enabled:
            return "陪伴日记的记忆暂停啦，恢复后我才能按我们的习惯回答。"
        return _HABIT.get(journal.preference, "我还在慢慢认识你，等我们多玩几天再告诉你吧。")

    match = _WHEN.fullmatch(question)
    if not match:
        return None
    when, action = match.groups()
    if when in ("今天", "今日") and not re.search("了|过|几次|有没有|是否|没", action):
        # “今天玩球吗”更像邀约，不能擅自当成回忆。
        return None
    if re.fullmatch(r"玩(?:了|过|过了)?(?:些)?(?:什么|啥|哪些游戏)|怎么互动的?|有哪些互动", action):
        keys = _PLAY
    elif re.fullmatch(r"(?:做|干|发生)(?:了|过)?(?:些)?(?:什么|啥)(?:事|小事)?|干嘛了|有什么回忆", action):
        keys = tuple(_ACTIONS)
    else:
        action = re.sub(r"^(?:有没有|是否|有)", "", action)
        action = re.sub(r"(了|过)?(几次|几回|没有|没)?$", "", action)
        keys = tuple(k for k, (pattern, _) in _ACTIONS.items() if re.fullmatch(pattern, action))
        if not keys:
            return None
    if not journal.enabled:
        return "陪伴日记的记忆暂停啦。你可以在日记里查看旧记录，或恢复记忆再问我。"

    today = diary._today()
    ages = range(7) if when in _RECENT else (_AGES[when],)
    days = journal.days
    rows = [days.get((today - timedelta(days=i)).isoformat(), {}) for i in ages]
    period = "最近七天" if when in _RECENT else when
    counts = {k: sum(row.get(k, 0) for row in rows) for k in keys}
    active = sorted((k for k in keys if counts[k]), key=counts.get, reverse=True)
    if not active:
        return f"陪伴日记里没有{period}的这类记录，我不确定，不能乱猜呀。"
    phrases = [_ACTIONS[k][1].format(n=counts[k]) for k in active[:3]]
    # 连续的动作由同一个人发起时，省去重复的主语。
    for i in range(len(phrases) - 1, 0, -1):
        for who in ("我们", "你"):
            if phrases[i].startswith(who) and phrases[i-1].startswith(who):
                phrases[i] = "还" + phrases[i][len(who):]
    end = "。还有些小事，翻开陪伴日记就能看到啦。" if len(active) > 3 else "。"
    if keys == _PLAY and len(active) <= 3 and when in ("昨天", "昨日"):
        favorite = journal.preference
        if favorite == active[0] or (favorite == "pet" and active[0] == "stroke"):
            end += {"play_ball": "你一说起小球，我就想摇尾巴！",
                    "pet": "一想起来，就又想蹭蹭你的手。",
                    "shake": "嘿嘿，今天也给你留了一只小爪爪。"}[favorite]
    return period + "，" + "，".join(phrases) + end
