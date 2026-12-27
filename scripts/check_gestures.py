"""隔离验证奶油卷毛缘缘的原帧小动作、时序与中断优先级。"""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.animator import GESTURES, StateMachine
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.sense.focus import FocusTimer


def main():
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    frames = {name: [QPixmap(str(path)).scaledToWidth(135) for path in state.frame_paths]
              for name, state in pack.states.items()}
    now = 100.
    with patch("time.monotonic", lambda: now):
        sm = StateMachine(pack, frames)
        sm.roaming = False
        sm.focus = FocusTimer()
        pet = PetWindow(pack, sm)
        pet.place_on(app.primaryScreen())
        pet.show()
        assert not sm.play_gesture("peek")  # 开机动画
        now += 2
        sm._tick()
        assert not sm.play_gesture("unknown")
        assert set(sm.gestures) == GESTURES.keys()
        origin = pet.pos()
        for key, (pose, index) in {"stretch": ("excited", 0), "sniff": ("pet", 3),
                                   "peek": ("rise", 3)}.items():
            start = now
            assert sm.play_gesture(key) and not sm.play_gesture(key)
            seen = set()
            for i in range(48):
                now = start + i / 16
                sm._tick()
                pm, facing = pet.gait.sample(now, 1)
                assert facing == 1 and sm.current == "idle"
                assert not pm.isNull()
                seen.add(pm.cacheKey())
                if pm.cacheKey() == frames[pose][index].cacheKey():
                    assert not pet.grab().isNull()
            assert len(seen) >= 5 and frames[pose][index].cacheKey() in seen
            assert pet.pos() == origin and not sm.gesturing
            assert sm.current_pixmap().cacheKey() == frames["idle"][0].cacheKey()
        print("通过：三段点播、关键帧缓存、原地播放、恢复坐姿、拒绝重复点播")
        assert sm.play_gesture("stretch")
        sm.focus.restore({"deadline": 800}, now)
        sm._tick()
        assert not sm.gesturing and not sm.play_gesture("peek")
        now += 96
        assert sm.focus.pause(now)
        sm._tick()
        assert not sm.gesturing and not sm.play_gesture("sniff")
        sm.focus.cancel()
        sm.note_interaction()
        sm._tick()
        assert not sm.gesturing
        now += 26
        sm._tick()
        assert sm.gesturing
        now += 50
        sm._tick()
        assert not sm.gesturing
        now += 45
        sm._tick()
        assert sm.current == "dozy"  # 自动播放不推迟打盹
        print("通过：专注与暂停抑制、交互冷却、低频自动、按时打盹")
        sm.on_event("click")
        assert sm.play_gesture("peek")
        sm.on_event("drag_start")
        assert sm.current == "drag" and not sm.gesturing and not sm.play_gesture("peek")
        sm.on_event("drag_end")
        assert sm.play_gesture("sniff")
        assert sm.force("pet", 1.65) and not sm.gesturing and not sm.play_gesture("peek")
        assert sm.force("idle") and sm.play_gesture("stretch")
        sm.note_interaction()
        assert not sm.gesturing
        incomplete = StateMachine(pack, {**frames, "rise": []})
        assert "peek" not in incomplete.gestures
        legacy = StateMachine(load_pack(ROOT / "pets/yuanyuan"), frames)
        assert not legacy.gestures and not legacy.play_gesture("stretch")
        pet.hide()
        print("通过：拖放、摸头、菜单中断、缺帧和旧皮肤兼容")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        os.environ["YUANYUAN_PROFILE"] = folder
        main()
