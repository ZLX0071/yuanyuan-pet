"""Exercise the companion diary with a temporary profile and simulated days."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QSystemTrayIcon


def exercise():
    from yuanyuan import app
    from yuanyuan.engine.companion import CompanionPanel
    from yuanyuan.engine.bubble import Bubble
    from yuanyuan.engine.corner import Layout
    from datetime import date, timedelta
    from yuanyuan.engine.journal_dialog import JournalDialog
    from yuanyuan.life.journal import Journal, KEY
    import time

    def drive():
        qt = QApplication.instance()
        panel = next(w for w in qt.topLevelWidgets() if isinstance(w, CompanionPanel))
        bubble = next(w for w in qt.topLevelWidgets() if isinstance(w, Bubble))
        pet = panel.window
        sm, home, life = pet.sm, pet.corner, panel.life
        visits = home.visits
        visits.quiet = lambda: False
        sm._decision_timer.stop()
        pet._anim_timer.stop()
        pet.restore_position(qt.primaryScreen())
        sm.force("idle")
        now = time.monotonic()
        layout = Layout(mode="pin", positions={"toy": (.82, .9)})
        home.commit(layout)
        life.hunger, life.hydration = 80, 80
        life.mood, life.intimacy = 74, 48
        assert life.bond == "亲密伙伴" and life.visit_delay == 1500

        def grab(widget, name):
            if len(sys.argv) > 1:
                assert widget.grab().save(str(Path(sys.argv[1]) / (name+".png")))

        def day(n):
            return (date.today()-timedelta(days=n)).isoformat()

        save = life.save
        pet.actions["panel"]()
        QTest.qWait(60)
        panel.buttons["journal"].click()
        QTest.qWait(60)
        dlg = next(w for w in qt.topLevelWidgets() if isinstance(w, JournalDialog))
        assert dlg.isVisible() and not dlg.cards and not dlg.clear.isEnabled()
        grab(dlg, "empty")
        save.set(KEY, {"enabled": False, "pins": {day(120): "close"}})
        life.journal = Journal(save)
        dlg.filters["纪念册"].click()
        assert dlg.clear.isEnabled() and list(dlg.cards) == [day(120)]
        dlg.pin_buttons[day(120)].click()
        assert "无法恢复" in dlg.question.text()
        dlg.remove.click()
        assert not Journal(save).pins and not dlg.cards and not dlg.clear.isEnabled()
        assert not dlg.week_buttons
        save.set(KEY, {"days": {day(89): {"drink": 1}, day(83): {"pet": 2}, day(82): {"shake": 3}}})
        life.journal = Journal(save)
        dlg.check_new()
        dlg.resize(396, 470)
        QTest.qWait(50)
        assert dlg.scroll.horizontalScrollBar().maximum() == 0
        assert not any(tile.isEnabled() for tile in dlg.week_buttons.values())
        def lines(widget):
            return " ".join(item.text() for item in widget.findChildren(QLabel))
        assert "明天到期" in lines(dlg.cards[day(89)])
        assert "7 天后到期" in lines(dlg.cards[day(83)])
        assert "到期" not in lines(dlg.cards[day(82)])
        dlg.scroll.verticalScrollBar().setValue(dlg.scroll.verticalScrollBar().maximum())
        grab(dlg, "expiry")
        dlg.pin_buttons[day(89)].click()
        assert "珍藏仍保留" in lines(dlg.cards[day(89)])
        dlg.pin_buttons[day(89)].click()
        assert "原日记仍在" in dlg.question.text()
        QTest.keyClick(dlg, Qt.Key.Key_Escape)
        assert not dlg.confirm.isVisible() and Journal(save).pins
        # 新互动发生在两次轮询间。拒绝把旧卡片的点击套用到新场景。
        life.journal = life.journal.record("pet")
        dlg.pin_buttons[day(83)].click()
        assert "有变化" in dlg.message.text() and day(83) not in Journal(save).pins
        life.journal = life.journal.record("stroke")
        dlg.clear.click()
        assert "有变化" in dlg.message.text() and not dlg.confirm.isVisible()
        assert Journal(save).pins
        dlg.resize(564, 703)
        dlg.filters["全部"].click()
        seed = {day(0): {"shake": 2, "feed": 1}, day(1): {"play_ball": 2, "drink": 1},
                day(2): {"shake": 3, "focus_done": 1}, day(3): {"pet": 2},
                day(4): {"water_refill": 1}, day(5): {"focus_done": 2}}
        save.set(KEY, {"enabled": True, "days": seed, "replies": {day(1): 1}})
        life.journal = Journal(save)
        dlg.check_new()
        QTest.qWait(60)
        assert list(dlg.cards) == list(seed) and life.journal.preference == "shake"
        assert dlg.scroll.verticalScrollBar().maximum() > 0
        grab(dlg, "diary")
        with patch.object(save, "set", side_effect=OSError("disk")):
            dlg.pin_buttons[day(2)].click()
            assert not life.journal.pins and "未保存" in dlg.message.text()
        dlg.pin_buttons[day(1)].click()
        assert Journal(save).pins == {day(1): "fetch"}
        dlg.filters["纪念册"].click()
        QTest.qWait(60)
        assert next(iter(dlg.cards)) == day(1) and "珍藏 1/" in dlg.name.text()
        grab(dlg, "album")
        assert len(dlg.week_buttons) == 7 and not dlg.week_buttons[day(6)].isEnabled()
        assert "握手 5 次" in lines(dlg.scroll.widget())
        assert "长期珍藏" in lines(dlg.scroll.widget()) and "自动精选" in lines(dlg.scroll.widget())
        saved = save.get(KEY)
        dlg.resize(396, 470)
        QTest.qWait(50)
        assert dlg.scroll.horizontalScrollBar().maximum() == 0
        assert all(tile.width() >= 34 for tile in dlg.week_buttons.values())
        grab(dlg, "week")
        QTest.mouseClick(dlg.week_buttons[day(5)], Qt.MouseButton.LeftButton)
        QTest.qWait(50)
        assert dlg.filter == "全部" and dlg.filters["全部"].isChecked()
        selected = dlg.cards[day(5)].parentWidget()
        assert selected.visibleRegion().boundingRect().height() > 30
        assert save.get(KEY) == saved
        grab(dlg, "week-day")
        dlg.filters["纪念册"].click()
        dlg.resize(564, 703)
        print("通过：窄窗七天回顾、空缺日期、点按翻页、到期提示、珍藏分组与过时卡片保护")
        dlg.pin_buttons[day(1)].click()
        dlg.cancel.click()
        assert Journal(save).pins
        dlg.pin_buttons[day(1)].click()
        dlg.remove.click()
        assert not Journal(save).pins and day(1) in life.journal.days
        dlg.toggle.click()
        assert not dlg.pin_buttons and not life.journal.enabled and not dlg.week_buttons
        dlg.toggle.click()
        print("通过：纪念册珍藏、取消、移除、暂停和写入失败")
        dlg.filters["照料"].click()
        assert list(dlg.cards) == [day(0), day(1), day(4)]
        dlg.filters["专注"].click()
        assert list(dlg.cards) == [day(2), day(5)]
        dlg.cards[day(2)].click()
        assert dlg.confirm.isVisible() and "整篇" in dlg.question.text()
        QTest.keyClick(dlg, Qt.Key.Key_Escape)
        assert not dlg.confirm.isVisible() and dlg.isVisible()
        dlg.filters["互动"].click()
        dlg.resize(410, 500)
        dlg.details.click()
        QTest.qWait(70)
        grab(dlg, "small")
        dlg.reject()
        pet.actions["panel"]()
        QTest.qWait(60)
        grab(panel, "panel")
        panel.hide()
        bubble.hide()
        print("通过：窗口入口、空白日记、分类、跨日偏好、删除取消")
        with patch("time.monotonic", lambda: now):
            visits.observe(0, now)
            sm.force("idle")
            sm._last_interaction = now-2200
            sm._last_auto = now-9
            for _ in range(1300):
                now += 1/30
                sm._tick()
                pet._tick()
                if visits.line:
                    break
            assert visits.offer == "paw" and sm._gesture == "thanks", (visits.offer, sm.current)
            grab(pet, "paw")
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
            assert not visits.offer and life.intimacy == 50
            assert Journal(save).days[day(0)]["shake"] == 3
            assert Journal(save).replies[day(0)] == 1
        print("通过：养成后主动递爪、回应、亲密度与日记同步")
        tray = qt.findChild(QSystemTrayIcon)
        daily = next(a.menu() for a in tray.contextMenu().actions() if a.text() == "衣橱与生活")
        next(a for a in daily.actions() if a.text() == "陪伴日记…").trigger()
        assert dlg.isVisible()
        before = life.as_dict()
        with patch.object(save, "set_many", side_effect=OSError("readonly")):
            dlg.toggle.click()
            assert life.journal.enabled and dlg.message.isVisible()
            try:
                life.do("feed")
            except OSError:
                pass
            else:
                raise AssertionError("missing save error")
            assert life.as_dict() == before and life.journal.days == Journal(save).days
            dlg.clear.click()
            dlg.remove.click()
            assert "保留" in dlg.message.text() and life.journal.days
        dlg.cancel.click()
        dlg.toggle.click()
        assert not Journal(save).enabled and not life.journal.preference
        life.stroke()
        assert "stroke" not in Journal(save).days[day(0)]
        dlg.toggle.click()
        assert life.journal.preference == "shake"
        dlg.clear.click()
        life.stroke()
        dlg.remove.click()
        assert "重新确认" in dlg.message.text() and not dlg.confirm.isVisible()
        dlg.check_new()
        assert Journal(save).days[day(0)]["stroke"] == 1
        dlg.cards[day(2)].click()
        dlg.remove.click()
        assert day(2) not in Journal(save).days and not life.journal.preference
        dlg.clear.click()
        dlg.remove.click()
        assert not Journal(save).days and not life.journal.replies and not dlg.cards
        assert life.as_dict() == before
        life.do("focus_done")
        life.stock["water"] = False
        assert life.refill("water") and not life.refill("water")
        assert Journal(save).days[day(0)] == {"focus_done": 1, "water_refill": 1}
        print("通过：托盘、只读回滚、暂停、轻抚、单日删除与清空")
        from yuanyuan.engine.motion import greeting, CLIPS
        dlg.filters["全部"].click()
        dlg.resize(555, 684)
        for kind, expected in (("pet", "pet"), ("play_ball", "excited"), ("shake", "shake")):
            save.set(KEY, {"days": {day(i): {kind: 1} for i in range(12)}})
            life.journal = Journal(save)
            dlg.check_new()
            QTest.qWait(45)
            assert sm.manner.established and sm.manner.style == kind
            preferred = {"pet": "nuzzle", "play_ball": "stretch", "shake": "wave"}[kind]
            pool = sm._idle_choices()
            assert pool.count(preferred) > 1 and set(pool) == set(sm._spontaneous)
            steps = greeting(sm.manner, sm.pixmaps)
            assert sum(ms for _, _, ms in steps) == 3600
            assert steps[9][0] == expected
            before_preview = life.journal.data
            dlg.preview.click()
            QTest.qWait(55)
            assert dlg.preview_timer.isActive() and not dlg.portrait.pixmap().isNull()
            dlg.preview.click()
            assert not dlg.preview_timer.isActive() and life.journal.data == before_preview
            grab(dlg, "style-" + kind)
            sm.force("idle")
            assert sm.play_gesture("greet")
            midpoint = (sum(s[2] for s in steps[:9]) + steps[9][2]/2) / 1000
            assert sm._gesture_frame(sm._frame_t0+midpoint).cacheKey() == sm.pixmaps[expected][steps[9][1]].cacheKey()
            dlg.preview.click()
            dlg.toggle.click()
            assert not dlg.preview_timer.isActive() and dlg.preview is None
            assert not sm.manner.style and greeting(sm.manner, sm.pixmaps) == CLIPS["greet"]
            sm.note_interaction()
            dlg.toggle.click()
            assert sm.manner.style == kind
            sm.subtle_motion = False
            dlg.check_new()
            assert not sm.manner.style and dlg.preview is None
            assert sm._idle_choices() == sm._spontaneous
            sm.subtle_motion = True
            dlg.check_new()
        dlg.resize(410, 500)
        QTest.qWait(50)
        grab(dlg, "style-small")
        dlg.clear.click()
        dlg.remove.click()
        assert not sm.manner.style
        dlg.reject()
        print("通过：个性招呼、独立预览、关闭细微动作、暂停即时复位与清除")
        qt.aboutToQuit.emit()
        return 0

    with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
            patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
        assert app.main(["--smoke", "60"]) == 0



if __name__ == "__main__":
    # Windows keeps Qt's single-instance lock open until the application process exits.
    if os.environ.get("YY_DIARY_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        exercise()
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, **{EDITION.env("PROFILE"): folder}, YY_DIARY_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
