"""可写的本机存档与只读程序资源分开。"""
from pathlib import Path
from yuanyuan.profile import EDITION
import shutil
import tempfile


def profile_root(source, platform, frozen, env):
    override = env.get(EDITION.env("PROFILE"))
    if override:
        return Path(override).resolve()
    if frozen and platform == "darwin":
        return Path.home() / "Library" / "Application Support" / EDITION.directory
    if frozen and platform == "win32":
        # 旧便携包保留原地读写。新程序安装在只读目录时无需管理员权限。
        if not EDITION.community and ((source / "data").is_dir() or (source / "portable.flag").is_file()):
            return source
        local = env.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / EDITION.directory
    return source


def community_pack(selected, profile_pets, bundled_pets):
    """Use the current bundled artwork without overwriting the RC1 copy."""
    if EDITION.community and selected == profile_pets / "yuanyuan-silk":
        return bundled_pets / "yuanyuan-silk"
    return selected


def install_pets(bundled, target):
    if not bundled.is_dir() or bundled.resolve() == target.resolve():
        return
    target.mkdir(parents=True, exist_ok=True)
    for folder in bundled.iterdir():
        destination = target / folder.name
        if not (folder / "manifest.json").is_file() or destination.exists():
            continue
        # 先在同一磁盘复制，防止中断后留下半个宠物包。
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".pet-") as staging:
            ready = Path(staging) / folder.name
            shutil.copytree(folder, ready)
            try:
                ready.rename(destination)
            except OSError:
                if not destination.is_dir():
                    raise
