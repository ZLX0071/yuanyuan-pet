"""Real sheet, local-only replay, clock rollover, version and failure paths."""
import datetime as dt
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon
from yuanyuan import edition
from yuanyuan.life import journal, pace
from yuanyuan.life.stats import Evolution
from yuanyuan.life.save import Save
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.companion import CompanionPanel
from yuanyuan.engine.pace_dialog import PaceDialog


from yuanyuan.app import night_available

for hour in range(24):
    assert not night_available(hour, 29.99, False)
    assert not night_available(hour, 300, True)
    assert night_available(hour, 30, False) == (hour < 5)


def rollover(folder):
    class Day(dt.date):
        stamp = dt.date(2028, 2, 28)

        @classmethod
        def today(cls):
            return cls.stamp

    db = Save(folder / "roll.db")
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    with patch.object(dt, "date", Day):
        life = Evolution(pack, db)
        assert life.streak == 1
        Day.stamp += dt.timedelta(days=1)
        with patch.object(db, "set_many", side_effect=sqlite3.OperationalError):
            try:
                life.save_stats()
            except sqlite3.Error:
                pass
            assert life.streak == 1
        life.save_stats()
        life.save_stats()
        assert life.streak == db.get("streak") == 2
        assert db.get("last_active_date") == "2028-02-29"
        Day.stamp -= dt.timedelta(days=1)
        life.save_stats()
        assert life.streak == 2
        Day.stamp += dt.timedelta(days=2)
        life = Evolution(pack, db)
        assert life.streak == 3
        Day.stamp += dt.timedelta(days=3)
        life.save_stats()
        assert life.streak == 1
    db.close()
    print("通过：跨午夜、闰日、写失败重试、回拨一天、重启和间隔多天")


def release():
    notices = []
    check = edition.ReleaseCheck("2.0.1", lambda *msg: notices.append(msg))
    for tag, expected in (("v2.0.1", "暂无"), ("v2.1", "已发布"), ("bad", "无法"), (None, "无法")):
        with patch.object(edition, "latest_release", return_value=tag,
                          side_effect=OSError("private") if tag is None else None) as fetch:
            check.start()
            check.start()
            for _ in range(100):
                if not check.busy:
                    break
                QTest.qWait(10)
            assert not check.busy and fetch.call_count == 1
            assert expected in notices[-1][1] and "private" not in notices[-1][1]
    with patch.object(sys, "platform", "darwin"), patch.object(sys, "frozen", True, create=True), \
            patch.object(edition.psutil, "Process") as process:
        process.return_value.exe.return_value = "/old/MacOS/YuanyuanPet"
        assert edition.other_copy(1)
        process.return_value.exe.return_value = sys.executable
        assert not edition.other_copy(1)
    print("通过：不同入口、相同版本、较高版本、异常响应、断网和重复点击")


def drive():
    release()
    qt = QApplication.instance()
    panel = next(w for w in qt.topLevelWidgets() if isinstance(w, CompanionPanel))
    life, pet = panel.life, panel.window
    pet.sm._decision_timer.stop()
    pet._anim_timer.stop()
    visits = pet.corner.visits
    save = life.save
    # Keep the automatic midnight greeting from occupying the test bubble.
    save.set(f"late_night_{dt.date.today().isoformat()}", True)
    now = time.monotonic()
    assert pace.read_pace({pace.KEY: []}) == "normal"
    yesterday = dt.date.today() - dt.timedelta(days=1)
    with patch.object(journal, "_today", return_value=yesterday):
        life.journal = life.journal.record("shake")
        save.set(journal.KEY, life.journal.data)
    assert pace.encore(life.journal)[0] == "shake"
    panel.present()
    panel.more.setChecked(True)
    panel.setFixedWidth(320)
    QTest.qWait(40)
    for b in panel.buttons.values():
        if b.isVisible():
            assert b.width() >= b.fontMetrics().horizontalAdvance(b.text()), b.text()
    panel.hide()

    def sheet(d):
        d.show()
        d.resize(360, d.height())
        QTest.qWait(60)
        for b in (*d.buttons.values(), *d.times.values()):
            assert b.width() >= b.fontMetrics().horizontalAdvance(b.text())
        assert d.again
        d.buttons["light"].click()
        assert visits.pace == pace.read_pace(save) == "light"
        with patch.object(save, "set", side_effect=sqlite3.OperationalError):
            d.buttons["gesture"].click()
            assert "未能" in d.note.text() and d.buttons["light"].isChecked()
        d.buttons["gesture"].click()
        assert visits.pace == pace.read_pace(save) == "gesture"
        if len(sys.argv) > 1:
            assert d.grab().save(str(Path(sys.argv[1]) / "pace.png"))
        d.times[60].click()

    with patch.object(PaceDialog, "exec", sheet):
        pet.actions["pace"]()
    assert pet.actions["is_quiet"]() and pet.sm.quiet_company.manual_until >= now + 3600
    pet.actions["quiet"](False)
    assert not pet.actions["is_quiet"]()
    assert not pet.corner.can_ask()
    visits.quiet = lambda: False
    visits.here = True
    pet.sm.force("idle")
    assert visits.allowed() and not visits.choose(6000)
    with patch.object(visits, "checkin") as checkin, patch.object(visits, "say") as say:
        visits.arrive("welcome")
        assert visits.offer == "welcome"
        visits.tick()
        assert not visits.offer and not say.called and not checkin.called and pet.sm._gesture == "wave"
    visits.pace = "normal"
    for i in (1, 2):
        visits.offer, visits.line, visits.expires = "paw", "test", 0
        visits.tick()
        assert visits.unanswered == i
    assert visits.next_invite >= now + 7200

    def replay(d):
        d.show()
        d.again.click()
        assert d.result() == 1

    with patch.object(PaceDialog, "exec", replay):
        pet.actions["pace"]()
    assert life.journal.days[dt.date.today().isoformat()]["shake"] == 1
    life.journal.set_enabled(False)
    assert not pace.encore(life.journal)[0]

    def escape(d):
        d.show()
        assert not d.again
        QTest.keyClick(d, Qt.Key.Key_Escape)
        assert not d.isVisible()

    with patch.object(PaceDialog, "exec", escape):
        pet.actions["pace"]()
    assert not save.get("chat_history")
    print("通过：窄窗、昨日重玩、暂停、Esc、只读回退、安静时长、挥爪不消耗回访、未回应退让")
    qt.aboutToQuit.emit()
    return 0


if __name__ == "__main__":
    # On Windows Qt holds the lock until process exit. The parent owns cleanup.
    if os.environ.get("YY_PACE_CHILD") == "1" and os.environ.get(EDITION.env("PROFILE")):
        tmp = os.environ[EDITION.env("PROFILE")]
        from yuanyuan import app
        rollover(Path(tmp))
        with patch.object(QApplication, "exec", staticmethod(drive)), patch.object(QSystemTrayIcon, "showMessage"), \
                patch.object(app.ForegroundPoller, "is_fullscreen", return_value=False):
            assert app.main(["--smoke", "60", "--fast-life", "0"]) == 0
    else:
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, **{EDITION.env("PROFILE"): folder}, YY_PACE_CHILD="1")
            subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env,
                           check=True, timeout=45)
            logs = list((Path(folder) / "data/logs").glob("*.log"))
            assert logs and all("Traceback" not in p.read_text(encoding="utf-8") for p in logs)
