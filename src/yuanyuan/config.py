"""全局配置读写（data/config.json）：按节合并，避免互相覆盖。

结构：{"ai": {...}, "ui": {"last_pack": ...}, "dnd": {"enabled", "start", "end"}}
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def load_config(path: str | Path) -> dict:
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        for key in ("ui", "ai", "dnd"):
            if key in data and not isinstance(data[key], dict):
                del data[key]
        return data
    except (ValueError, OSError):
        return {}


def save_section(path: str | Path, section: str, value) -> None:
    """只更新一个节，保留其余节（如 ai 不被 ui 写入清掉）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    except ValueError as exc:
        raise OSError("配置文件损坏，已保留原文件") from exc
    if not isinstance(data, dict):
        raise OSError("配置格式异常，已保留原文件")
    data[section] = value
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        with staging.open("w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)
