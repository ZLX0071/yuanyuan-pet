"""只读检查仓库中的默认打包输入。--strict 发现外发阻断项时退出 1。"""
import argparse
import hashlib
import ast
import json
import re
import stat
from pathlib import Path

from desktop_checks import EDITION

ROOT = Path(__file__).resolve().parents[1]
# 仅自动识别本项目已审阅的声明形式，其他条款交由人工核实。
CC0 = {"CC0", "CC0（本项目自绘）"}
NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")


def linked(path):
    info = path.lstat()
    # Windows 目录联接同样可能指向仓库外。
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def read(path):
    if linked(path) or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError
    return path.read_text(encoding="utf-8-sig")


def one(nodes):
    node, = nodes
    return node


def assignment(tree, name):
    return one(n.value for n in tree.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))


def configured(node, key):
    """Accept only the exact edition attribute or a literal (legacy sources)."""
    if ast.dump(node) == ast.dump(ast.parse("EDITION." + key, mode="eval").body):
        return getattr(EDITION, key)
    return ast.literal_eval(node)


def windows_packs(tree):
    value = assignment(tree, "PACKS")
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
            and value.func.attr == "split" and not value.args and not value.keywords):
        names = ast.literal_eval(value.func.value).split()
    else:
        names = configured(value, "packs")
    if (not isinstance(names, (list, tuple)) or not names
            or any(not isinstance(n, str) or not NAME.fullmatch(n) for n in names)
            or len(set(names)) != len(names)):
        raise ValueError
    loop = one(n for n in ast.walk(tree) if isinstance(n, ast.For)
               and isinstance(n.iter, ast.Name) and n.iter.id == "PACKS")
    flags = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == "--add-data"]
    if one(flags) not in ast.walk(loop):
        raise ValueError
    return set(names)


def mac_version(tree):
    analysis = one(n for n in ast.walk(tree) if isinstance(n, ast.Call)
                   and isinstance(n.func, ast.Name) and n.func.id == "Analysis")
    data = one(k.value for k in analysis.keywords if k.arg == "datas")
    expected = ast.parse("[(str(base / 'pets' / name), 'pets/' + name) for name in EDITION.packs]", mode="eval").body
    if ast.dump(data) != ast.dump(expected):
        raise ValueError
    return one(configured(v, "version") for n in ast.walk(tree) if isinstance(n, ast.Dict)
               for k, v in zip(n.keys, n.values)
               if isinstance(k, ast.Constant) and k.value == "CFBundleShortVersionString")


def icon_source(tree):
    source = one(ast.literal_eval(n.args[0]) for n in ast.walk(tree)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == "QPixmap" and len(n.args) == 1)
    if not re.fullmatch(r"pets/[a-z0-9_-]+/sprites/(?:[\w-]+/)*[\w-]+\.png", source):
        raise ValueError
    return source


def inspect_pack(folder):
    """只读 manifest。其余文件只核对路径，遇到链接立即停止。"""
    frames = set()
    pending = [folder]
    while pending:
        for entry in pending.pop().iterdir():
            relative = entry.relative_to(folder)
            if linked(entry):
                raise ValueError
            if entry.is_dir() and relative.parts[0] == "sprites":
                pending.append(entry)
            elif entry.is_file() and relative.parts[0] == "sprites" and entry.suffix == ".png":
                frames.add(entry.as_posix())
            elif relative.as_posix() != "manifest.json":
                raise ValueError
    if not frames:
        raise ValueError
    manifest = json.loads(read(folder / "manifest.json"))
    license_text = manifest["meta"]["license"]
    if not isinstance(license_text, str):
        raise ValueError
    return license_text.strip(), frames


def report(root):
    issues = []
    if root == ROOT and EDITION.dual:
        issues.append("本机双宠专用构建含本机路由支持，禁止外发")
    print("默认打包输入检查 · 仅核对源码和素材清单")
    try:
        terms = read(root / "LICENSE")
        if "MIT License" not in terms:
            issues.append("请复核 LICENSE 的代码及素材使用范围")
    except (ValueError, OSError):
        issues.append("缺少可核对的 LICENSE")
    # 只解析静态构建配置，不导入 Qt 或执行打包代码。
    values = {}
    for path, parser in (
        ("scripts/build_windows.py", windows_packs),
        ("packaging/mac.spec", mac_version),
        ("scripts/mac_icon.py", icon_source),
        ("src/yuanyuan/app.py", lambda tree: configured(assignment(tree, "APP_VERSION"), "version")),
    ):
        try:
            if any(linked(p) for p in (root / path).parents if root in p.parents):
                raise ValueError
            values[path] = parser(ast.parse(read(root / path)))
        except (OSError, ValueError, SyntaxError, TypeError, AttributeError, RecursionError):
            issues.append(f"{path} 缺失或构建规则无法识别，需复核检查器")
    version = values.get("packaging/mac.spec")
    app = values.get("src/yuanyuan/app.py")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version) or version != app:
        issues.append("Mac CFBundleShortVersionString 与 APP_VERSION 不一致或无效")
    else:
        print("应用与 Mac 版本", version)

    pets = root / "pets"
    mac = set()
    try:
        if linked(pets):
            raise ValueError
        for entry in pets.iterdir():
            if linked(entry) or not entry.is_dir() or not NAME.fullmatch(entry.name):
                issues.append("Mac 素材目录发现额外文件、链接或非标准包名，请清理 pets/")
            else:
                mac.add(entry.name)
    except (OSError, ValueError):
        issues.append("pets/ 缺失、不可读或指向链接")
    windows = values.get("scripts/build_windows.py", set())
    if not mac or mac != windows:
        issues.append("Mac pets/ 与 Windows PACKS 清单为空或不一致")
    icon = values.get("scripts/mac_icon.py")
    if icon:
        print("双端图标来源", icon)
        if icon.split("/")[1] not in mac:
            issues.append("图标来源包缺失")
    community = root == ROOT and EDITION.community
    hashes = {}
    for name in sorted(mac | windows):
        targets = [p for p, names in (("Mac", mac), ("Windows", windows)) if name in names]
        label = f"{name} ({'/'.join(targets)})"
        if name not in mac:
            issues.append(f"{label} 缺少可用素材目录")
            continue
        try:
            folder = pets / name
            license_text, frames = inspect_pack(folder)
            if community:
                for path in [folder / "manifest.json", *map(Path, frames)]:
                    hashes[path.relative_to(pets).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        except (OSError, KeyError, TypeError, ValueError, RecursionError):
            issues.append(f"{label} 检查 manifest、许可字段、PNG 帧及意外文件或链接")
            continue
        if name == "yuanyuan" or "仅限本人" in license_text or "私有" in license_text:
            status = "仅限本人或私有素材"
        elif community and name == "yuanyuan-silk" and license_text == "MIT (procedural community artwork)":
            status = "MIT · 原创程序绘制"
        elif license_text not in CC0:
            status = "声明缺失或许可待人工核实"
        else:
            status = "CC0"
        print(f"  {label}  {status}")
        if status not in ("CC0", "MIT · 原创程序绘制"):
            issues.append(f"{label} {status}，需替换或取得外发授权")
        if icon and icon.split("/")[1] == name:
            if (root / icon).as_posix() not in frames:
                issues.append("缺少应用图标源文件")
            if status not in ("CC0", "MIT · 原创程序绘制"):
                issues.append("双端图标也使用受限或未确认素材，需单独处理")
    if community:
        try:
            if hashes != json.loads(read(root / "artwork.json")):
                issues.append("社区版素材与构建清单不一致")
        except (ValueError, OSError, RecursionError):
            issues.append("社区版素材构建清单缺失或不可读")
    for issue in issues:
        print("[阻断]", issue)
    print(f"外发阻断项 {len(issues)}。检查结果不构成发行许可。")
    print("对外试用和发布前仍须复核素材与依赖授权、成品清单、签名与公证、校验值、升级和回滚。")
    return issues


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="遇到外发阻断项返回 1")
    args = parser.parse_args(argv)
    issues = report(root)
    return int(args.strict and bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
