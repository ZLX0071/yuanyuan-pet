"""Windows x64 构建，真实启动两次后才交付。"""
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile

from desktop_checks import EDITION, OFFLINE
from build_stamp import make_hook
from check_crash import check_crash

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
PACKS = EDITION.packs


def run(*args, native=False, local=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("YUANYUAN_") and k not in ("PYTHONOPTIMIZE", "PYTHONPATH")}
    with tempfile.TemporaryDirectory() as profile:
        env.update(PYTHONUTF8="1", QT_QPA_PLATFORM="windows" if native else "offscreen")
        if local is None:
            env[EDITION.env("PROFILE")] = profile
        else:
            env["LOCALAPPDATA"] = str(local)
        print(">", *args, flush=True)
        try:
            subprocess.run(args, cwd=ROOT, env=env, timeout=300, check=True)
        except (OSError, subprocess.SubprocessError):
            if env.get("GITHUB_ACTIONS") == "true":
                # Only fixed script names and platform labels, never command lines or user data.
                stage = "Windows 原生" if native else "离屏"
                script = args[1] if len(args) > 1 and str(args[1]).startswith("scripts/check_") else None
                title = f"{stage} · {script}" if script else "Windows 打包或成品启动"
                print(f"::error title={title}失败::查看上方首个异常，修复后重跑完整验收。", flush=True)
            raise


def icon(path):
    run(PY, "scripts/mac_icon.py")
    folder = ROOT / "build/yuanyuan.iconset"
    images = [(s, (folder / f"icon_{s}x{s}.png").read_bytes()) for s in (16, 32, 128, 256)]
    offset = 6 + len(images) * 16
    with path.open("wb") as out:
        out.write(struct.pack("<HHH", 0, 1, len(images)))
        for size, data in images:
            out.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset))
            offset += len(data)
        for _, data in images:
            out.write(data)


def smoke(app, local):
    from PyQt6.QtCore import QLockFile

    profile = local / EDITION.directory
    data = profile / "data"
    marker = profile / "pets/yuanyuan-silk/自定义.txt"
    for attempt in (1, 2):
        run(app / "YuanyuanPet.exe", "--smoke", "2", native=True, local=local)
        assert not (app / "data").exists()
        logs = "".join(p.read_text(encoding="utf-8") for p in (data / "logs").glob("app-*.log"))
        assert logs.count("[smoke]") == attempt and "Traceback" not in logs, logs[-2000:]
        panel = data / "smoke/panel.png"
        assert panel.stat().st_size > 1000
        panel.unlink()
        db = data / "pet-缘缘.db"
        assert db.exists(), list(data.iterdir())
        conn = sqlite3.connect(db)
        try:
            if attempt == 1:
                marker.write_bytes(b"ok")
                conn.execute("INSERT INTO kv VALUES ('test_restart','1')")
                conn.commit()
            else:
                assert marker.read_bytes() == b"ok"
                assert conn.execute("SELECT value FROM kv WHERE key='test_restart'").fetchone() == ("1",)
        finally:
            conn.close()
    # 模拟已运行的桌宠，检查无控制台 EXE 遇到同一存档锁时能交接召回请求。
    lock = QLockFile(str(data / "yuanyuan.lock"))
    assert lock.tryLock(200)
    try:
        run(app / "YuanyuanPet.exe", native=True, local=local)
        marker = data / f".recall-{os.getpid()}"
        assert marker.is_file() and marker.stat().st_size == 0
        assert not panel.exists()
        print("✓ EXE 重复启动向持锁实例请求召回")
    finally:
        lock.unlock()


def main():
    if sys.platform != "win32" or struct.calcsize("P") != 8 or not __debug__:
        raise SystemExit("需要 Windows 64 位 Python，且不可关闭断言")
    # The repository includes personal packs. Only freeze the isolated
    # community snapshot. Its build script has no staging entry point.
    producer = ROOT / "scripts/prepare_community.py"
    if producer.is_file():
        import hashlib
        import json
        dest = ROOT / "dist/YuanyuanPet"
        if dest.exists():
            raise SystemExit("请先移走已有 Windows 成品，以免覆盖")
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            snap = Path(tmp) / "rc"
            subprocess.run([PY, str(producer), str(snap)], cwd=ROOT, check=True)
            subprocess.run([PY, "scripts/build_windows.py"], cwd=snap, check=True)
            app = snap / "dist/YuanyuanPet"
            pets = app / "_internal/pets"
            actual = {p.relative_to(pets).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in pets.rglob("*") if p.is_file()}
            if actual != json.loads((snap / "artwork.json").read_text(encoding="utf8")):
                raise RuntimeError("成品素材与社区版清单不一致")
            print("RC2 verified community artwork", len(actual), flush=True)
            shutil.copyfile(snap / "artwork.json", app / "artwork.json")
            dest.parent.mkdir(exist_ok=True)
            shutil.move(app, dest)
        return
    if EDITION.kind != "community":
        raise SystemExit("仅允许打包社区快照")
    run(PY, "scripts/release_readiness.py", "--strict")
    for check in OFFLINE:
        run(PY, f"scripts/check_{check}.py")
    for check in ("conversation", "fetch_game", "memory", "pace", "portrait", "rhythm", "panel", "checkin", "context", "looks", "workshop", "chat_actions", "shared_chat", "diary", "visits", "care", "dining", "corner", "fitting", "wardrobe", "gestures", "storage", "notes", "official_calendar", "platform"):
        run(PY, f"scripts/check_{check}.py", native=True)
    freeze(ROOT / "dist/YuanyuanPet")


def freeze(dest):
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
        work = Path(tmp)
        badge = work / "pet.ico"
        icon(badge)
        options = ["--runtime-hook", make_hook(ROOT, work)]
        for name in PACKS:
            options.extend(["--add-data", f"{ROOT / 'pets' / name}{os.pathsep}pets/{name}"])
        for module in ("pynput.keyboard._win32", "pynput.mouse._win32", "pynput._util.win32"):
            options.extend(["--hidden-import", module])
        run(PY, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir",
            "--name", "YuanyuanPet", "--icon", badge, "--paths", ROOT / "src",
            "--distpath", work / "dist", "--specpath", work, "--workpath", work / "work",
            "--exclude-module", "tkinter", "--exclude-module", "PyQt6.QtTest", *options, ROOT / "main.py")
        app = work / "dist/YuanyuanPet"
        smoke(app, work / "本机 存档")
        check_crash(app / "YuanyuanPet.exe")
        if dest.exists():
            dest = dest.parent / work.name / dest.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(app, dest)
        print("验收通过", dest)


if __name__ == "__main__":
    main()
