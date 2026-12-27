"""系统空闲接口与迎接判定。测试仅用虚构时间，原生值只核对有效性。"""
import ctypes
from pathlib import Path
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.sense import presence


def check_transitions():
    p = presence.Presence()
    assert not p.away
    assert not p.update(0, 0)
    assert not p.update(119, 119) and not p.away
    assert not p.update(120, 120) and p.away
    assert not p.update(599, 599)
    assert not p.update(0, 599.5) and not p.away
    assert not p.update(600, 1200) and p.away
    assert p.update(.25, 1201) and not p.away
    assert not p.update(0, 1202)
    assert not p.update(999, 2202)
    assert p.update(1, 2203)
    assert not p.update(0, 4000)  # 休眠/停止轮询本身不等于离开
    assert not p.update(650, 4001) and not p.update(0, 4002)  # 瞬时错误
    assert not p.update(600, 4602) and not p.update(35, 4900)  # 错过不补
    assert not p.update(0, 4901)
    assert not p.update(600, 5501) and not p.update(0, 2)
    for value in (None, -1, float("nan"), float("inf"), True, "0", 10**1000):
        p = presence.Presence()
        assert not p.update(900, 1)
        assert not p.update(value, 2) and not p.away
        assert not p.update(0, 3)


def check_readers():
    lib = Mock()

    def last(pointer):
        info = ctypes.cast(pointer, ctypes.POINTER(presence._LastInputInfo)).contents
        assert info.cbSize == 8
        info.dwTime = 0xFFFFFF00
        return 1

    lib.user32.GetLastInputInfo.side_effect = last
    lib.kernel32.GetTickCount.side_effect = [744, 0xFFFFFEFF]
    with patch.object(sys, "platform", "win32"), patch.object(ctypes, "windll", lib, create=True):
        presence._reader.cache_clear()
        assert presence.idle_seconds() == 1
        assert presence.idle_seconds() is None
        lib.user32.GetLastInputInfo.side_effect = [0, OSError()]
        assert presence.idle_seconds() is None
        assert presence.idle_seconds() is None
    with patch.object(sys, "platform", "darwin"), patch.object(ctypes, "CDLL") as load:
        presence._reader.cache_clear()
        read = load.return_value.CGEventSourceSecondsSinceLastEventType
        read.side_effect = [123.5, -1, float("inf")]
        assert presence.idle_seconds() == 123.5
        read.assert_called_once_with(1, 0xFFFFFFFF)
        assert presence.idle_seconds() is None
        assert presence.idle_seconds() is None
    presence._reader.cache_clear()
    if sys.platform in ("darwin", "win32"):
        assert presence.idle_seconds() is not None, "原生空闲接口不可用"
    else:
        assert presence.idle_seconds() is None


if __name__ == "__main__":
    check_transitions()
    check_readers()
    print("通过：空闲接口可用性、计时回绕、离开与单次迎接、异常回退")
