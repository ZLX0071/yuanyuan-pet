"""Regression on the desktop paint path and motion opt-out with real silk poses."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.animator import StateMachine
from yuanyuan.engine.motion import idle_timing
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.engine.portrait import paint_portrait


def main():
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    frames = {key: [QPixmap(str(p)).scaledToWidth(115) for p in st.frame_paths]
              for key, st in pack.states.items()}
    base = pack.states["idle"].timeline
    timings = [idle_timing(base, i) for i in range(60)]
    assert timings[0] == base
    assert len({tuple(t for _, t in steps) for steps in timings}) == 60
    for cycle, steps in enumerate(timings):
        assert steps == idle_timing(base, cycle)
        assert sum(ms for _, ms in steps) == 14720
        assert all(ms > 0 for _, ms in steps)
        assert [(i, t) for i, t in steps if i] == [(i, t) for i, t in base if i]
    now = 0.
    with patch("time.monotonic", lambda: now):
        sm = StateMachine(pack, frames)
        sm._decision_timer.stop()
        pet = PetWindow(pack, sm)
        pet._anim_timer.stop()
        pet.place_on(app.primaryScreen())
        pet.show()
        sm.force("idle")
        for cycle, steps in enumerate(timings):
            ms = cycle * 14720
            for idx, duration in steps:
                now = (ms+duration/2)/1000
                assert sm.current_pixmap().cacheKey() == frames["idle"][idx].cacheKey()
                ms += duration
        sm.subtle_motion = False
        now = 14720/1000 + 2.5
        assert sm.current_pixmap().cacheKey() == frames["idle"][2].cacheKey()
        now = 2500.
        sm.force("sleep")
        pet.gait.route.clear()
        with patch("yuanyuan.engine.pet_window.paint_portrait", wraps=paint_portrait) as draw:
            pet.grab()
            assert not draw.called
            sm.subtle_motion = True
            pet.grab()
            assert draw.call_args.args[2:4] == ("sleep", 0)
            draw.reset_mock()
            sm.force("walk")
            pet.grab()
            assert not draw.called
        pet.hide()
    print("通过：60 轮自然停顿、原帧顺序、开关回退、睡眠绘制和起步隔离")


if __name__ == "__main__":
    main()
