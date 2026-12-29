import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.profile import EDITION

# 明确列入离线检查，防止新加入的服务脚本被误执行。
OFFLINE = ("release_readiness stream conversation throw flight fetch_game memory pace portrait rhythm checkin aftercare tomorrow context listening looks workshop chat_actions chat_cues shared_chat recall diary journal visits presence care supplies dining needs corner fitting wardrobe gestures desktop notes official_calendar inbox companion gait export import loader m45 motion offline p0 p1 "
           "panel platform recovery save schedule sense storage timers upgrade14").split()


if EDITION.kind == "community":
    OFFLINE.insert(0, "community")


def wait_life_tick(life, *, frozen):
    """Cross a real smoke-clock boundary even on a fast runner."""
    from unittest.mock import patch
    from PyQt6.QtCore import QElapsedTimer
    from PyQt6.QtTest import QTest

    before = life.as_dict()
    elapsed = QElapsedTimer()
    elapsed.start()
    with patch.object(life, "tick", wraps=life.tick) as tick:
        while not tick.called and elapsed.elapsed() < 5000:
            QTest.qWait(20)
        assert tick.called, "养成计时器未触发"
    after = life.as_dict()
    if frozen:
        assert after == before, (before, after)
    else:
        assert after["hydration"] < before["hydration"], (before, after)
        assert life.save.get("stats")["hydration"] == after["hydration"]
    print("通过：跨养成计时边界", "精确奖励保持" if frozen else "真实衰减同步存档")
