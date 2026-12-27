"""奶油卷毛坐姿小动作。保留原帧索引，以便缩放后仍能匹配配饰。"""

GESTURES = {
    "stretch": "伸个懒腰", "sniff": "抬头闻闻", "peek": "探头张望",
    "thanks": "抬爪道谢", "wave": "挥爪招呼", "nap": "趴下眯眯", "nuzzle": "歪头蹭蹭",
    "savor": "眯眼回味",
    "comfort": "靠着陪你", "greet": "探头迎你", "celebrate": "开心撒欢",
}

# 姿势、帧号、停留毫秒。动作以坐姿收尾，不触发行走位移或互动奖励。
EXPRESSIONS = {"comfort": "quiet", "greet": "curious", "celebrate": "joy"}
CLIPS = {
    "comfort": (
        ("pet", 4, 180), ("pet", 5, 470), ("pet", 4, 160),
        ("idle", 1, 100), ("idle", 2, 290), ("idle", 1, 110),
        ("settle", 0, 160), ("settle", 1, 200), ("settle", 2, 200),
        ("settle", 3, 540), ("settle", 4, 1050), ("settle", 3, 440),
        ("settle", 2, 230), ("settle", 1, 210), ("idle", 0, 460),
    ),
    "greet": (
        ("look", 1, 130), ("look", 2, 150), ("look", 3, 470),
        ("look", 2, 140), ("look", 1, 115), ("idle", 0, 165),
        ("idle", 4, 150), ("shake", 2, 180), ("shake", 1, 140),
        ("shake", 0, 300), ("shake", 1, 190), ("shake", 0, 400),
        ("shake", 1, 155), ("shake", 2, 145), ("idle", 4, 160),
        ("idle", 1, 95), ("idle", 2, 120), ("idle", 1, 95), ("idle", 0, 300),
    ),
    "celebrate": (
        ("excited", 1, 170), ("excited", 2, 130), ("excited", 3, 290),
        ("settle", 2, 125), ("excited", 0, 425), ("settle", 2, 120),
        ("excited", 3, 215), ("settle", 2, 135), ("excited", 0, 540),
        ("settle", 2, 180), ("settle", 1, 145), ("pet", 4, 120),
        ("pet", 1, 95), ("pet", 2, 115), ("pet", 0, 135), ("pet", 3, 460),
        ("pet", 0, 130), ("pet", 2, 110), ("pet", 1, 100), ("idle", 0, 260),
    ),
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


# Keep the anticipation and recovery identical. The middle 1.51 seconds
# can change even during a greeting without changing its end time.
_HELLO = {
    "pet": (("pet", 4, 150), ("pet", 5, 400), ("pet", 4, 140),
            ("pet", 1, 140), ("pet", 2, 180), ("pet", 0, 350), ("pet", 2, 150)),
    "play_ball": (("settle", 1, 145), ("settle", 2, 135), ("excited", 0, 405),
                  ("settle", 2, 140), ("excited", 0, 375), ("settle", 2, 160),
                  ("settle", 1, 150)),
    "shake": (("shake", 2, 140), ("shake", 1, 185), ("shake", 0, 835),
              ("shake", 1, 185), ("shake", 2, 165)),
}
_GREETINGS = {k: CLIPS["greet"][:7] + middle + CLIPS["greet"][14:]
              for k, middle in _HELLO.items()}


def greeting(manner, pixmaps):
    if manner.established and manner.style in _GREETINGS:
        steps = _GREETINGS[manner.style]
        if all(index < len(pixmaps.get(name, ())) for name, index, _ in steps):
            return steps
    return CLIPS["greet"]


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
