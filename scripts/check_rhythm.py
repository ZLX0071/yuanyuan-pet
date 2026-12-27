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


def check_body(frames):
    from PyQt6.QtGui import QImage, QPainter
    from yuanyuan.engine.body_motion import chase_progress, paint_body

    distances = [chase_progress(.31 + i*1.38/100) for i in range(101)]
    steps = [b-a for a, b in zip(distances, distances[1:])]
    assert distances[0] == 0 and distances[-1] == 1 and min(steps) > 0
    assert max(steps[0], steps[-1]) < max(steps)/40
    for pose in ("walk", "run", "shake", "play", "bow"):
        for original in frames["excited" if pose == "bow" else pose][:1 if pose == "bow" else None]:
            def draw(phase):
                img = QImage(original.size(), QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(0)
                p = QPainter(img)
                p.translate(img.width()/2, img.height())
                try:
                    if phase is None:
                        from PyQt6.QtCore import QPointF
                        p.drawPixmap(QPointF(-img.width()/2, -img.height()), original)
                    else:
                        assert paint_body(p, original, pose, phase)
                finally:
                    p.end()
                return img
            a, b, ref = draw(.15), draw(.65), draw(None)
            band = (0, a.height()-12, a.width(), 12)
            assert a.copy(*band) == ref.copy(*band) == b.copy(*band), pose
            if original is frames["excited" if pose == "bow" else pose][0]:
                assert a != b, pose
    print("通过：追球平缓起停、五种身体反馈、接地带与原画一致", flush=True)


def main():
    app = QApplication.instance()
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    frames = {key: [QPixmap(str(p)).scaledToWidth(115) for p in st.frame_paths]
              for key, st in pack.states.items()}
    check_body(frames)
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
        pet.place_on(app.primaryScreen())
        pet.show()
        pet._anim_timer.stop()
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
        # Keep only the pose, never retain the native painter past paintEvent.
        calls = []

        def trace(painter, pm, state, index, *args, **kwargs):
            calls.append((state, index))
            return paint_portrait(painter, pm, state, index, *args, **kwargs)

        with patch("yuanyuan.engine.pet_window.paint_portrait", trace):
            pet.grab()
            assert not calls
            sm.subtle_motion = True
            pet.grab()
            assert calls[-1] == ("sleep", 0)
            calls.clear()
            sm.force("walk")
            pet.grab()
            assert not calls
        from PyQt6.QtCore import QPoint, Qt
        from PyQt6.QtTest import QTest
        pet.actions["head_pat"] = lambda: sm.force("pet", 1.65)
        for x, sign in ((38, -1), (81, 1)):
            sm.force("idle")
            pet.gait.route.clear()
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(x, 30))
            assert sm.current == "pet" and pet._lean(now) == 0
            now += .29
            assert pet._lean(now)*sign > .5
            pet.grab()
            assert pet._lean(now + 1) == 0
            sm.force("shake")
            assert pet._lean(now) == 0
        pet.hide()
        pet.deleteLater()
        sm.deleteLater()
        from PyQt6.QtCore import QEvent
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    print("通过：60 轮自然停顿、原帧顺序、开关回退、睡眠绘制和起步隔离", flush=True)


if __name__ == "__main__":
    import faulthandler
    import gc
    faulthandler.enable()
    application = QApplication([])
    main()
    gc.collect()
