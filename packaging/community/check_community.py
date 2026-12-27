"""Verify the clean candidate in isolation, without reading personal data."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.ai.provider import load_ai_config
from yuanyuan.autostart import RUN_NAME
from yuanyuan.runtime_paths import profile_root
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.content.pack_export import export_pack_zip
from yuanyuan.content.pack_import import import_pack_zip


def inventory(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def run(tmp):
    with patch.object(Path, "home", return_value=tmp), patch.dict(os.environ, {
        "YUANYUAN_AI_API_KEY": "dummy", "YUANYUAN_PROFILE": str(tmp / "personal"),
        "LOCALAPPDATA": str(tmp / "win")
    }, clear=True):
        assert load_ai_config(tmp / "missing.json") is None
        assert RUN_NAME == "YuanyuanPetCommunity"
        (tmp / "data").mkdir()
        (tmp / "portable.flag").touch()
        for system, base in (("darwin", tmp / "Library/Application Support"), ("win32", tmp / "win")):
            assert profile_root(tmp, system, True, os.environ) == base / RUN_NAME
            assert profile_root(tmp, system, True, dict(os.environ, YUANYUAN_RC_PROFILE=str(tmp))) == tmp
    pets = ROOT / "pets"
    assert inventory(pets) == json.loads((ROOT / "artwork.json").read_text())
    assert sorted(p.name for p in pets.iterdir()) == ["bunny-blob", "demo-blob", "orange-blob", "yuanyuan-silk"]
    for pet in pets.iterdir():
        pack = load_pack(pet)
        assert not pack.warnings, pack.warnings
        archive = tmp / (pet.name + ".zip")
        assert export_pack_zip(pet, archive)
        target = tmp / "imports"
        target.mkdir(exist_ok=True)
        import_pack_zip(archive, target)
        assert inventory(pet) == inventory(target / pet.name)
    print("✓ 社区版个人配置隔离、四套素材清单、实际导出再导入逐字节核对")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder).resolve())
