"""Collect notices offline from the interpreter used to freeze the candidate.

Use a dedicated staging directory. This is an input inventory, not release approval.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
import json
from pathlib import Path
import platform
import re
import sys
import sysconfig

# Do not inventory unrelated packages, installation origins, local paths or account details.
RUNTIME = ("PyQt6", "PyQt6-Qt6", "PyQt6-sip", "psutil")
BUILDER = ("PyInstaller", "pyinstaller-hooks-contrib", "altgraph", "packaging")
DOCUMENT = re.compile(r"(?:licen[cs]e|copying|notice|copyright|authors)(?:[._-][a-z0-9._-]+)?", re.I)
OPEN_ITEMS = (
    "核对最终二进制、Qt 模块、平台插件与图片编解码器的完整清单，补齐各自的版权、许可及归属声明。"
    "另查 Python 构建内嵌库和打包器引入的原生组件。下表没有递归审计静态链接库。",
    "当前方案采用 PyQt6 开源构建。按 GPL 第 3 版分发时，核对整体许可兼容性，"
    "保留版权与许可通知，并按第 6 条提供对应源码、构建和安装脚本及适用的安装信息。"
    "仅给出上游主页、引擎的 MIT 声明或部分提交差异不能证明这些事项已完成。",
    "按 LGPL 第 3 版使用 Qt 时，应按所选分发方式提供对应库源码及修改，保留适用的 GPL 和 LGPL 文本，"
    "确认用户可替换或重新链接兼容的修改版库，并允许为调试相关修改进行逆向工程。"
    "还需逐一核查实际模块的适用条款和签名对重新安装的影响。",
    "核对成品中每套形象、图标和其他美术资产的单独许可。代码许可不代替素材授权。",
)


def _declaration(dist):
    meta = dist.metadata
    for key in ("License-Expression", "License"):
        value = (meta.get(key) or "").strip()
        if value and value != "UNKNOWN" and len(value) < 250 and "\n" not in value:
            return value
    names = [s.rsplit(" :: ", 1)[-1] for s in meta.get_all("Classifier", [])
             if s.startswith("License :: ")]
    return " / ".join(names) or "查看随附文件，需人工确认"


def _license_files(dist):
    """Limit copies to individual legal texts in this distribution's metadata."""
    site = Path(dist.locate_file("")).resolve()
    wanted = re.sub(r"[-_.]+", "-", dist.name).lower()
    for item in sorted(dist.files or (), key=str):
        parts = item.parts
        if len(parts) < 2 or not parts[0].endswith(".dist-info") or ".." in parts:
            continue
        package = parts[0].removesuffix(".dist-info").rsplit("-", 1)[0]
        if re.sub(r"[-_.]+", "-", package).lower() != wanted:
            continue
        if not DOCUMENT.fullmatch(item.name):
            continue
        path = Path(dist.locate_file(item))
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(site):
            yield path


def _python_license():
    stdlib = Path(sysconfig.get_path("stdlib"))
    base = Path(sys.base_prefix)
    for path in (stdlib / "LICENSE.txt", base / "LICENSE.txt", base / "LICENSE"):
        if path.is_file():
            yield path
            return


def _write(path, data):
    if path.is_symlink():
        raise ValueError("拒绝覆盖许可证目录中的链接")
    if path.exists():
        if path.read_bytes() == data:
            return
        raise FileExistsError(f"请使用新的许可目录，已有不同内容的 {path.name}")
    with path.open("xb") as output:
        output.write(data)


def generate(folder: Path) -> dict:
    """Write HTML-free Markdown, JSON and byte-for-byte license copies; never fetch."""
    folder = Path(folder)
    texts = folder / "licenses"
    if folder.is_symlink() or texts.is_symlink():
        raise ValueError("请指定独立的普通目录")
    texts.mkdir(parents=True, exist_ok=True)
    components, missing = [], []

    def collect(name, version, role, declaration, files, url):
        copies = []
        for path in files:
            data = path.read_bytes()
            if not data.strip():
                continue
            filename = f"{name}-{len(copies)+1}-{path.name}"
            _write(texts / filename, data)
            copies.append({"file": "licenses/" + filename, "sha256": hashlib.sha256(data).hexdigest()})
        if not copies:
            missing.append(name)
        components.append(dict(name=name, version=version, role=role,
                               declaration=declaration, licenses=copies, upstream=url))

    collect(platform.python_implementation(), platform.python_version(), "解释器", "PSF-2.0 及所附历史声明",
            _python_license(), f"https://docs.python.org/{sys.version_info.major}.{sys.version_info.minor}/license.html")
    windows = sys.platform == "win32"
    runtime = RUNTIME + (("pynput", "six") if windows else ())
    build = BUILDER + (("pefile", "pywin32-ctypes") if windows else ("macholib",) if sys.platform == "darwin" else ())
    for name in runtime + build:
        role = "运行依赖" if name in runtime else "构建工具"
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            collect(name, "未找到", role, "未找到安装元数据", (), f"https://pypi.org/project/{name}/")
        else:
            collect(name, dist.version, role, _declaration(dist), _license_files(dist),
                    f"https://pypi.org/project/{name}/{dist.version}/")

    report = {
        "platform": sys.platform, "machine": platform.machine(), "components": components,
        "missing_license_files": missing, "open_reviews": list(OPEN_ITEMS),
        "scope": "build-environment", "release_approved": False,
    }
    lines = [
        "# 第三方软件与许可核对", "",
        f"构建平台为 {sys.platform} · {platform.machine()}。版本来自打包环境。构建工具可能只用于生成程序。"
        "原文按安装包逐字节复制，校验值见 components.json。", "",
        "**状态为待复核。** 这份清单没有授予任何额外权利。", "",
        "缺少随包许可文本的组件有 " + "、".join(missing) + "。" if missing else "下表每项均已收集至少一份随包文本。",
        "", "| 组件 | 版本 | 用途 | 安装包声明 | 随附原文 |", "|---|---|---|---|---|",
    ]
    for c in components:
        links = " · ".join(f"[{i}]({doc['file']})" for i, doc in enumerate(c["licenses"], 1))
        declaration = c["declaration"].replace("|", r"\|")
        lines.append(f"| [{c['name']}]({c['upstream']}) | {c['version']} | {c['role']} | "
                     f"{declaration} | {links or '缺失'} |")
    lines.extend(["", "## 外发前的核对项", "", *(f"- {item}" for item in OPEN_ITEMS), "",
                  "## 官方说明", "",
                  "- [Riverbank 的 PyQt 授权选项](https://www.riverbankcomputing.com/software/pyqt/intro)",
                  "- [Qt 开源许可义务](https://www.qt.io/development/open-source-lgpl-obligations)",
                  "- [Qt 第三方组件](https://doc.qt.io/qt-6/licenses-used-in-qt.html)",
                  "- [PyInstaller 的封装例外及适用范围](https://pyinstaller.org/en/stable/license.html)", ""])
    _write(folder / "components.json", (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
    _write(folder / "THIRD_PARTY_NOTICES.md", "\n".join(lines).encode())
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="离线收集构建环境的许可声明和原文")
    parser.add_argument("folder", type=Path)
    check = generate(parser.parse_args().folder)
    print("已核对", len(check["components"]), "个组件，缺失", len(check["missing_license_files"]), "项。外发仍需复核。")
    raise SystemExit(int(bool(check["missing_license_files"])))
