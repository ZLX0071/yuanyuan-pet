"""只接收一个新包，先在隔离目录校验，再整体安装。"""
from __future__ import annotations

import json
from pathlib import Path, PureWindowsPath
import shutil
import tempfile
import unicodedata
import zipfile

from .pack_loader import load_pack


class ImportError_(Exception):
    """导入失败，消息直接展示给用户。"""


def _key(text):
    return unicodedata.normalize("NFC", text).casefold().strip()


def _inspect(zf):
    files = zf.infolist()
    if len(files) > 4096 or sum(f.file_size for f in files) > 256 * 1024**2:
        raise ImportError_("压缩包超过 4096 项或解压后超过 256 MB")
    seen, roots, manifests = set(), set(), []
    for f in files:
        # Windows zipfile normalizes separators before exposing filename.
        if f.orig_filename != f.filename:
            raise ImportError_("压缩包内含不安全路径")
        name = f.filename.removesuffix("/")
        parts = name.split("/")
        if (len(parts) > 20 or any(not p or p.endswith((" ", ".")) or PureWindowsPath(p).is_reserved()
                or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in p) for p in parts)):
            raise ImportError_("压缩包内含不安全路径")
        if _key(name) in seen:
            raise ImportError_("压缩包内含重复路径")
        seen.add(_key(name))
        roots.add(parts[0])
        if parts[-1] == "manifest.json":
            manifests.append(parts)
    if len(manifests) != 1 or len(manifests[0]) != 2 or len(roots) != 1:
        raise ImportError_("请选择只有一个宠物文件夹，且文件夹内有 manifest.json 的压缩包")
    return manifests[0][0]


def import_pack_zip(zip_path: str | Path, pets_dir: Path) -> tuple[str, list[str]]:
    pets_dir = Path(pets_dir)
    try:
        pets_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path) as zf, tempfile.TemporaryDirectory(dir=pets_dir.parent) as tmp:
            root = _inspect(zf)
            target = pets_dir / root
            if target.exists() or target.is_symlink():
                raise ImportError_(f"已经有「{root}」了，请选择新宠物包")
            for f in zf.infolist():
                if f.is_dir():
                    continue
                file = Path(tmp) / f.filename
                file.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(f) as src, file.open("xb") as dest:
                    shutil.copyfileobj(src, dest)
            folder = Path(tmp) / root
            pack = load_pack(folder)
            for existing in pets_dir.glob("*/manifest.json"):
                try:
                    name = json.loads(existing.read_text(encoding="utf8"))["meta"]["name"]
                except (ValueError, KeyError, TypeError):
                    continue
                if isinstance(name, str) and _key(name) == _key(pack.name):
                    raise ImportError_("已有同名宠物。为保护聊天和养成记录，请先修改新包的 meta.name")
            folder.rename(target)
            return pack.name, pack.warnings
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError, TypeError, KeyError,
            AttributeError, OverflowError, EOFError) as exc:
        raise ImportError_("无法读取或安装宠物包，请检查压缩文件、清单和可用空间") from exc
