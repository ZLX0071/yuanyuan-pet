"""在临时目录检查 1.4 首次迁移和后续切换，不启动桌宠或读取个人配置。"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION

from yuanyuan.app import APP_VERSION, PACK_LABELS, SILK_PACK, _default_pack, _remember_pack, _size_key
from yuanyuan.config import load_config, save_section
from yuanyuan.life.save import Save


def check(root: Path) -> None:
    assert APP_VERSION == ("2.0.2" if EDITION.community else "2.0.1") and SILK_PACK == "yuanyuan-silk"
    assert PACK_LABELS[SILK_PACK] == ("缘缘 · 杏仁柯基" if EDITION.community else "缘缘 · 奶油卷毛")
    silk, classic, studio, custom = [root / name for name in
                                    (SILK_PACK, "yuanyuan", "yuanyuan-3d", "my-pet")]
    all_packs = [custom, classic, studio, silk]
    assert _default_pack([], {}) is None
    assert _default_pack(all_packs, {}) == silk
    assert _default_pack(all_packs, {"last_pack": "removed"}) == silk
    assert _default_pack(all_packs, {"last_pack": custom.name}) == custom
    assert _default_pack([classic, studio], {"last_pack": classic.name}) == classic
    assert _default_pack([custom], {"last_pack": silk.name}) == custom

    cfg = root / "config.json"
    save_section(cfg, "dnd", {"enabled": True})
    for old in (classic, studio):
        save_section(cfg, "ui", {"last_pack": old.name, "seen_studio": True, "extra": 7})
        assert _default_pack(all_packs, load_config(cfg)["ui"]) == silk
        _remember_pack(cfg, silk.name, silk_available=True)
        assert _default_pack(all_packs, load_config(cfg)["ui"]) == silk
        # 用户主动切换回旧版后，下一次启动必须保留此选择。
        _remember_pack(cfg, old.name, silk_available=True)
        assert _default_pack(all_packs, load_config(cfg)["ui"]) == old
        assert load_config(cfg)["ui"]["extra"] == 7
        assert load_config(cfg)["dnd"]["enabled"]
    save_section(cfg, "ui", {})
    _remember_pack(cfg, classic.name, silk_available=False)
    assert _default_pack(all_packs, load_config(cfg)["ui"]) == silk

    db = Save(root / "pet-缘缘.db")
    try:
        db.set("scale", .42)
        db.set("scale_studio", .23)
        assert db.get(_size_key(silk.name)) == db.get(_size_key(studio.name)) == .23
        assert db.get(_size_key(classic.name)) == .42
        assert _size_key(custom.name) == "scale"
    finally:
        db.close()
    print("✓ 1.4 新装、升级、手动切回、其他宠物、缺包回退、偏好和体型继承")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
