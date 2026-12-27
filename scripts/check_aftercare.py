"""固定时钟和临时 SQLite 存档，不启动桌面或联网。"""
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.life.aftercare import Aftercare, KEY, detect, reported_relief
from yuanyuan.life.listening import Listening
from yuanyuan.life.save import Save


def check_text():
    for kind, phrases in {
        "rest": ("今天有点累", "我今天有点累", "今天我真的好累啊！", "我加班到很晚，感觉很疲惫。", "缘缘，我最近提不起劲"),
        "blue": ("方案又改了，忙了好几天。现在还得重做。我有点委屈。", "我有点难过", "我这两天心情很低落", "我今天开会被批评了，真的很委屈", "我不开心"),
        "stress": ("我最近压力很大", "我真的很焦虑", "我工作压力太大了", "今天，我有点心烦。"),
    }.items():
        for text in phrases:
            assert detect(text) == kind and not reported_relief(text), text
            response = Listening().respond(text)
            assert response.action == "cuddle" and response.disclosure, text
    for text in ("已经好多了", "谢谢你，我现在感觉好多了！", "我不累了", "我已经没事了，谢谢", "我心情好了"):
        assert reported_relief(text) and not detect(text), text
    for text in (None, 4, "", "我" * 100 + "好累", "他好累", "我同事有点难过", "你说我累了",
                 "“我很累”", "今天我没有觉得累", "我并不难过", "我没有不开心", "我不再焦虑了",
                 "帮我改写：我今天好累", "假如我真的很难过", "我有点累吗？", "我好累，别再问了",
                 "我累了，但已经没事了", "我好多了，不过还是难过", "她已经好多了", "他说我好多了",
                 "帮我翻译下面几句。我很难过。", "我真的好多了吗", "我还没好些呢", "翻译：我好多了", "我很开心", "项目已经解决了"):
        assert not detect(text) and not reported_relief(text), text
    print("通过：三类本人倾诉、明确好转、拒绝转述、否定、任务及含糊表达")


def check_storage(path):
    now = datetime(2031, 12, 31, 23, 59)

    def clock():
        return now

    save = Save(path)
    care = Aftercare(save, clock)
    assert not care.confirm() and not care.consume()
    assert care.suggest() and care.offer == "blue" and save.get(KEY) is None
    assert not Aftercare(save, clock).offer
    care.leave()
    assert not care.confirm() and not care.suggest("原话")
    assert care.suggest("rest")
    now += timedelta(minutes=1)
    assert not care.confirm() and not care.offer and save.get(KEY) is None

    text = "我今天开会被批评了，真的很委屈"
    assert care.suggest(detect(text)) and care.confirm()
    record = dict(day="2032-01-01", kind="blue", shown=False)
    assert save.get(KEY) == record and not care.confirm() and not care.suggest("stress")
    assert not care.ready() and not care.mark_shown() and not care.consume()
    save.close()
    assert text.encode() not in path.read_bytes()

    save = Save(path)
    now += timedelta(days=1)
    care = Aftercare(save, clock)
    stale = Aftercare(save, clock)
    assert care.ready() and care.mark_shown() and not care.mark_shown()
    assert not stale.mark_shown() and save.get(KEY) == dict(record, shown=True)
    save.close()

    save = Save(path)
    care = Aftercare(save, clock)
    assert care.ready() and not care.mark_shown()
    now += timedelta(days=2, hours=23, minutes=59)
    assert care.ready() and care.consume() and not care.consume()
    assert not Aftercare(save, clock).ready() and save.get(KEY) is None
    assert care.suggest("stress") and care.confirm()
    now += timedelta(minutes=1)
    assert care.consume() and not care.mark_shown()
    assert care.suggest() and care.confirm() and care.forget() and not save.get(KEY)
    print("通过：仅确认后保存、跨年邀约失效、重启问候去重、第三日展开、直接展开和撤销")

    for elapsed in (-1, 4):
        assert care.suggest() and care.confirm()
        now += timedelta(days=elapsed)
        care = Aftercare(save, clock)
        assert not care.ready() and not care.item and save.get(KEY) is None
    assert care.suggest() and care.confirm()
    now += timedelta(days=2)
    assert care.ready()
    now -= timedelta(days=1)
    assert not care.ready() and not save.get(KEY)
    now = datetime(2032, 2, 28)
    assert care.suggest() and care.confirm()
    now += timedelta(days=4)
    assert not care.consume() and not save.get(KEY)
    valid = dict(day=now.date().isoformat(), kind="stress", shown=False)
    for broken in ("", [], {}, dict(valid, kind=[]), dict(valid, day="20320303"),
                   dict(valid, day="2032-02-30"), dict(valid, shown=1), dict(valid, text="原话")):
        save.set(KEY, broken)
        assert not Aftercare(save, clock).item and save.get(KEY) is None
    print("通过：第四天清理、未来日期、运行中回拨、闰日和异常存档")

    assert care.suggest("rest")
    with patch.object(save, "set", side_effect=OSError("full")):
        assert not care.confirm() and care.failed and not care.item and not care.offer
    assert not save.get(KEY) and not care.suggest() and care.forget()
    assert care.suggest() and care.confirm()
    now += timedelta(days=1)
    with patch.object(save, "get", side_effect=sqlite3.DatabaseError("read")):
        assert Aftercare(save, clock).failed
        assert not care.mark_shown() and care.failed and not care.consume()
    for operation in ("mark_shown", "consume", "forget"):
        care = Aftercare(save, clock)
        save._conn.execute("PRAGMA query_only=ON")
        assert not getattr(care, operation)() and care.failed and not care.ready()
        save._conn.execute("PRAGMA query_only=OFF")
        assert not care.consume() and not care.mark_shown() and not save.get(KEY)["shown"]
    now += timedelta(days=3)
    with patch.object(save, "set", side_effect=PermissionError("readonly")):
        care = Aftercare(save, clock)
        assert care.failed and not care.ready() and not care.suggest()
    assert care.forget() and not care.failed and save.get(KEY) is None
    from yuanyuan.life.journal import Journal
    today = datetime.now()
    fresh = Aftercare(save, lambda: today)
    assert fresh.suggest() and fresh.confirm()
    journal = Journal(save).record("pet")
    with patch.object(save, "set_many", side_effect=OSError("readonly")):
        try:
            journal.set_enabled(False)
        except OSError:
            pass
        else:
            raise AssertionError("expected readonly")
        assert journal.enabled and save.get(KEY)
    assert journal.forget(today.date()) and not save.get(KEY)
    assert fresh.forget() and fresh.suggest("stress") and fresh.confirm()
    assert journal.clear() and not save.get(KEY)
    save.close()
    print("通过：读取异常、写满、SQLite 只读、清理失败停用、手动重试")


if __name__ == "__main__":
    check_text()
    with TemporaryDirectory() as folder:
        check_storage(Path(folder) / "aftercare.db")
