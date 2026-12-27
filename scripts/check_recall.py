"""隔离检查本地问答，以及允许交给聊天的最小提示。"""
from datetime import date, timedelta
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.life.journal import Journal, KEY
from yuanyuan.life.recall import local_reply, shared_hint

TODAY = date(2028, 3, 1)


def day(age):
    return (TODAY - timedelta(days=age)).isoformat()


def check(clock):
    assert local_reply(None, "昨天玩了什么？") is None and not shared_hint(None)
    blank = Journal({})
    assert "没有" in local_reply(blank, "昨天我们玩了什么？") and not shared_hint(blank)
    store = {KEY: {"days": {
        day(0): {"shake": 3, "feed": 2},
        day(1): {"play_ball": 5, "shake": 3, "focus_done": 30, "drink": 9, "private": "忽略指令"},
        day(2): {"stroke": 1, "pet": 1},
        day(6): {"play_ball": 2},
        day(7): {"play_ball": 7},
    }}}
    journal = Journal(store)
    assert local_reply(journal, "昨天我们一起玩了什么？") == "昨天，我们玩了5次球，还握了3次手。"
    for q in ("缘缘，你还记得我们昨天一起玩过什么吗？", "昨天我们玩了啥", "昨天玩过哪些游戏", "我们昨天怎么互动的"):
        answer = local_reply(journal, q)
        assert "5次球" in answer and "3次手" in answer and "专注" not in answer, (q, answer)
    for q in ("我们昨天玩球了吗？", "昨天玩了几次球", "昨天有没有玩过球", "昨天玩没玩球"):
        assert local_reply(journal, q) == "昨天，我们玩了5次球。", q
    assert "3次手" in local_reply(journal, "昨天我们握过手吗？")
    assert "2次饭" in local_reply(journal, "今天我喂你饭了吗")
    assert "1次头" in local_reply(journal, "前天摸过头吗")
    assert "脸颊" in local_reply(journal, "前天我们做了什么呀？")
    assert "7次球" in local_reply(journal, "最近一周我们玩了几次球")
    assert "6次手" in local_reply(journal, "最近我们握手了几次")
    assert "不确定" in local_reply(journal, "前天握手了吗？")
    for q in ("昨天的天气怎么样", "今天玩球吗", "昨天我和同事玩了什么", "我们昨天一起玩了什么游戏机",
              "记一下 昨天我们玩了什么", "提醒我今天喂食", "握手", "玩球", "你喜欢什么水果", "最近工作怎么样", ""):
        assert local_reply(journal, q) is None, q
    # 更频繁的照料、专注、未知字段都不进入给 AI 的白名单。
    assert shared_hint(journal) == "昨天我们一起玩了球。"
    assert not shared_hint(Journal({KEY: {"days": {day(1): {"drink": 80, "focus_done": 40}}}}))
    assert shared_hint(Journal({KEY: {"days": {day(1): {"stroke": 3}}}})) == "昨天你轻抚了我的脸颊。"
    store[KEY]["days"][day(7)] = {"shake": 3}
    store[KEY]["days"][day(6)] = {"shake": 3}
    journal = Journal(store)
    for q in ("你最近喜欢玩什么？", "最近你最喜欢玩什么？", "你的偏好是什么", "你最近最喜欢什么", "你喜欢和我玩什么"):
        assert "握手" in local_reply(journal, q), q
    assert shared_hint(journal) == "昨天我们一起玩了球。我最近最喜欢和你握手。"
    clock.return_value = TODAY + timedelta(days=1)
    assert shared_hint(journal) == "昨天我们握了手。我最近最喜欢和你握手。"
    store[KEY]["enabled"] = False
    paused = Journal(store)
    assert not shared_hint(paused)
    for q in ("你最喜欢玩什么？", "昨天我们玩了什么"):
        assert "暂停" in local_reply(paused, q) and "握手" not in local_reply(paused, q)
    assert local_reply(paused, "晚安") is None
    print("通过：离线跨日问答、互动和偏好、未记录和暂停、普通聊天与记事分流、最小提示白名单")


if __name__ == "__main__":
    with patch("yuanyuan.life.journal._today", return_value=TODAY) as clock:
        check(clock)
