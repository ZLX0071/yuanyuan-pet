"""只分享清单与状态实际引用的 PNG，成功后原子替换目标文件。"""
from __future__ import annotations

import glob
import json
import os
import stat
import tempfile
import zipfile
from pathlib import Path

from PyQt6.QtGui import QImage


def _check_entry(path: Path, *, directory=False) -> None:
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    normal = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if reparse or not normal or (not directory and info.st_nlink > 1):
        raise ValueError("宠物包不能包含链接或特殊文件")


def _frames(root: Path, manifest: bytes) -> list[Path]:
    raw = json.loads(manifest.decode("utf-8"))
    states = raw.get("states") if isinstance(raw, dict) else None
    if not isinstance(states, dict) or not states:
        raise ValueError("宠物包缺少状态定义")
    frames = set()
    for state in states.values():
        spec = state.get("frames") if isinstance(state, dict) else None
        if not isinstance(spec, str) or not spec.startswith("sprites/") or not spec.lower().endswith(".png"):
            raise ValueError("只允许分享 sprites 下的 PNG 帧")
        parts = spec.split("/")
        if "\\" in spec or ":" in spec or any(not s or s.endswith((" ", ".")) for s in parts):
            raise ValueError("帧路径不安全")
        folder = root
        for segment in parts[:-1]:
            if glob.has_magic(segment):
                raise ValueError("帧通配符只能用于文件名")
            folder /= segment
            _check_entry(folder, directory=True)
        matches = glob.glob(parts[-1], root_dir=folder)
        if not matches:
            raise ValueError("宠物包缺少动画帧")
        for name in matches:
            if "\\" in name or ":" in name:
                raise ValueError("帧文件名不安全")
            frames.add(folder / name)
    return sorted(frames)


def export_pack_zip(source: Path, destination: str | Path | None) -> bool:
    if not destination:
        return False
    _check_entry(source, directory=True)
    root = source.resolve(strict=True)
    if not root.name or "\\" in root.name or ":" in root.name or root.name.endswith((" ", ".")):
        raise ValueError("宠物包目录名不安全")
    target = Path(destination)
    parent = target.parent.resolve(strict=True)
    if any(p.samefile(root) for p in (parent, *parent.parents)):
        raise ValueError("请保存到宠物包文件夹以外的位置")
    if target.is_symlink() or target.exists():
        _check_entry(target)
    manifest = root / "manifest.json"
    _check_entry(manifest)
    data = manifest.read_bytes()
    frames = _frames(root, data)

    temp = tempfile.NamedTemporaryFile(dir=parent, delete=False)
    try:
        with temp, zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(f"{root.name}/manifest.json", data)
            for frame in frames:
                _check_entry(frame)
                png = frame.read_bytes()
                if QImage.fromData(png, "PNG").isNull():
                    raise ValueError("宠物包包含无效的 PNG 帧")
                archive.writestr(frame.relative_to(root.parent).as_posix(), png)
        os.replace(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return True
