"""只用合成短句测试明日计划，不启动桌宠或访问存档。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.life.tomorrow import QUESTIONS, detect


def check():
    plans = {
        "report": ("明天要给客户汇报", "缘缘，我明天下午三点要向客户汇报方案，有点紧张。",
                   "明天我得做项目汇报", "我明早要去给客户做汇报", "明天有个重要的汇报"),
        "interview": ("我明天有面试", "明天上午我有一场面试！", "明天要去面试了，好紧张啊",
                      "我明天 10:30 参加线上面试", "明天我有个很重要的面试"),
        "exam": ("明天考试", "我明天上午九点半有笔试，现在有点紧张。", "我明天就要参加期末考试了。", "明天我有一门考试", "我有点紧张，明天要考试"),
        "demo": ("我明天要给客户演示产品", "明天要做演示", "明天下午我得做个产品演示", "我明天有场方案演示"),
        "defense": ("明天我要答辩", "我明天要参加毕业答辩了", "明早论文答辩", "明天我有一场答辩"),
    }
    assert set(QUESTIONS) == plans.keys()
    for key, phrases in plans.items():
        assert QUESTIONS[key].endswith("？") and len(QUESTIONS[key]) <= 24
        for phrase in phrases:
            assert detect(phrase) == key, (phrase, detect(phrase))
    rejected = (
        None, False, 123, "", "明天", "我去考试", "我后天面试", "我明年答辩", "明天面试" * 100,
        "明天我朋友要面试", "同事说我明天要考试", "我明天陪她去面试", "我妈明天要答辩",
        "我明天要面试新人", "我明天看客户演示", "明天客户给我汇报", "明天给我汇报",
        "我明天不用考试了", "明天不是我答辩", "明天的演示取消了", "我明天要准备面试",
        "明天面试材料要交", "明天我去参加面试吗", "我明天要考试？", "明天我想去面试",
        "明天我应该会去面试", "明天上午有空的话我再去面试", "明天我可能要去给客户汇报",
        "明天面试还是答辩", "明天25点考试", "明天帮我面试", "明天请向客户汇报",
        "明天演示一下", "明天给客户汇报吧", "明天去考试好不好", "明天帮我看看面试", "明天考试，后天面试", "我明天有考试，但不知道去不去",
    )
    wrappers = ("她说{}", "“{}”", "假如{}", "帮我记录{}", "明天提醒我{}", "翻译：{}",
                "也许{}", "别记{}", "{}，不要记下来", "{}。不用问我", "{}，改期了", "{}？")
    negatives = list(rejected)
    for phrases in plans.values():
        negatives.extend(pattern.format(phrases[0]) for pattern in wrappers)
    for phrase in negatives:
        assert detect(phrase) is None, (phrase, detect(phrase))
    print(f"通过：明日计划 {sum(map(len, plans.values()))} 例，拒绝识别 {len(negatives)} 例")


if __name__ == "__main__":
    check()
