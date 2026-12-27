"""Synthetic long-form and follow-up conversations, no profile or network."""
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from yuanyuan.life.listening import Listening

STORY = ("今天一早就去开会了，午饭只匆匆吃了两口，下午又和产品、研发把昨天定下来的验收标准逐条过了一遍。"
         "我把大家的意见都整理进了方案，还做了一份演示。快下班时客户突然说方向不对，整套材料还要重做。"
         "我嘴上说没事，但心里其实挺委屈的。")


def main():
    assert len(STORY) > 96
    for text in (STORY, "同事说他没事，可我自己真的有点难过。", "我不累，就是被当众批评后很委屈。",
                 "老板说‘别难过’，可我到现在还挺失落的。", "今天加班到这么晚，我不想听建议，只想你陪陪我。",
                 "我花了整整一周准备客户演示，结果方案又被退回了。",
                 "我今天从早忙到晚，工作上又得重新改需求，感觉之前的准备都白费了。",
                 "工作了这么久，一个人来来回回地跑。我还是觉得不太开心。"):
        reply = Listening().respond(text)
        assert reply.action == "cuddle" and reply.disclosure, (text, reply)
    for text in ("同事跟我说：‘我今天有点累，不太开心。’我让他先休息。", "我本来挺难过的，不过方案过了，现在开心多了。",
                 "我并没有不开心，只是在认真想方案。", "帮我润色这句话：今天开会我很难受，感觉自己被忽视了。",
                 "今天开了六个会，晚上还要交稿，终于搞定了，太有成就感啦！", "记一下 明天开会问问同事为什么不开心",
                 "我朋友最近工作不开心，我该怎么安慰她？", "我不累，也没有难过。", "开会讨论了产品的新需求。",
                 "你今天工作累了吗？", "他说他最近工作很忙，真的很难过。", "我昨天有点累，今天没有不开心。"):
        assert Listening().respond(text).action != "cuddle", text
    assert Listening().respond("我确实不开心，但请别过来，我想一个人静静").action == "stop"
    for first, second in (("今天的方案又被退回来了", "忙了这么久，感觉全白费了。"),
                          ("我把投标材料改了三遍", "还是没通过，心里堵得慌。")):
        context = Listening()
        assert not context.respond(first).action
        assert context.respond(second).action == "cuddle"
        assert "还在听" in context.respond("我还是觉得很委屈").line
        assert context.respond("现在已经好多了").action == "stop"
        assert not context.topic
    context = Listening()
    context.respond("方案被退回了")
    context.respond("换个话题，刚刚的球赛真精彩")
    assert not context.respond("又输了").action
    with patch("time.monotonic", return_value=10) as clock:
        context.respond("测试客户代号隐私内容方案改了三遍")
        assert "测试客户" not in repr(vars(context))
        clock.return_value += 601
        assert not context.respond("全白费了").action
    print("通过：工作长句、两轮承接、引用与否定、主动退让、话题切换、超时与不保存原文")


if __name__ == "__main__":
    main()
