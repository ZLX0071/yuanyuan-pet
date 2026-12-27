"""本地纪念册。只根据同一天发生过的互动组句，不推断先后、时长或情绪。"""
from datetime import date

LIMIT = 24
BONDS = {"close": "亲密伙伴", "soul": "心有灵犀"}


def bond_at(value):
    return "soul" if value >= 80 else "close" if value >= 40 else ""


# Stored identifiers are stable. Neither generated text nor counts are archived.
SCENES = {
    "close": ("pet", "亲密伙伴", "那天我们成了亲密伙伴，我想再靠近你一点。"),
    "soul": ("shake", "心有灵犀", "那天我们达到了「心有灵犀」，真想和你碰个爪。"),
    "team": ("play_ball", "球场搭档", "我们一起玩了球，还碰了碰手和小爪子。"),
    "rest": ("pet", "一动一静", "那天有追着跑的小球，也有你温柔的摸摸。"),
    "study": ("focus", "专心和撒娇", "你完成了专注，也抽空摸了摸我。"),
    "break": ("play_ball", "忙里偷闲", "你完成了专注，还陪我玩了球。"),
    "bowls": ("care", "两只满满的小碗", "你给我添了粮，也添了水。"),
    "fetch": ("play_ball", "小球的邀请", "那天我来找你，我们还一起玩了球。"),
    "together": ("shake", "接住我的邀请", "那天我来找你，你也回应了我。"),
    "play_ball": ("play_ball", "我们的小球", "那天我们一起玩了球。再来一局吗？"),
    "pet": ("pet", "掌心的温度", "你摸了摸我的头，我还想再蹭蹭。"),
    "stroke": ("pet", "轻轻蹭一蹭", "你轻轻抚过我的脸颊。"),
    "shake": ("shake", "小爪子的约定", "那天我们握了手，你的手和我的爪子刚好一对。"),
    "focus_done": ("focus", "安静的搭档", "你完成了专注，我也想陪你歇一歇。"),
    "feed": ("care", "开饭啦", "你喂我吃了饭。"),
    "drink": ("care", "咕嘟咕嘟", "你喂我喝了水。"),
    "bath": ("care", "蓬松的一天", "你帮我洗了澡，我又变回小白云。"),
    "food_refill": ("care", "小饭盆", "你帮我添好了粮。"),
    "water_refill": ("care", "亮晶晶的水", "你给我的小碗添了水。"),
}


def read_pins(raw, today):
    pins = {}
    for day, scene in raw.items():
        if not isinstance(day, str) or not isinstance(scene, str) or scene not in SCENES:
            continue
        try:
            stamp = date.fromisoformat(day)
        except ValueError:
            continue
        if stamp.isoformat() == day and stamp <= today:
            pins[day] = scene
            if len(pins) == LIMIT:
                break
    return pins


def scene_for(row, replied):
    touch = "stroke" in row or "pet" in row
    if "play_ball" in row:
        if "shake" in row:
            return "team"
        if touch:
            return "rest"
        if "focus_done" in row:
            return "break"
        if replied:
            return "fetch"
    if "focus_done" in row and touch:
        return "study"
    if "water_refill" in row and "food_refill" in row:
        return "bowls"
    return "together" if replied else max(row, key=row.get)


def album(journal):
    """Rolling highlights, with the chosen scene frozen on pinned days."""
    return album_from_snapshot(journal.data)


def album_from_snapshot(data):
    """Use the very same dates as the day cards, even across midnight."""
    result = {}
    seen = set()
    for n, (day, row) in enumerate(sorted(data["days"].items()), 1):
        scene = data.get("growth", {}).get(day) or scene_for(row, day in data["replies"])
        if n in (3, 7, 14, 30, 60, 90):
            result[day] = (scene, f"日记里的第 {n} 天")
        elif scene not in seen:
            result[day] = (scene, "")
        seen.add(scene)
    for day, scene in data.get("pins", {}).items():
        previous, tag = result.get(day, (None, ""))
        if previous in BONDS and previous != scene:
            tag = "成为" + BONDS[previous]
        result[day] = (scene, tag)
    return result


def remember(journal, bond=None):
    if not journal.enabled:
        return "记忆暂停啦。你仍然可以在陪伴日记里翻看纪念册。"
    entries = album(journal)
    if bond:
        growth = journal.data.get("growth", {})
        days = [day for day, (scene, _) in entries.items()
                if BONDS.get(scene) == bond or BONDS.get(growth.get(day)) == bond]
        if not days:
            return f"纪念册里没有「{bond}」的日期，我不想猜错。"
        stamp = date.fromisoformat(min(days))
        return f"{stamp.year} 年 {stamp.month} 月 {stamp.day} 日，我们的关系变成了「{bond}」。"
    if not entries:
        return "纪念册还是空的。要不要和我握个手，留下一件小事？"
    day = max(journal.pins or entries)
    scene, milestone = entries[day]
    stamp = date.fromisoformat(day)
    prefix = f"{stamp.year} 年 {stamp.month} 月 {stamp.day} 日"
    if milestone:
        prefix += "，" + milestone
    return prefix + "。" + SCENES[scene][2]
