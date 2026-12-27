"""奶油卷毛坐姿小动作。保留原帧索引，以便缩放后仍能匹配配饰。"""

GESTURES = {"stretch": "伸个懒腰", "sniff": "抬头闻闻", "peek": "探头张望"}

# 姿势、帧号、停留毫秒。动作以坐姿收尾，不触发行走位移或互动奖励。
CLIPS = {
    "stretch": (
        ("settle", 0, 135), ("settle", 1, 250), ("settle", 2, 180),
        ("excited", 0, 670), ("settle", 2, 310), ("settle", 1, 180),
        ("idle", 1, 110), ("idle", 0, 190),
    ),
    "sniff": (
        ("pet", 1, 135), ("pet", 2, 145), ("pet", 0, 175),
        ("pet", 3, 290), ("pet", 0, 155), ("pet", 3, 410),
        ("pet", 0, 200), ("pet", 2, 125), ("pet", 1, 120), ("idle", 0, 200),
    ),
    "peek": (
        ("look", 1, 130), ("look", 2, 145), ("look", 3, 320),
        ("rise", 2, 160), ("rise", 3, 410), ("rise", 2, 170),
        ("look", 2, 310), ("look", 1, 145), ("idle", 1, 110),
        ("idle", 2, 100), ("idle", 1, 110), ("idle", 0, 170),
    ),
}


def available_gestures(pack, pixmaps):
    if pack.path.name != "yuanyuan-silk":
        return ()
    return tuple(key for key, steps in CLIPS.items()
                 if all(index < len(pixmaps.get(name, ())) for name, index, _ in steps))
