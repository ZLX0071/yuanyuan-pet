"""Verify the clean candidate in isolation, without reading personal data."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.ai.provider import load_ai_config
from yuanyuan.autostart import RUN_NAME
from yuanyuan.profile import EDITION
from yuanyuan.runtime_paths import community_pack, install_pets, profile_root
from yuanyuan.content.pack_loader import load_pack
from yuanyuan.content.pack_export import export_pack_zip
from yuanyuan.content.pack_import import import_pack_zip


def inventory(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def run(tmp):
    assert EDITION.kind == "community" and EDITION.version == "2.0.2"
    assert not any((ROOT / "src/yuanyuan" / name).exists() for name in
                   ("ai/local_endpoint.py", "ai/work_service.py", "local_profiles.py"))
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
    # A second installation must use the new model without modifying RC1 or user packs.
    profile = tmp / "upgrade" / "pets"
    for key in ("yuanyuan-silk", "custom"):
        folder = profile / key
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text('{"note":"keep original"}', encoding="utf8")
    before = inventory(profile)
    for _ in range(2):
        install_pets(pets, profile)
        assert community_pack(profile / "yuanyuan-silk", profile, pets) == pets / "yuanyuan-silk"
        assert community_pack(profile / "custom", profile, pets) == profile / "custom"
        external = tmp / "other" / "yuanyuan-silk"
        assert community_pack(external, profile, pets) == external
        after = inventory(profile)
        assert all(after.get(key) == digest for key, digest in before.items())
    # Reproduce the menu's --pack relaunch with a stale profile copy.
    # Its placeholder manifest cannot load, so success requires the bundled rig.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("YUANYUAN_", "PYTHONPATH"))}
    env.update(YUANYUAN_RC_PROFILE=str(profile.parent), QT_QPA_PLATFORM="offscreen", PYTHONUTF8="1")
    for key in ("demo-blob", "yuanyuan-silk", None):
        args = ["--pack", str(profile / key)] if key else []
        subprocess.run([sys.executable, str(ROOT / "main.py"), *args, "--smoke", "1.1", "--fast-life", "0"],
                       env=env, cwd=ROOT, timeout=60, check=True)
        config = json.loads((profile.parent / "data/config.json").read_text(encoding="utf8"))
        assert config["ui"]["last_pack"] == (key or "yuanyuan-silk")
    assert (profile.parent / "data/pet-缘缘.db").is_file()
    after = inventory(profile)
    assert all(after.get(k) == v for k, v in before.items())
    print("✓ RC1 缓存保留、菜单切换与重启使用内置三维素材、其他自定义包路径保留")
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
