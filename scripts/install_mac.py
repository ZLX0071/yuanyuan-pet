"""Promote an isolated, signed Mac build to dist without overwriting a prior app."""
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

import psutil

NAME = "缘缘桌宠.app"
IDENTIFIER = "io.github.zlx0071.yuanyuan-pet"
ROOT = Path(__file__).resolve().parents[1]


def check_identity(app):
    if app.is_symlink() or not app.is_dir():
        raise ValueError("应用路径无效，未做替换")
    with (app / "Contents/Info.plist").open("rb") as f:
        data = plistlib.load(f)
    if data.get("CFBundleIdentifier") != IDENTIFIER or data.get("CFBundleExecutable") != "YuanyuanPet":
        raise ValueError("非缘缘应用，未做替换")
    return data["CFBundleShortVersionString"]


def verify(app):
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True, timeout=90)


def place(staged, dest, reserve):
    """All paths are on one volume. Never remove a pre-existing application."""
    if dest.exists():
        dest.rename(reserve)
    try:
        staged.rename(dest)
        verify(dest)
    except BaseException:
        if dest.exists() and not staged.exists():
            dest.rename(staged)
        if reserve.exists() and not dest.exists():
            reserve.rename(dest)
        raise


def install(run):
    if sys.platform != "darwin":
        raise ValueError("仅用于 Mac")
    run = Path(run).resolve(strict=True)
    if run.parent != (ROOT / "build/verification").resolve():
        raise ValueError("请选择本仓库的完整验收目录")
    source = run / "release" / NAME
    version = check_identity(source)
    report = (run / "RESULT.md").read_text(encoding="utf-8")
    log = (run / "启动成品.log").read_text(encoding="utf-8")
    rev = subprocess.check_output(["git", "rev-parse", "--short=10", "HEAD"], cwd=ROOT, text=True).strip()
    if ("全部通过。" not in report or "失败" in report or "[smoke]" not in log
            or f"v{version} · " not in log or f" · {rev} 已上桌" not in log):
        raise ValueError("验收未完成，或打包时的代码与当前提交不同")
    verify(source)
    folder = ROOT / "dist"
    if folder.is_symlink():
        raise ValueError("无法向链接目录安装")
    folder.mkdir(exist_ok=True)
    dest = folder / NAME
    if dest.exists() or dest.is_symlink():
        check_identity(dest)
        binary = dest / "Contents/MacOS/YuanyuanPet"
        for process in psutil.process_iter(["exe"]):
            exe = process.info["exe"]
            if exe and Path(exe) == binary:
                raise ValueError("请先退出 dist 中正在运行的缘缘")
    archive = ROOT / "build/previous"
    archive.mkdir(exist_ok=True)
    reserve = Path(tempfile.mkdtemp(prefix=run.name+"-", dir=archive)) / NAME
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        staged = Path(temp) / NAME
        subprocess.run(["ditto", source, staged], check=True, timeout=120)
        verify(staged)
        place(staged, dest, reserve)
    if reserve.exists():
        print("旧版保留在", reserve)
    print("已安装", version, rev, dest)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("用法：python scripts/install_mac.py build/verification/<当前提交的验收目录>")
    install(sys.argv[1])
