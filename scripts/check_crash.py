"""在临时目录内强制结束测试程序，再验证旧锁、事务与正常退出标记。"""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from desktop_checks import EDITION
import tempfile
import time
from contextlib import closing


def check_crash(executable):
    with tempfile.TemporaryDirectory(prefix="崩溃 恢复") as tmp:
        profile = Path(tmp)
        db = profile / "data" / "pet-缘缘.db"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("YUANYUAN_", "PYTHONPATH"))}
        env.update(**{EDITION.env("PROFILE"): tmp}, QT_QPA_PLATFORM="windows" if sys.platform == "win32" else "cocoa")
        db.parent.mkdir()
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO kv VALUES ('focus_session', ?)", ('{"remaining":300}',))
        process = subprocess.Popen([executable, "--smoke", "90"], env=env)
        try:
            deadline = time.monotonic() + 40
            while True:
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("成品未能建立会话")
                if db.exists():
                    with closing(sqlite3.connect(db)) as conn:
                        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='kv'").fetchone():
                            if conn.execute("SELECT value FROM kv WHERE key='session_open'").fetchone() == ("true",):
                                break
                time.sleep(.1)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=15)
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("SELECT value FROM kv WHERE key='session_open'").fetchone() == ("true",)
        subprocess.run([executable, "--smoke", "2"], env=env, timeout=60, check=True)
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("PRAGMA quick_check").fetchone() == ("ok",)
            assert conn.execute("SELECT value FROM kv WHERE key='session_open'").fetchone() == ("false",)
            assert conn.execute("SELECT value FROM kv WHERE key='focus_session'").fetchone() == ('{"remaining":300}',)
        if not EDITION.community:
            # Both manifests say 缘缘. Neither the paused timer nor the session flag
            # may be reset by opening the classic atlas in the same profile.
            classic = profile / "pets" / "yuanyuan"
            for _ in range(2):
                subprocess.run([executable, "--pack", str(classic), "--smoke", "1"],
                               env=env, timeout=60, check=True)
                other, = db.parent.glob("pack-*.db")
                with closing(sqlite3.connect(other)) as conn:
                    assert conn.execute("SELECT value FROM kv WHERE key='focus_session'").fetchone() != ('{"remaining":300}',)
                    assert conn.execute("SELECT value FROM kv WHERE key='session_open'").fetchone() == ("false",)
            with closing(sqlite3.connect(db)) as conn:
                assert conn.execute("SELECT value FROM kv WHERE key='focus_session'").fetchone() == ('{"remaining":300}',)
            print("✓ 同名经典图册两次启动，独立建档，原暂停计时保留")
        logs = "".join(f.read_text(encoding="utf-8") for f in (db.parent / "logs").glob("*.log"))
        assert "[存档] 已检查上次中断的会话" in logs and "[smoke]" in logs and "Traceback" not in logs
        print("✓ 成品强制中断、重启检查、暂停计时保留、正常退出")


if __name__ == "__main__":
    check_crash(Path(sys.argv[1]).resolve())
