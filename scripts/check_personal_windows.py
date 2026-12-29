"""Test a Windows portable personal build with synthetic data only."""
from contextlib import closing
import hashlib
from pathlib import Path
import shutil
import sqlite3
import struct
import sys
import tempfile

from build_windows import EDITION, PY, ROOT, freeze, run


def main():
    if (sys.platform != "win32" or struct.calcsize("P") != 8
            or EDITION.kind != "personal" or not __debug__):
        raise SystemExit("需要 Windows x64 个人版和启用的断言")
    for test in ("conversation", "looks", "wardrobe", "storage", "companion", "platform"):
        run(PY, f"scripts/check_{test}.py", native=True)
    dest = ROOT / "dist/PersonalRuntime"
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        app = Path(folder) / "缘缘 个人版"
        freeze(app)
        data = app / "data"
        data.mkdir()
        db = data / "pet-缘缘.db"
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT)")
            conn.execute("INSERT INTO kv VALUES ('first_day', ?)", ('"2026-01-01"',))
        local = Path(folder) / "测试账户"
        for attempt in (1, 2):
            run(app / "YuanyuanPet.exe", "--smoke", "2", native=True, local=local)
            assert not (local / EDITION.directory / "data").exists()
            with closing(sqlite3.connect(db)) as conn:
                assert conn.execute("PRAGMA quick_check").fetchone() == ("ok",)
                rows = dict(conn.execute("SELECT key,value FROM kv"))
                assert rows["first_day"] == '"2026-01-01"' and rows["session_open"] == "false"
            logs = "".join(p.read_text(encoding="utf8") for p in (data / "logs").glob("app-*.log"))
            assert logs.count("[smoke]") == attempt and "Traceback" not in logs
            image = Path("pets/yuanyuan-silk/sprites/idle/00.png")
            assert (app / image).read_bytes() == (ROOT / image).read_bytes()
        print("Windows x64 个人版中文路径、便携存档、原始形象和两次启动通过")
        # Only return the runtime. Reassemble artwork locally after hash verification.
        import json
        pets = app / "_internal/pets"
        hashes = {p.relative_to(pets).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in pets.rglob("*") if p.is_file()}
        dest.mkdir(parents=True)
        shutil.copy2(app / "YuanyuanPet.exe", dest)
        shutil.copytree(app / "_internal", dest / "_internal", ignore=shutil.ignore_patterns("pets"))
        (dest / "artwork.json").write_text(json.dumps(hashes), encoding="utf8")


if __name__ == "__main__":
    main()
