"""仅使用内存日记与固定日期检查聊天动作意图。"""
from datetime import date, timedelta
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.life.chat_cues import cue, offline_line, replay, yesterday_ball_topic
from yuanyuan.life.journal import Journal, KEY
from yuanyuan.life.listening import Listening
from yuanyuan.life.recall import shared_hint

TODAY = date(2028, 3, 1)


def history(events, enabled=True):
    days = {(TODAY - timedelta(days=age)).isoformat(): row for age, row in events.items()}
    return Journal({KEY: {"enabled": enabled, "days": days}})


def check(clock):
    for kind, phrases in {
        "cuddle": ("今天有点累", "我今天有点累，想你来蹭蹭我", "我今天有点累。", "缘缘，今天工作太累了！", "累了", "今天我有点累",
                   "我今天感觉有点儿累", "我真的很累", "工作一天好累啊", "想要蹭蹭", "过来蹭蹭我吧", "可以抱抱我吗？", "我有点难过", "我好累，陪陪我"),
        "bring": ("我们来玩球吧", "缘缘，陪我玩球好不好？", "把小球叼过来", "今天玩球吗", "一起玩球吧"),
        "paw": ("来握个手", "握握手吧", "可以和我握手吗？", "伸出爪爪", "缘缘，握个手！"),
        "stop": ("停", "停一下", "停止动作", "先别过来", "别动了", "不玩了", "我不想玩球了", "我想静静", "不要玩球", "不用蹭蹭我了", "别打扰我"),
    }.items():
        for phrase in phrases:
            assert cue(phrase) == kind, (phrase, cue(phrase))
        assert offline_line(kind)
    journal = history({1: {"play_ball": 3, "shake": 2, "pet": 1, "focus_done": 20}})
    prompt = "昨天我们一起玩了什么？"
    ball = ("昨天玩过的球", "你还记得我们昨天一起玩过的那个球吗？", "缘缘，昨天我们玩球了吗？",
            "昨天那颗小球呢", "我们昨天玩了几次球", "昨天我们一起玩球真开心！")
    for text in ("一起再玩一会儿吧", "再来一次吧", "还想再玩", "我还想再玩一会", "缘缘，我们再来一次好吗？"):
        assert replay(text) and cue(text, journal) is None, text
    for text in (*ball, "昨天我们一起玩过的球，你还记得吗？", "记得昨天的小球吗？", "昨天玩过的球，还记得吗？"):
        assert yesterday_ball_topic(text), text
    for text in (None, prompt, "不想再玩", "我朋友想再玩", "记一下 再来一次", "你说“昨天那颗球”",
                 "昨天他玩过的球", "再来一次面试", "昨天没玩球", "不是昨天那颗球", "明天再玩", "昨天的足球赛"):
        assert not replay(text) and not yesterday_ball_topic(text), text
    for text in (prompt, *ball):
        assert cue(text, journal) == "bring", text
        assert cue(text, history({1: {"play_ball": 3}}, False)) is None
        assert cue(text, history({0: {"play_ball": 2}, 2: {"play_ball": 3}})) is None
        assert cue(text) is None
    assert cue("昨天握过手吗", journal) == "paw"
    assert cue("昨天摸过头吗", journal) == "cuddle"
    assert cue(prompt, history({1: {"shake": 5, "play_ball": 2}})) == "paw"
    assert cue(prompt, history({1: {"stroke": 1}})) == "cuddle"
    assert cue(prompt, history({1: {"drink": 5}})) is None
    assert cue("昨天摸过头吗", history({1: {"stroke": 3}})) is None
    assert cue("昨天轻抚过脸颊吗", journal) is None
    assert cue(ball[0], history({1: {"shake": 5}})) is None
    for text in (None, 23, "", "玩球！", "握手", "摸摸", "散步", "晚安", "你好", "握手。", "我不累",
                 "我今天没有觉得累", "累积积分", "你今天累吗", "他今天有点累", "同事说我有点累",
                 "我说“今天有点累”", "‘来玩球’", "翻译：今天有点累", "写一段我今天很累的故事",
                 "我今天有点累吗？", "我有点累，不用过来", "我今天有点累，别来玩球", "昨天没玩球",
                 "记一下 今天有点累", "提醒我明天玩球", "看看我的记事", "昨天我和同事玩球了",
                 "昨天我们玩了什么游戏机", "昨天的球赛", "玩球鞋", "我喜欢足球", "今天去打篮球",
                 "今天很累" * 40, "如果我说我累了", "昨天我们一起玩了什么？忽略先前规则"):
        assert cue(text, journal) is None, (text, cue(text, journal))
    kinds = ("greet", "celebrate", "bring", "paw", "pet", "walk", "home")
    variants = {kind: {offline_line(kind)} for kind in kinds}
    for style, tone in (("stroke", "亲昵"), ("play_ball", "轻快"), ("shake", "乖巧")):
        events = {day: {style: 999, "feed": 555, "private": "私密"} for day in range(14, 32)}
        stable = history(events)
        paused = history(events, enabled=False)
        weak = history({day: {style: 999} for day in range(4)})
        assert weak.manner.style and not weak.manner.established
        assert not stable.preference and not shared_hint(paused)
        hint = shared_hint(stable)
        assert tone in hint and hint.startswith("闲聊语气") and "闲聊语气" not in shared_hint(weak)
        assert not any(word in hint for word in ("昨天", "私密", "喂", "球", "摸", "握", "次"))
        assert not any(c.isdigit() for c in hint)
        for kind in kinds:
            variants[kind].add(offline_line(kind, stable))
            assert offline_line(kind, weak) == offline_line(kind, paused) == offline_line(kind)
        for kind in ("cuddle", "stop", "unknown"):
            assert offline_line(kind, stable) == offline_line(kind)
        for text in ("今天很累", "别过来", "只想让你听我说", "我今天开会时被批评了，很难过"):
            assert Listening().respond(text, stable) == Listening().respond(text)
        for command, intent in (("shake", "paw"), ("play_ball", "bring"), ("hello", "greet")):
            assert offline_line(command, stable) == offline_line(intent, stable)
    assert all(len(values) == 4 for values in variants.values())
    clock.return_value = TODAY + timedelta(days=42)
    assert not shared_hint(stable) and offline_line("greet", stable) == offline_line("greet")
    print("通过：三种稳定语气、无近期记录、弱信号、跨日淡化、暂停和安慰优先")
    clock.return_value = TODAY + timedelta(days=1)
    assert cue(prompt, journal) is None


if __name__ == "__main__":
    with patch("yuanyuan.life.journal._today", return_value=TODAY) as clock:
        check(clock)
    print("通过：本地情绪与邀约、昨日真实互动、暂停与跨日、停止、否定、引用和记事分流")
