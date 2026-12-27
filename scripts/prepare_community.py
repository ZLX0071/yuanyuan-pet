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

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ("demo-blob", "orange-blob", "bunny-blob")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def prepare(dst, preview=False):
    if git("status", "--porcelain") and not preview:
        raise SystemExit("请先提交或移开工作区改动")
    revision = git("rev-parse", "--short=10", "HEAD") + ("+local" if preview else "")
    dst.mkdir(parents=True)
    tracked = set(git("ls-files", "-z").split("\0"))
    files = {"main.py", "LICENSE", "requirements.txt", "packaging/mac.spec"}
    files.update(f"scripts/{name}.py" for name in (
        "build_stamp", "build_windows", "mac_icon", "verify_mac", "desktop_checks",
        "distribution_notices", "release_readiness", "check_crash"))
    files.update(f"scripts/check_{test}.py" for test in OFFLINE)
    files.update(p for p in tracked if p.startswith("src/yuanyuan/") and p.endswith(".py"))
    for demo in DEMOS:
        files.add(f"pets/{demo}/manifest.json")
        files.update(p for p in tracked if p.startswith(f"pets/{demo}/sprites/") and p.endswith(".png"))
    for rel in sorted(files):
        source = ROOT / rel
        if source.resolve() != source or (rel not in tracked and not preview):
            raise ValueError(rel)
        path = dst / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if path.suffix == ".py":
            data = data.decode().replace("YUANYUAN_", "YUANYUAN_RC_").replace(
                "奶油卷毛", "杏仁柯基").replace("2.0.1", "2.0.2").encode()
        path.write_bytes(data)

    def edit(rel, old, new):
        path = dst / rel
        text = path.read_text(encoding="utf8")
        if old not in text:
            raise ValueError((rel, old))
        path.write_text(text.replace(old, new), encoding="utf8")

    (dst / "scripts/check_community.py").write_bytes((ROOT / "packaging/community/check_community.py").read_bytes())
    edit("scripts/desktop_checks.py", 'OFFLINE = ("release_readiness ', 'OFFLINE = ("community release_readiness ')
    runtime = "src/yuanyuan/runtime_paths.py"
    for name in (runtime, "src/yuanyuan/autostart.py", "scripts/check_desktop.py"):
        edit(name, 'YuanyuanPet"', 'YuanyuanPetCommunity"')
    edit(runtime, '''        # 旧便携包保留原地读写。新程序安装在只读目录时无需管理员权限。
        if (source / "data").is_dir() or (source / "portable.flag").is_file():
            return source
''', "")
    edit("scripts/check_desktop.py", 'True, self.env), self.exe)',
         'True, self.env), self.root / "本机应用" / "YuanyuanPetCommunity")')
    edit("src/yuanyuan/app.py", 'setApplicationName("缘缘桌宠")', 'setApplicationName("缘缘桌宠·社区预览")')
    edit("src/yuanyuan/edition.py", "第八阶段", "RC2 杏仁柯基 3D")
    # Keep the RC1 profile and its copies intact. The reserved built-in pack
    # always reads the current application's artwork, including menu relaunches.
    edit(runtime, "def install_pets(bundled, target):", """def community_pack(selected, profile_pets, bundled_pets):
    if selected == profile_pets / "yuanyuan-silk":
        return bundled_pets / "yuanyuan-silk"
    return selected


def install_pets(bundled, target):""")
    edit("src/yuanyuan/app.py", "        pack: PetPack = load_pack(args.pack)",
         """        from yuanyuan.runtime_paths import community_pack
        resources = Path(getattr(sys, "_MEIPASS", SOURCE_ROOT)) / "pets"
        pack: PetPack = load_pack(community_pack(args.pack, default_pack, resources))""")
    for test in ("panel", "motion", "gestures"):
        edit(f"scripts/check_{test}.py", '"pets/yuanyuan"', '"pets/demo-blob"' if test in ("gestures", "motion") else '"pets/yuanyuan-silk"')
    edit("scripts/check_companion.py", "assert len(switch.actions()) >= 6",
         """assert [a.text() for a in switch.actions()] == [
        yy.PACK_LABELS.get(key, key) + ("（当前）" if key == yy.SILK_PACK else "")
        for key in ("bunny-blob", "demo-blob", "orange-blob", "yuanyuan-silk")]
    assert [a.isEnabled() for a in switch.actions()] == [True, True, True, False]""")
    edit("src/yuanyuan/engine/body_motion.py",
         "joint(138, 174, 10*sin(a), 0, ((108, 0), (170, 0)), ((0, 122), (0, 184)))",
         "joint(242, 197, 2.8*sin(a), 5*sin(a), ((0, 160), (0, 260)))")
    from community_rig import apply
    apply(dst)
    edit("src/yuanyuan/engine/portrait.py", "((201, 146), (296, 137))", "((192, 169), (289, 145))")
    edit("scripts/check_portrait.py", "pixelColor(201, 146)", "pixelColor(192, 169)")
    # Exclude the RC2 iris edges from the moving nose centroid.
    edit("scripts/check_portrait.py", "range(124, 155)", "range(116, 155)")
    edit("scripts/check_portrait.py", "231+offset, 274+offset", "233+offset, 271+offset")
    edit("scripts/check_portrait.py", "lightness() < 90", "lightness() < 65")
    win = "scripts/build_windows.py"
    edit(win, " yuanyuan yuanyuan-newyear yuanyuan-princess ", " ")
    edit(win, 'local / "YuanyuanPet"', 'local / "YuanyuanPetCommunity"')
    mac = "packaging/mac.spec"
    edit(mac, "2.0.1", "2.0.2")
    edit(mac, "'201'", "'20202'")
    edit(mac, "yuanyuan-pet'", "yuanyuan-pet.community'")
    for name in (mac, "scripts/verify_mac.py"):
        edit(name, "缘缘桌宠.app", "缘缘桌宠-社区预览.app")
    edit("scripts/verify_mac.py", '"差异检查", "git", "diff", "--check", "HEAD"',
         '"发行输入", PYTHON, "scripts/release_readiness.py", "--strict"')
    edit(win, "    for check in OFFLINE:", '    run(PY, "scripts/release_readiness.py", "--strict")\n    for check in OFFLINE:')
    stamp = dst / "scripts/build_stamp.py"
    stamp.write_text("from pathlib import Path\n\ndef make_hook(root, work):\n    revision = "
                     + repr(revision) + "\n    hook = " + stamp.read_text().split("    hook = ")[1])
    dog = dst / "pets/yuanyuan-silk"
    dog.mkdir()
    (dog / "manifest.json").write_bytes((ROOT / "packaging/community/manifest.json").read_bytes())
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
    for module in ("inbetweens.py", "retrieve.py"):
        override = ROOT / "packaging/community" / module
        (dst / "src/yuanyuan/engine" / module).write_bytes(override.read_bytes())
    (dst / "src/yuanyuan/engine/crossing.py").unlink()
    from community_stride import apply as project_stride
    project_stride(dst)
    # RC2 chest is narrower. Probe the same count of fully covered points.
    edit("scripts/check_portrait.py", "198, 299, 10", "210, 281, 7")
    edit("scripts/check_portrait.py", "222, 317, 6", "215, 291, 5")
    edit("scripts/release_readiness.py", "        elif license_text not in CC0:", '''        elif name == "yuanyuan-silk" and license_text == "MIT (procedural community artwork)":
            status = "MIT · 原创程序绘制"
        elif license_text not in CC0:''')
    edit("scripts/release_readiness.py", 'if status != "CC0":', 'if status not in ("CC0", "MIT · 原创程序绘制"):')
    (dst / "artwork.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf8")
    edit("scripts/release_readiness.py", "    issues = []", '''    issues = []
    if root == ROOT:
        import hashlib
        actual = {p.relative_to(root / "pets").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (root / "pets").rglob("*") if not linked(p) and p.is_file()}
        if actual != json.loads(read(root / "artwork.json")):
            issues.append("社区版素材与构建清单不一致")''')
    (dst / "README.md").write_text(f"""# 缘缘桌宠 2.0.2 RC2 · {revision}

仅用于本地验收。Mac arm64 用 Python 3.11 虚拟环境安装 requirements.txt 和 PyInstaller 后运行 python scripts/verify_mac.py。
Windows x64 用 python scripts/build_windows.py。请从全新解压目录构建，保留测试断言。
程序使用 YuanyuanPetCommunity 目录，测试可用 YUANYUAN_RC_PROFILE 指定空目录。

RC2 与 RC1 共用社区版存档。请先退出旧版，再打开新版。切换回旧版前同样请先退出。
内置杏仁柯基从当前应用读取，不覆盖 RC1 的本机素材副本，已导入的其他宠物仍从原目录加载。
本快照中 yuanyuan-silk 的杏仁柯基由独立 Blender 模型预渲染，画面采用 LICENSE 的 MIT 条款。
三个示例包按各自清单标注 CC0。原个人宠物素材不包含在此快照内，授权范围不变。
依赖许可独立适用。公开分发前须复核 GPL 对应源码、Qt 组件及第三方许可，完成签名和平台验收。
""", encoding="utf8")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve(), sys.argv[2:] == ["--preview"])
