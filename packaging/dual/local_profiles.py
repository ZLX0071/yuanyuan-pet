"""Only copied to local dual Mac builds. Never install bundled packs in the personal profile."""
import argparse
from pathlib import Path

from .engine.outfit import RIG


class LocalProfiles:
    def __init__(self, community: Path, argv: list[str]):
        self.community = community
        self.personal = community.with_name("YuanyuanPet")
        self.choice = community / "data" / "local-pet-profile"
        self.curly = self.personal / "pets" / RIG
        self.corgi = community / "pets" / RIG
        parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        parser.add_argument("--pack", type=Path)
        selected = parser.parse_known_args(argv)[0].pack
        if selected is not None:
            self.active = self.personal if selected.parent == self.personal / "pets" else community
            return
        try:
            previous = self.choice.read_text(encoding="utf8").strip()
        except (OSError, UnicodeError):
            previous = ""
        self.active = (self.personal if previous != "community" and
                       (self.curly / "manifest.json").is_file() else community)

    def remember(self):
        tmp = self.choice.with_suffix(".tmp")
        tmp.write_text("personal" if self.active == self.personal else "community", encoding="utf8")
        tmp.replace(self.choice)

    def choices(self, selected):
        for label, path in (("缘缘 · 白色卷毛", self.curly), ("杏仁 · 柯基", self.corgi)):
            if (path / "manifest.json").is_file():
                yield label, selected == path, path

    def configure_pet(self, selected, pack):
        if selected == self.corgi:
            pack.name = "杏仁"
            if pack.personality and isinstance(pack.personality.get("prompt"), str):
                pack.personality["prompt"] = pack.personality["prompt"].replace("你是缘缘", "你是杏仁")

    def ai_config(self, selected, smoke):
        if (not smoke and selected == self.curly and
                self.personal == Path.home() / "Library/Application Support/YuanyuanPet"):
            from .ai.work_service import work_config
            return work_config()
        return None
