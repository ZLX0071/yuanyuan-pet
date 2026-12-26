"""面板交互、冷却边界及提示窗。默认使用离屏测试，传入 --preview 路径可保存面板。"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.companion import CARE, CompanionPanel, cooldown_text
from yuanyuan.engine.bubble import Bubble
from yuanyuan.life.stats import Evolution
from yuanyuan.sense.focus import FocusTimer


class TestSave(dict):
    set = dict.__setitem__
    set_many = dict.update


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--preview")
    preview = args.parse_args().preview
    app = QApplication([])
    pet = QWidget()
    pet.pack = load_pack(ROOT / "pets/yuanyuan")
    pet.pack.scale = .28
    pet.sm = type("State", (), {"current": "idle", "roaming": True})()
    pet.ball = QWidget()
    pet.resize(110, 90)
    pet.show()
    store = TestSave()
    life = Evolution(pet.pack, store)
    focus = FocusTimer()
    calls = []
    actions = {key: lambda k=key: calls.append(k) for key, *_ in CARE}
    panel = CompanionPanel(pet, life, actions, focus)
    actions["resize_pet"] = lambda s: setattr(pet.pack, "scale", s)
    pet.move(500, 600)
    panel.present()
    QTest.qWait(65)
    assert panel.size_buttons[.28].isChecked()
    for size in (.36, .23, .28):
        QTest.mouseClick(panel.size_buttons[size], Qt.MouseButton.LeftButton)
        assert panel.isVisible() and pet.pack.scale == size
        assert [s for s, b in panel.size_buttons.items() if b.isChecked()] == [size]
    pet.sm.current = "sleep"
    assert "呼噜" in panel.status()
    focus.start(focus.now())
    assert "专心" in panel.status()
    focus.cancel()
    pet.sm.current = "idle"
    now = time.time()
    with patch("time.time", return_value=now):
        store["last_use_bath"] = now - 1
        panel.refresh()
        if preview:
            assert panel.grab().save(preview)
        for key, *_ in CARE:
            rule = pet.pack.life_interactions[key]
            rule["cooldown_min"] = 2
            store[f"last_use_{key}"] = now - 119.1
            panel.refresh()
            button = panel.buttons[key]
            assert not button.isEnabled() and "00:01" in button.toolTip()
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            assert not calls and panel.isVisible()
            store[f"last_use_{key}"] = now - 120
            panel.refresh()
            assert button.isEnabled() and not button.toolTip()
        assert cooldown_text(43199) == "11:59:59"
    QTest.mouseClick(panel.buttons["bath"], Qt.MouseButton.LeftButton)
    QTest.qWait(25)
    assert calls == ["bath"] and not panel.isVisible()
    bubble = Bubble()
    bubble.anchor = pet
    assert bubble.windowFlags() & Qt.WindowType.WindowTransparentForInput
    for screen in app.screens():
        pet.move(screen.availableGeometry().bottomRight() - pet.rect().bottomRight())
        panel.present()
        QTest.qWait(280)
        assert panel.isVisible() and screen.availableGeometry().contains(panel.geometry())
        panel.hide()
        bubble.show_text("我在这儿。", .05)
        QTest.qWait(85)
        bubble.show_text("你来啦！", None)
        QTest.qWait(250)
        assert bubble.isVisible() and screen.availableGeometry().contains(bubble.geometry())
        assert bubble.windowOpacity() > .95
        bubble.show_text("拜拜！", .05)
        QTest.qWait(320)
        assert not bubble.isVisible()
    print("✓ 体型即调、状态提示、五项冷却倒计时与到期恢复、气泡穿透与切换、显示器边界", len(app.screens()))


if __name__ == "__main__":
    main()
