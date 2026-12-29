"""一键隔离回归、Mac 构建、验签和启动验收。保留每轮日志，失败不覆盖交付。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Lock
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
from desktop_checks import EDITION, OFFLINE
NATIVE = ("conversation", "fetch_game", "memory", "pace", "portrait", "rhythm", "panel", "checkin", "context", "looks", "workshop", "chat_actions", "shared_chat", "diary", "visits", "care", "dining", "corner", "fitting", "wardrobe", "gestures", "storage", "notes", "official_calendar", "inbox", "recovery", "companion")


def main():
    if sys.platform != "darwin":
        raise SystemExit("请在 Mac 上运行完整验收。")
    os.chdir(ROOT)
    base = ROOT / "build" / "verification"
    base.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=base))
    print(run, flush=True)
    report = run / "RESULT.md"
    report.write_text("# Mac 隔离验收\n\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("YUANYUAN_", "PYTHONPATH", "PYTHONOPTIMIZE"))}

    report_lock = Lock()

    def log(message):
        print(message, flush=True)
        with report_lock, report.open("a", encoding="utf-8") as output:
            print(message, file=output)
            print(file=output)

    def step(name, *args, qt="offscreen", timeout=300):
        path = run / (name + ".log")
        start = time.monotonic()
        with tempfile.TemporaryDirectory() as folder, path.open("wb") as output:
            isolated = dict(env, QT_QPA_PLATFORM=qt, **{EDITION.env("PROFILE"): folder})
            try:
                subprocess.run(args, env=isolated, stdout=output, stderr=subprocess.STDOUT,
                               check=True, timeout=timeout)
            except (subprocess.SubprocessError, OSError) as exc:
                log(f"- 失败 {name} · {type(exc).__name__} · 见 {path.name}")
                return False
        if name == "启动成品" and "[smoke]" not in path.read_text(errors="replace"):
            log("- 启动未报告完成，请检查启动日志")
            return False
        log(f"- 通过 {name} · {time.monotonic() - start:.1f} 秒")
        return True

    if EDITION.dual:
        raise SystemExit("本机双宠仅供私用，请使用双宠专用验收流程")
    if EDITION.community:
        passed = step("发行输入", PYTHON, "scripts/release_readiness.py", "--strict")
    else:
        passed = step("差异检查", "git", "diff", "--check", "HEAD")
    def offline(test):
        return step("offscreen-" + test, PYTHON, f"scripts/check_{test}.py")

    # Each child has a separate profile and log. Native windows share focus.
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(offline, OFFLINE))
    passed = all(results) and passed
    for test in NATIVE:
        if not step("cocoa-" + test, PYTHON, f"scripts/check_{test}.py", qt="cocoa"):
            passed = False
    if not passed:
        raise SystemExit("回归未通过，停止构建。修复后重新执行完整验收。")
    app = run / "dist" / EDITION.bundle
    copy = run / "release" / app.name
    commands = [
        ("图标", PYTHON, "scripts/mac_icon.py"),
        ("转换图标", "iconutil", "-c", "icns", "build/yuanyuan.iconset", "-o", "build/yuanyuan.icns"),
        ("打包", PYTHON, "-m", "PyInstaller", "--noconfirm", "--distpath", app.parent,
         "--workpath", run / "work", "packaging/mac.spec"),
        ("严格验签", "codesign", "--verify", "--deep", "--strict", "--verbose=1", app),
        ("复制", "ditto", app, copy),
        ("复验副本", "codesign", "--verify", "--deep", "--strict", "--verbose=1", copy),
        ("启动成品", copy / "Contents/MacOS/YuanyuanPet", "--smoke", "3"),
        ("异常退出恢复", PYTHON, "scripts/check_crash.py", copy / "Contents/MacOS/YuanyuanPet"),
    ]
    for command in commands:
        if not step(*command):
            raise SystemExit("构建或成品验收失败。请检查日志。")
    log(f"全部通过。成品位于 release/{EDITION.bundle}。仅本地签名，未公证或发布。")


if __name__ == "__main__":
    main()
