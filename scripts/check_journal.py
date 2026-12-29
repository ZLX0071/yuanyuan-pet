"""临时 SQLite 记录。覆盖本地日界、学习、隐私控制及事务回滚。"""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
from yuanyuan.life.journal import Journal, KEY, LABELS, recent_week
from yuanyuan.life.save import Save

TODAY = date(2028, 3, 1)


def day(age):
    return (TODAY - timedelta(days=age)).isoformat()


def check(path, clock):
    db = Save(path)
    j = Journal(db)
    assert j.enabled and not j.days and not j.replies and j.preference is None
    assert db.get(KEY) is None
    for kind in (None, False, "文本内容", [], {}, "reply", "chat"):
        assert j.record(kind, responding=True).data == j.data
    draft = j
    for key in LABELS:
        draft = draft.record(key, responding=True)
    assert draft.days == {day(0): dict.fromkeys(LABELS, 1)}
    assert draft.replies == {day(0): 3} and sum(draft.days[day(0)].values()) == 10
    assert db.get(KEY) is None and j.days == {}
    snapshot = draft.data
    snapshot["days"][day(0)]["pet"] = 100
    assert draft.days[day(0)]["pet"] == 1
    assert json.loads(json.dumps(draft.data)) == draft.data

    # 首日再多也不强行判断偏好。昨日为闰日。
    clock.return_value = TODAY - timedelta(days=1)
    j = j.record("stroke").record("pet", responding=True)
    assert j.preference is None
    clock.return_value = TODAY
    j = j.record("pet")
    assert j.preference == "pet"
    db.set_many({"stats": {"mood": 60}, KEY: j.data})
    db.close()

    db = Save(path)
    loaded = Journal(db)
    assert loaded.data == j.data and loaded.preference == "pet"
    before = db.get(KEY)
    db._conn.execute(f"""CREATE TRIGGER deny_journal BEFORE UPDATE ON kv
                          WHEN NEW.key='{KEY}' BEGIN SELECT RAISE(ABORT,'journal'); END""")
    for operation in (lambda: loaded.set_enabled(False), loaded.clear,
                      lambda: loaded.forget(day(1)),
                      lambda: db.set_many({"stats": {"mood": 70}, KEY: loaded.record("pet").data})):
        try:
            operation()
        except sqlite3.IntegrityError as exc:
            assert str(exc) == "journal"
        else:
            raise AssertionError("存档写入失败必须传递给界面")
        assert db.get(KEY) == loaded.data == before and db.get("stats") == {"mood": 60}
    db._conn.execute("DROP TRIGGER deny_journal")
    assert not loaded.set_enabled("false") and not loaded.forget([])
    assert loaded.set_enabled(False) and loaded.preference is None
    assert loaded.record("shake").data == loaded.data
    paused = Journal(db)
    assert not paused.enabled and paused.days == j.days
    assert paused.set_enabled(True) and paused.preference == "pet"
    assert paused.forget(date(2028, 2, 29)) and paused.preference is None
    assert Journal(db).replies == {} and not paused.forget(day(1))
    assert paused.set_enabled(False) and paused.clear()
    assert Journal(db).data == {"enabled": False, "days": {}, "replies": {}}

    def load(days):
        db.set(KEY, {"days": days})
        return Journal(db)

    # 本机回顾按自然日取七格，跨月闰日、缺页、过期和暂停都不补写。
    week_seed = {day(i): {"shake": i+1} for i in (0, 1, 5, 6, 7, 89, 90)}
    diary = load(week_seed)
    week = recent_week(diary.data, TODAY)
    assert list(week) == [day(i) for i in range(6, -1, -1)]
    assert week["2028-02-29"] == {"shake": 2} and not week[day(2)]
    assert sum(row.get("shake", 0) for row in week.values()) == 16
    week[day(0)].clear()
    assert diary.days[day(0)] == {"shake": 1}
    assert db.get(KEY) == {"days": week_seed}
    assert day(89) in diary.days and day(90) not in diary.days
    assert diary.pin(day(89), True) and not diary.pin(day(90), True)
    clock.return_value = TODAY + timedelta(days=1)
    assert day(6) not in recent_week(diary.data, clock.return_value)
    assert day(89) not in diary.days and diary.pins == {day(89): "shake"}
    assert diary.set_enabled(False) and recent_week(diary.data, clock.return_value) == {}
    assert diary.set_enabled(True) and diary.forget(day(1))
    assert recent_week(Journal(db).data, clock.return_value)[day(1)] == {}
    assert diary.clear() and not any(recent_week(diary.data, clock.return_value).values())
    clock.return_value = TODAY
    print("通过：七日回顾的自然日、闰日、缺页、暂停、单日删除、清空与 90 天珍藏边界")
    assert load({day(1): {"pet": 900}}).preference is None
    assert load({day(1): {"play_ball": 1}, day(0): {"play_ball": 1}}).preference is None
    assert load({day(0): {"shake": 1}, day(13): {"shake": 2}}).preference == "shake"
    assert load({day(0): {"shake": 1}, day(14): {"shake": 2}}).preference is None
    assert load({day(0): {"stroke": 999, "pet": 999, "play_ball": 3},
                 day(1): {"pet": 3, "play_ball": 3}}).preference is None
    assert load({day(0): {"shake": 3, "pet": 3},
                 day(1): {"shake": 2, "pet": 3}}).preference is None
    recent = load({day(0): {"play_ball": 3}, day(1): {"play_ball": 2},
                   day(12): {"pet": 50}, day(13): {"pet": 50}})
    assert recent.preference == "play_ball"
    clock.return_value = TODAY + timedelta(days=14)
    assert recent.preference is None and len(recent.days) == 4
    clock.return_value = TODAY

    # Long-term manner uses a separate horizon and never changes the stored schema.
    assert not load({day(0): {"pet": 999}}).manner.style
    equal = load({day(a): {"pet": 3, "shake": 3} for a in range(24)})
    assert not equal.manner.style
    for kind in ("stroke", "play_ball", "shake"):
        learned = load({day(a): {kind: 1} for a in range(4)})
        assert learned.manner.style == ("pet" if kind == "stroke" else kind)
        assert not learned.manner.established
        young = learned.manner.strength
        learned = load({day(a): {kind: 1} for a in range(18)})
        usual = learned.manner
        assert usual.established and young < usual.strength <= 1
        assert Journal(db).manner == usual
        assert learned.record("feed").manner == usual
        assert set(learned.data) == {"enabled", "days", "replies"}
        clock.return_value = TODAY+timedelta(days=16)
        assert learned.preference is None and 0 < learned.manner.strength < usual.strength
        clock.return_value = TODAY+timedelta(days=42)
        assert not learned.manner.style
        clock.return_value = TODAY
        assert learned.manner == usual
        with patch.object(db, "set", side_effect=OSError("readonly")):
            try:
                learned.clear()
            except OSError:
                pass
            else:
                raise AssertionError("expected write failure")
        assert learned.manner == usual
        assert learned.set_enabled(False) and not Journal(db).manner.style
        assert learned.set_enabled(True) and learned.manner == usual
        assert learned.forget(day(4)) and learned.manner.days == 17
        assert learned.clear() and not learned.manner.style
    from types import SimpleNamespace
    from yuanyuan.life.stats import Evolution
    pack = SimpleNamespace(path=Path("yuanyuan-silk"), growth_stages=[],
                           life_interactions={k: {"mood": 6} for k in ("shake", "play_ball", "pet")})
    for kind in pack.life_interactions:
        old = {day(a): {kind: 1} for a in range(14, 32)}
        learned = load(old)
        assert learned.preference is None and learned.favorite == kind
        life = Evolution(pack, db)
        life.mood = 21
        with patch.object(db, "set_many", side_effect=OSError("disk full")):
            try:
                life.do(kind)
            except OSError:
                pass
            else:
                raise AssertionError("expected rollback")
        assert life.mood == 21 and day(0) not in life.journal.days
        life.do(kind)
        assert 24 < life.mood <= 27
        assert life.mood == db.get("stats")["mood"]
        life = Evolution(pack, db)
        life.mood = 21
        life.do(kind)
        assert life.mood == 24
        clock.return_value = TODAY + timedelta(days=1)
        life.do(kind)
        assert life.mood > 27
        clock.return_value = TODAY
        assert life.journal.set_enabled(False)
        assert not life.journal.favorite
        life.mood = 55
        life.do(kind)
        assert life.mood == 61 and life.feeling == "自在放松"
    clash = load({**{day(a): {"pet": 2} for a in range(10, 32)},
                  day(0): {"shake": 2}, day(1): {"shake": 2}})
    assert clash.manner.style == "pet" and clash.favorite == "shake"
    print("通过：长期偏好回退、近期变化优先、每天首次心情恢复与跨重启回滚")
    changed = load({day(a): {"shake" if a < 14 else "pet": 1} for a in range(28)})
    assert changed.manner.style == "shake"
    print("通过：42 天表达、跨日学习、淡化、转变、暂停、只读与重启")
    for bad in (None, 7, True, [], "bad", {"days": [], "replies": 3}):
        db.set(KEY, bad)
        assert Journal(db).days == {}
    db.set(KEY, {"enabled": "false", "private": "discard", "days": {
        day(0): {"pet": True, "unknown": 1, "feed": 0, "shake": -1, "play_ball": 1.5,
                 "drink": "bad", "bath": 10000, "stroke": 1},
        day(1): [], day(89): {"shake": 2}, day(90): {"pet": 2}, day(-1): {"pet": 3},
        "2028-02-30": {"shake": 1}, "20280229": {"pet": 3}},
        "replies": {day(0): 10, day(1): True, day(89): 1, day(90): 1}})
    safe = Journal(db)
    assert not safe.enabled and safe.days == {day(0): {"stroke": 1}, day(89): {"shake": 2}}
    assert safe.replies == {day(89): 1}
    clock.return_value = TODAY + timedelta(days=1)
    assert safe.days == {day(0): {"stroke": 1}} and not safe.replies
    assert safe.set_enabled(True)
    assert db.get(KEY) == safe.data
    clock.return_value = TODAY + timedelta(days=90)
    assert not safe.days and safe.clear() and not db.get(KEY)["days"]
    from yuanyuan.life.moments import album, LIMIT
    from yuanyuan.life.recall import shared_hint, local_reply
    clock.return_value = TODAY
    pack.life_interactions["pet"]["intimacy"] = 1
    for score, name in ((39, "close"), (79, "soul")):
        load({})
        life = Evolution(pack, db)
        life.intimacy = score
        life.do("pet")
        assert album(Journal(db))[day(0)][0] == name
        q = f"我们是哪天成为{life.bond}的？"
        assert "2028 年 3 月 1 日" in local_reply(life.journal, q)
        assert life.journal.pin(day(0), True) and life.journal.pins[day(0)] == name
        life.do("pet")
        assert Journal(db).data["growth"] == {day(0): name}
        assert life.journal.forget(day(0)) and "growth" not in db.get(KEY)
        life.do("pet")
        assert "growth" not in db.get(KEY)
        assert "没有" in local_reply(life.journal, q)
    db.set(KEY, {"days": {day(i): {"shake": 1, "play_ball": 2} for i in range(30)},
                 "pins": {day(-1): "pet", day(2): "secret", "invalid": [], "2028-02-30": "shake"}})
    j = Journal(db)
    assert not j.pins and album(j)[day(0)] == ("team", "日记里的第 30 天")
    hint = shared_hint(j)
    assert all(j.pin(day(i), True) for i in range(LIMIT))
    assert not j.pin(day(LIMIT), True) and shared_hint(j) == hint
    assert j.record("stroke").pins == j.pins and not j.pin([], True)
    assert j.forget(day(0)) and day(0) not in Journal(db).pins
    assert "爪子" in local_reply(j, "我们有什么值得纪念的小事？")
    assert local_reply(j, "我想买一本纪念册") is None
    db.close()
    clock.return_value = TODAY + timedelta(days=91)
    db = Save(path)
    j = Journal(db)
    assert not j.days and len(album(j)) == LIMIT-1 and not shared_hint(j)
    assert "2028 年 2 月 29 日" in local_reply(j, "我们的纪念册")
    assert j.set_enabled(False) and "暂停" in local_reply(j, "翻翻纪念册")
    assert j.pin(day(1), False) and day(1) not in Journal(db).pins
    assert j.clear() and "pins" not in db.get(KEY)
    print("通过：纪念册闰日、30 天成长、上限、隐私、过期、重启、移除和清空")
    db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, **{EDITION.env("PROFILE"): folder}), \
            patch("yuanyuan.life.journal._today", return_value=TODAY) as clock:
        check(Path(folder) / "journal.db", clock)
    print("通过：日记白名单、偏好衰减与封顶、闰日、暂停、删除、90 天滚动、重启和事务回滚")
