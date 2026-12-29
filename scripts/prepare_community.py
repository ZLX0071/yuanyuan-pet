"""Build a separate, reviewable source tree from a clean checkout."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop_checks import OFFLINE
from PyQt6.QtGui import QImage
from yuanyuan.engine.outfit import POSES
from yuanyuan.profile import PROFILES

ROOT = Path(__file__).resolve().parents[1]
# Only the three public examples come from pets/. The reserved pack is
# assembled from the separate public atlas, never from the personal tree.
DEMOS = ("demo-blob", "orange-blob", "bunny-blob")
BUILTIN = "yuanyuan-silk"
SELECTOR = "src/yuanyuan/_edition.py"
PRIVATE_MODULES = {
    "src/yuanyuan/local_profiles.py",
    "src/yuanyuan/ai/work_service.py",
    "src/yuanyuan/ai/local_endpoint.py",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def prepare(dst, preview=False, *, dual=False):
    if git("status", "--porcelain") and not preview:
        raise SystemExit("请先提交或移开工作区改动")
    revision = git("rev-parse", "--short=10", "HEAD") + ("+local" if preview else "")
    profile = PROFILES["dual" if dual else "community"]
    if set(profile.packs) != {*DEMOS, BUILTIN}:
        raise ValueError("请先核对社区版素材白名单")
    dst.mkdir(parents=True)
    tracked = set(git("ls-files", "-z").split("\0"))
    files = {"main.py", "LICENSE", "requirements.txt", "requirements-mac.lock", "packaging/mac.spec"}
    files.update(f"scripts/{name}.py" for name in (
        "build_stamp", "build_windows", "mac_icon", "verify_mac", "desktop_checks",
        "distribution_notices", "release_readiness", "check_crash"))
    files.update(f"scripts/check_{test}.py" for test in OFFLINE)
    files.update(p for p in tracked if p.startswith("src/yuanyuan/") and p.endswith(".py"))
    files.discard(SELECTOR)
    if PRIVATE_MODULES & files:
        raise ValueError("本机专用模块不可混入共享源码")
    for demo in DEMOS:
        files.add(f"pets/{demo}/manifest.json")
        files.update(p for p in tracked if p.startswith(f"pets/{demo}/sprites/") and p.endswith(".png"))

    def checked(rel):
        source = ROOT / rel
        if source.resolve() != source or not source.is_file() or (not preview and rel not in tracked):
            raise ValueError(rel)
        return source

    for rel in sorted(files):
        source = checked(rel)
        path = dst / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(source.read_bytes())

    (dst / SELECTOR).write_text(
        f"KIND = {profile.kind!r}\nREVISION = {revision!r}\n", encoding="utf8")
    (dst / "scripts/check_community.py").write_bytes(checked("packaging/community/check_community.py").read_bytes())
    dog = dst / "pets" / BUILTIN
    dog.mkdir()
    (dog / "manifest.json").write_bytes(checked("packaging/community/manifest.json").read_bytes())
    # Only copy the expected atlas. Never package a whole artist workspace.
    expected = {f"sprites/{name}/{i:02d}.png" for name, poses in POSES.items()
                for i in range(len(poses))}
    if len(expected) != 82:
        raise ValueError("请先核对社区版动作与引擎骨架")
    for rel in sorted(expected):
        source = ROOT / "packaging/community/almond" / rel
        if (source.resolve() != source or not source.is_file() or
                (not preview and source.relative_to(ROOT).as_posix() not in tracked)):
            raise ValueError(f"缺失、链接或未提交的社区版图片 {rel}")
        data = source.read_bytes()
        image = QImage.fromData(data, "PNG")
        if image.width() != 484 or image.height() != 380 or not image.hasAlphaChannel():
            raise ValueError(f"社区版图片尺寸或格式不符 {rel}")
        (dog / rel).parent.mkdir(exist_ok=True, parents=True)
        (dog / rel).write_bytes(data)
    pets = dst / "pets"
    hashes = {p.relative_to(pets).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(pets.rglob("*")) if p.is_file()}
    (dst / "artwork.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf8")
    if dual:
        (dst / "README.md").write_text(f"""# 缘缘桌宠 {profile.version} · 本机双宠 · {revision}

此目录仅供 Mac 本机使用。可能包含私人图标和服务配置，请勿上传、转发或发布。
从原仓库运行 python scripts/check_dual_mac.py "$OUT" 检查这个快照，OUT 为本目录的绝对路径。
验证通过后在此目录运行 python -m PyInstaller --noconfirm packaging/mac.spec。
构建后运行 codesign --verify --deep --strict "dist/{profile.bundle}"。
本机双宠复用个人版与社区版的档案，测试必须使用独立临时目录，避免接触日常数据。
""", encoding="utf8")
        return
    (dst / "README.md").write_text(f"""# 缘缘桌宠 {profile.version} · {profile.stage} · {revision}

仅用于本地验收。Mac arm64 用 Python 3.11 虚拟环境安装 requirements-mac.lock 后运行 python scripts/verify_mac.py。
Windows x64 用 python scripts/build_windows.py。请从全新解压目录构建，保留测试断言。
程序使用 {profile.directory} 目录，测试可用 {profile.env("PROFILE")} 指定空目录。

RC2 与 RC1 共用社区版存档。请先退出旧版，再打开新版。切换回旧版前同样请先退出。
内置杏仁柯基从当前应用读取，不覆盖 RC1 的本机素材副本，已导入的其他宠物仍从原目录加载。
本快照中 yuanyuan-silk 的杏仁柯基由独立 Blender 模型预渲染，画面采用 LICENSE 的 MIT 条款。
三个示例包按各自清单标注 CC0。原个人宠物素材不包含在此快照内，授权范围不变。
依赖许可独立适用。公开分发前须复核 GPL 对应源码、Qt 组件及第三方许可，完成签名和平台验收。
""", encoding="utf8")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve(), sys.argv[2:] == ["--preview"])
