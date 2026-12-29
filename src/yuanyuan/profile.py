"""Distribution settings fixed at build time, never selected by user input."""
from dataclasses import dataclass

from ._edition import KIND, REVISION


@dataclass(frozen=True)
class EditionProfile:
    kind: str
    version: str
    build: str
    stage: str
    app_name: str
    bundle: str

    @property
    def dual(self):
        return self.kind == "dual"

    @property
    def community(self):
        """Both the preview and the dual app ship community artwork."""
        return self.kind != "personal"

    @property
    def directory(self):
        return "YuanyuanPetCommunity" if self.community else "YuanyuanPet"

    @property
    def label(self):
        return "杏仁柯基" if self.community else "奶油卷毛"

    @property
    def packs(self):
        public = ("bunny-blob", "demo-blob", "orange-blob", "yuanyuan-silk")
        return public if self.community else (*public, "yuanyuan", "yuanyuan-newyear", "yuanyuan-princess")

    def env(self, key):
        return ("YUANYUAN_RC_" if self.community else "YUANYUAN_") + key


PROFILES = {
    "personal": EditionProfile("personal", "2.0.1", "201", "第八阶段", "缘缘桌宠", "缘缘桌宠.app"),
    "community": EditionProfile("community", "2.0.2", "20202", "RC2 杏仁柯基 3D",
                                "缘缘桌宠·社区预览", "缘缘桌宠-社区预览.app"),
    "dual": EditionProfile("dual", "2.0.2", "20205", "本机双宠", "缘缘桌宠·本机双宠", "缘缘桌宠.app"),
}
EDITION = PROFILES[KIND]
