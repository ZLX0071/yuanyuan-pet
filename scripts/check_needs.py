"""生活角补给、旧档兼容与事务回滚。只读仓库宠物包，使用临时数据库。"""
import math
import os
import sqlite3
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.life.save import Save
from yuanyuan.life.stats import Evolution


def check_decay(path):
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    db = Save(path)

    def resume(hours, hunger=80, rates=None):
        # 旧档缺水分和碗库存，直接从保存时间补算。
        db.set_many({"stats": {"hunger": hunger, "mood": 80, "intimacy": 50},
                     "last_seen": 1800000000 - hours * 3600})
        life = Evolution(pack if rates is None else replace(pack, life_decay=rates), db)
        assert db.get("stats") == life.as_dict() and life.intimacy == 50
        return life

    assert resume(13.75).mood == 38.75
    after = resume(13.75 + 1 / 60)
    assert math.isclose(after.mood, 38.75 - 5 / 60), after.mood
    whole = resume(16)
    assert whole.mood == 27.5 and whole.hydration == 0
    split = resume(13)
    for hours in (0.5, 1, 1.5):
        split.tick(hours)
    assert split.as_dict() == whole.as_dict()
    assert resume(1, 25).mood == 75
    for hunger, expected in ((26, 80), (25, 80), (24, 76)):
        assert resume(2, hunger, {"hunger": 0, "mood": 0}).mood == expected
    # 20 小时后饱食归零，之后仍额外扣分。降低基础衰减以免心情触底。
    capped = resume(100, rates={"mood": 1})
    assert capped.hunger == 0 and capped.mood == 35.5
    assert resume(24, rates={"mood": 1}).as_dict() == capped.as_dict()
    db.close()


def check(path):
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    pack = replace(pack, life_interactions={"feed": {**pack.life_interactions["feed"], "cooldown_min": 1}})
    now = 1800000000
    db = Save(path)
    db.set("stats", {"hunger": 70, "mood": 60, "intimacy": 4})
    life = Evolution(pack, db)
    assert life.hydration == 80 and life.need() is None
    life.tick(2)
    assert life.hydration == 70 and life.hunger == 62
    life.save_stats()
    db.close()
    db = Save(path)
    with patch("time.time", return_value=now + 3600):
        life = Evolution(pack, db)
        assert life.hydration == 65 and life.hunger == 58
    life.hydration = life.hunger = 30
    assert life.need() is None
    assert not life.consume("water") and not life.consume("food")
    assert not life.consume("unknown", manual=True)
    life.hunger, life.hydration = 20, 10
    assert life.need() == "water"
    assert not life.consume("food")
    life.save_stats()
    before = life.as_dict()
    # 在第二个键写入时使事务失败，确认第一个键也回滚。
    db._conn.execute("""CREATE TRIGGER fail_seen BEFORE UPDATE ON kv
                        WHEN NEW.key='last_seen' BEGIN SELECT RAISE(ABORT,'test'); END""")
    for action in (lambda: life.consume("water"), lambda: life.consume("water", manual=True),
                   lambda: life.do("feed")):
        try:
            action()
        except sqlite3.IntegrityError as error:
            assert str(error) == "test"
        else:
            raise AssertionError("写入失败应传递给界面")
        assert db.get("stats") == life.as_dict() == before
        assert db.get("last_feed_date") is None
    db._conn.execute("DROP TRIGGER fail_seen")
    assert life.consume("water") and life.hydration == 80 and life.need() == "food"
    assert life.consume("food") and life.hunger == 80 and life.need() is None
    assert not life.consume("food") and not life.consume("water")
    assert life.intimacy == 4 and life.mood == before["mood"]
    assert db.get("last_feed_date") is None and db.get("last_use_feed") is None
    assert life.consume("water", manual=True) and life.hydration == 100
    assert not life.consume("water", manual=True)
    assert life.do("feed")[0] == "eat" and life.intimacy == 6
    assert db.get("stats") == life.as_dict() and life.hydration == 100
    assert life.do("feed")[0] == "__cooldown__"
    life.hunger = life.hydration = 20
    assert life.need() == "food"
    life.hydration = 21
    assert life.need() == "food"
    assert life.consume("food") and db.get("last_use_feed") == now
    assert life.do("feed")[0] == "__cooldown__" and life.intimacy == 6
    for value in (None, True, [], {}, "oops", "nan", "inf", -1, 101):
        db.set("stats", {"hydration": value, "mood": 12})
        life = Evolution(pack, db)
        assert life.hydration == 80 and life.mood == 12
    db.set_many({"stats": ["bad"], "last_seen": "oops"})
    assert Evolution(pack, db).hydration == 80
    db.set("last_seen", now - 100 * 3600)
    life = Evolution(replace(pack, life_decay={"hydration": 1}), db)
    assert life.hydration == 56
    life.tick(100)
    assert life.hydration == 0
    db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, **{EDITION.env("PROFILE"): tmp}), \
            patch("time.time", return_value=1800000000):
        check_decay(Path(tmp) / "decay.db")
        check(Path(tmp) / "pet.db")
    print("✓ 离线心情与分段衰减、水分与饱食、自动补给、手动首喂、旧档重启、异常回滚")
