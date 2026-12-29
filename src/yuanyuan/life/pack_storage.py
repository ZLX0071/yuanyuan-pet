"""Resolve one archive per installed directory while holding the profile lock."""
import hashlib
import json
from pathlib import Path
import unicodedata

from yuanyuan.config import save_section

# The default dog keeps its original archive and backup name in each profile.
# Classic artwork used to share it. Never clone personal records or pending alarms.
_DEFAULT = "yuanyuan-silk"
_ORIGINAL = "pet-缘缘.db"


def _key(value):
    return unicodedata.normalize("NFC", value).casefold()


def _legacy_bindings(data, pets):
    """Bind unambiguous old files once, before the first new import or rename."""
    index = data / "pack-archives.json"
    if index.is_symlink():
        raise OSError("存档索引异常")
    try:
        mapping = json.loads(index.read_text(encoding="utf8"))["archives"]
    except FileNotFoundError:
        candidates = {}
        for folder in pets.iterdir():
            if not folder.is_dir() or folder.is_symlink() or folder.name == _DEFAULT:
                continue
            try:
                meta = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
                name = meta["meta"]["name"]
            except (FileNotFoundError, ValueError, KeyError, TypeError, RecursionError):
                continue
            if isinstance(name, str):
                candidates.setdefault(_key(f"pet-{name}.db"), []).append(folder.name)
        mapping = {}
        for path in data.iterdir():
            key = _key(path.name)
            owners = candidates.get(key, [])
            if key != _key(_ORIGINAL) and len(owners) == 1:
                mapping[owners[0]] = path.name
        save_section(index, "archives", mapping)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise OSError("存档索引损坏") from exc
    if not isinstance(mapping, dict):
        raise OSError("存档索引损坏")
    names = {_key(_ORIGINAL)}
    for filename in mapping.values():
        if (not isinstance(filename, str) or not filename.startswith("pet-")
                or not filename.endswith(".db") or any(c in filename for c in '/\\:\0')
                or _key(filename) in names):
            raise OSError("存档索引冲突")
        names.add(_key(filename))
    return mapping


def archive_path(data: Path, selected: Path, pets: Path) -> Path:
    """External --pack paths never claim an installed dog's history."""
    aliases = _legacy_bindings(data, pets)
    folder = selected.resolve()
    if folder.parent == pets.resolve():
        identity = "installed/" + folder.name
        legacy = _ORIGINAL if folder.name == _DEFAULT else aliases.get(folder.name)
    else:
        identity = "external/" + str(folder)
        legacy = None
    digest = hashlib.sha256(identity.encode("utf8")).hexdigest()
    path = data / (legacy or f"pack-{digest}.db")
    if path.is_symlink():
        raise OSError("存档不能是链接")
    return path
