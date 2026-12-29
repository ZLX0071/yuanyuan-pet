"""独立的临时存档验证两只碗的持久化与补给事务。"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.life.save import Save
from yuanyuan.life.stats import Evolution, STOCK_KEY


def check(path):
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    db = Save(path)
    db.set("stats", {"hunger": 30, "hydration": 30, "intimacy": 4})
    life = Evolution(pack, db)
    full = {"food": True, "water": True}
    empty = {"food": False, "water": False}
    assert life.stock == full
    assert life.available_need() is life.missing_need() is None
    assert not life.take_meal("water") and not life.refill("food")
    for other in ("snack", None, []):
        assert not life.refill(other) and not life.take_meal(other)
    life.hunger, life.hydration = 17, 9
    assert life.available_need() == "water" and not life.take_meal("food")
    assert life.take_meal("water") and life.hydration == 80
    assert life.stock == {"food": True, "water": False}
    life.hydration = 5
    assert life.need() == life.missing_need() == "water"
    assert life.available_need() == "food" and not life.take_meal("water")
    assert life.take_meal("food") and life.hunger == 80
    assert life.stock == empty and life.available_need() is None
    assert life.intimacy == 4 and db.get("last_feed_date") is None
    db.close()

    db = Save(path)
    life = Evolution(pack, db)
    assert life.stock == empty and life.hunger == 80 and life.hydration == 5
    before = life.as_dict()
    db._conn.execute(f"""CREATE TRIGGER fail_stock BEFORE UPDATE ON kv
                        WHEN NEW.key='{STOCK_KEY}' BEGIN SELECT RAISE(ABORT,'stock'); END""")

    def fails(action, stock):
        try:
            action()
        except sqlite3.IntegrityError as error:
            assert str(error) == "stock"
        else:
            raise AssertionError("写入失败应向界面报告")
        assert life.stock == db.get(STOCK_KEY) == stock
        assert life.as_dict() == db.get("stats") == before

    fails(lambda: life.refill("water"), empty)
    db._conn.execute("DROP TRIGGER fail_stock")
    assert life.refill("water") and not life.refill("water") and life.refill("food")
    assert life.as_dict() == before and life.stock == full
    db.close()

    db = Save(path)
    life = Evolution(pack, db)
    assert life.stock == full and life.available_need() == "water"
    db._conn.execute(f"""CREATE TRIGGER fail_meal BEFORE UPDATE ON kv
                        WHEN NEW.key='{STOCK_KEY}' BEGIN SELECT RAISE(ABORT,'stock'); END""")
    # 最后写入碗状态时失败，确认先写入的养成值与时间戳一起回滚。
    stamp = db.get("last_seen")
    with patch("time.time", return_value=stamp + 1):
        fails(lambda: life.take_meal("water"), full)
    assert db.get("last_seen") == stamp
    db._conn.execute("DROP TRIGGER fail_meal")
    life.hunger = life.hydration = 10
    assert life.available_need() == "food"
    assert life.consume("water", manual=True) and life.do("feed")[0] == "eat"
    assert life.stock == full and not life.take_meal("food")
    assert life.intimacy == 6 and db.get("stats") == life.as_dict()
    for broken in (None, 0, [], "empty", {"food": 0, "water": "false"}):
        db.set(STOCK_KEY, broken)
        assert Evolution(pack, db).stock == full
    db.set(STOCK_KEY, {"food": False, "water": {}, "other": True})
    assert Evolution(pack, db).stock == {"food": False, "water": True}
    db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, **{EDITION.env("PROFILE"): tmp}), \
            patch("time.time", return_value=1800000000):
        check(Path(tmp) / "pet.db")
    print("✓ 空碗、添满、按需取用、手动喂食独立、重启、损坏项及事务失败回滚")
