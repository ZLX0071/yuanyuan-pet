"""奶油卷毛坐姿小动作。保留原帧索引，以便缩放后仍能匹配配饰。"""

GESTURES = {
    "stretch": "伸个懒腰", "sniff": "抬头闻闻", "peek": "探头张望",
    "thanks": "抬爪道谢", "wave": "挥爪招呼", "nap": "趴下眯眯", "nuzzle": "歪头蹭蹭",
    "savor": "眯眼回味",
}

# 姿势、帧号、停留毫秒。动作以坐姿收尾，不触发行走位移或互动奖励。
CLIPS = {
    "thanks": (
        ("idle", 1, 110), ("idle", 2, 195), ("idle", 1, 105), ("idle", 4, 140),
        ("shake", 2, 130), ("shake", 1, 145), ("shake", 0, 480),
        ("shake", 1, 120), ("shake", 2, 170), ("idle", 5, 235),
        ("idle", 4, 120), ("idle", 0, 200),
    ),
    "savor": (
        ("pet", 6, 170), ("pet", 1, 135), ("pet", 2, 160), ("pet", 0, 310),
        ("pet", 3, 365), ("pet", 0, 145), ("pet", 2, 165), ("idle", 2, 310),
        ("idle", 1, 115), ("idle", 0, 150),
    ),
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
    "wave": (
        ("idle", 4, 155), ("shake", 2, 230), ("shake", 1, 130),
        ("shake", 0, 250), ("shake", 1, 180), ("shake", 0, 320),
        ("shake", 1, 155), ("idle", 1, 125), ("idle", 0, 180),
    ),
    "nap": (
        ("idle", 1, 150), ("settle", 1, 145), ("settle", 2, 185),
        ("settle", 3, 320), ("settle", 4, 900), ("settle", 3, 340),
        ("settle", 2, 175), ("settle", 1, 140), ("idle", 0, 200),
    ),
    "nuzzle": (
        ("pet", 4, 125), ("pet", 5, 275), ("pet", 4, 130),
        ("pet", 1, 115), ("pet", 2, 185), ("pet", 0, 420),
        ("pet", 2, 155), ("pet", 1, 115), ("pet", 6, 270), ("idle", 0, 160),
    ),
}


def available_gestures(pack, pixmaps):
    if pack.path.name != "yuanyuan-silk":
        return ()
    return tuple(key for key, steps in CLIPS.items()
                 if all(index < len(pixmaps.get(name, ())) for name, index, _ in steps))


def idle_timing(timeline, cycle):
    """Vary neutral holds without cutting a blink or stretching the loop."""
    if cycle <= 0:
        return timeline
    pauses = [i for i, (frame, duration) in enumerate(timeline) if frame == 0 and duration >= 1200]
    if len(pauses) < 2:
        return timeline
    # A deterministic seed per loop keeps repaints and carried-toy poses in sync.
    from random import Random
    rng = Random(cycle)
    result = list(timeline)
    for left, right in zip(pauses, pauses[1:]):
        delta = rng.randint(-320, 320)
        result[left] = (0, result[left][1] + delta)
        result[right] = (0, result[right][1] - delta)
    return result
