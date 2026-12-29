"""隔离验证奶油卷毛缘缘的原帧小动作、时序与中断优先级。"""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION

from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent, QPixmap
from PyQt6.QtWidgets import QApplication

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.animator import GESTURES, StateMachine
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.sense.focus import FocusTimer


def main():
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    def load_frames(source):
        return {name: [QPixmap(str(path)).scaledToWidth(135) for path in state.frame_paths]
                for name, state in source.states.items()}

    frames = load_frames(pack)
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
        examples = {
            "comfort": ("settle", 4), "greet": ("shake", 0), "celebrate": ("excited", 3),
            "stretch": ("excited", 0), "sniff": ("pet", 3), "peek": ("rise", 3),
            "thanks": ("idle", 5), "savor": ("pet", 3),
            "wave": ("shake", 0), "nap": ("settle", 4), "nuzzle": ("pet", 5),
        }
        assert examples.keys() == GESTURES.keys()
        for key, (pose, index) in examples.items():
            start = now
            assert sm.play_gesture(key) and not sm.play_gesture(key)
            seen = set()
            scenes = {"comfort": ("quiet", 4.8), "greet": ("curious", 3.6), "celebrate": ("joy", 4.)}
            expression, duration = scenes.get(key, ("", 2.9))
            assert sm.expression == expression
            for i in range(int(duration * 16) + 2):
                now = start + i / 16
                sm._tick()
                if key in scenes:
                    assert sm.expression == (expression if i/16 < duration else "")
                pm, facing = pet.gait.sample(now, 1)
                assert facing == 1 and sm.current == "idle"
                assert not pm.isNull()
                seen.add(pm.cacheKey())
                if pm.cacheKey() == frames[pose][index].cacheKey():
                    assert not pet.grab().isNull()
            assert len(seen) >= 5 and frames[pose][index].cacheKey() in seen
            assert pet.pos() == origin and not sm.gesturing
            assert sm.current_pixmap().cacheKey() == frames["idle"][0].cacheKey()
        print("通过：十一段点播、关键帧缓存、原地播放、恢复坐姿、拒绝重复点播")
        assert sm.play_gesture("comfort")
        sm.focus.restore({"deadline": 800}, now)
        sm._tick()
        assert not sm.gesturing and not sm.expression and not sm.play_gesture("peek")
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
        assert sm.gesturing and not sm.expression
        now += 50
        sm._tick()
        assert not sm.gesturing
        now += 45
        sm._tick()
        assert sm.current == "dozy"  # 自动播放不推迟打盹
        print("通过：专注与暂停抑制、交互冷却、低频自动、按时打盹")
        sm.on_event("click")
        assert sm.play_gesture("celebrate")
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
        old_pack = load_pack(ROOT / ("pets/demo-blob" if EDITION.community else "pets/yuanyuan"))
        legacy = StateMachine(old_pack, load_frames(old_pack))
        old_pet = PetWindow(old_pack, legacy)
        old_pet.show()
        assert not old_pet.grab().isNull() and not old_pet.toolTip()
        assert not legacy.gestures and not legacy.play_gesture("comfort") and not legacy.expression
        old_pet.hide()
        assert "nuzzle" not in StateMachine(pack, {**frames, "pet": frames["pet"][:4]}).gestures
        pet.restore_position(app.primaryScreen())
        origin = pet.pos()
        none, left = Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton

        def pointer(x, y=.34, kind=QEvent.Type.MouseMove, buttons=none):
            nonlocal now
            now += .12
            local = QPointF(pet.width() * x, pet.height() * y)
            event = QMouseEvent(kind, local, pet.mapToGlobal(local),
                                none if kind == QEvent.Type.MouseMove else left,
                                buttons, Qt.KeyboardModifier.NoModifier)
            app.sendEvent(pet, event)

        def stroke(y=.34):
            for x in (.36, .50, .64, .50, .36):
                pointer(x, y)

        stroke(.74)
        assert not sm.gesturing and not pet.toolTip()
        pointer(.36)
        pointer(.64)
        assert pet.toolTip() and not sm.gesturing
        now += 2
        pointer(.36)
        pointer(.64)
        app.sendEvent(pet, QEvent(QEvent.Type.Leave))
        pointer(.36)
        assert not sm.gesturing
        sm.focus.restore({"deadline": now + 100}, now)
        stroke()
        assert not sm.gesturing and not pet.toolTip()
        assert sm.focus.pause(now)
        stroke()
        assert not sm.gesturing
        sm.focus.cancel()
        stroke()
        assert sm.gesturing and pet._touch_time == now and pet.pos() == origin
        assert pet.gait.sample(now, 1)[0].cacheKey() == frames["pet"][4].cacheKey()
        assert not pet.grab().isNull()
        now += 2.2
        sm._tick()
        stroke()
        assert not sm.gesturing
        now += 3
        stroke()
        assert sm.gesturing
        pointer(.36, kind=QEvent.Type.MouseButtonPress, buttons=left)
        pointer(.64, buttons=left)
        assert sm.current == "drag" and not sm.gesturing and pet.pos() != origin
        pointer(.64, kind=QEvent.Type.MouseButtonRelease)
        assert sm.current == "idle"
        stroke()
        assert not sm.gesturing
        print("通过：无按键往返、悬停提示与飘心、超时、离开、冷却、专注暂停及拖动优先")
        pet.hide()
        print("通过：拖放、摸头、菜单中断、缺帧和旧皮肤兼容")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        os.environ[EDITION.env("PROFILE")] = folder
        main()
