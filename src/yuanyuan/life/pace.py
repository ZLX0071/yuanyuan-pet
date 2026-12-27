"""User-selected social pace. No extra interaction log or model context."""
from datetime import timedelta
from . import journal

KEY = "company_pace.v1"
MODES = {
    "normal": ("日常", "偶尔来邀玩，回来时打招呼。连续两次没回应，就多等一会儿。"),
    "light": ("少打扰", "普通邀玩和迎接至少各隔两小时。约好的回访仍有机会送达。"),
    "gesture": ("只做动作", "迎接时只挥爪，不主动邀玩、求助或搭话。约好的回访可在聊天里查看。"),
}


def read_pace(save):
    raw = save.get(KEY, "normal")
    return raw if isinstance(raw, str) and raw in MODES else "normal"


def encore(book):
    """One replayable interaction from yesterday, read only on explicit request."""
    if not book.enabled:
        return "", "日记已暂停，先把过去的小事收好。", ""
    day = (journal._today() - timedelta(days=1)).isoformat()
    row = book.days.get(day, {})
    choices = (
        ("play_ball", "昨天我们一起玩了球。", "再玩一局"),
        ("shake", "昨天你的手碰到了我的小爪子。", "再握握手"),
        ("pet", "昨天你摸了摸我的头。", "摸摸头"),
        ("stroke", "昨天你轻轻摸过我的脸颊。", "摸摸头"),
    )
    kind, story, label = max(choices, key=lambda item: row.get(item[0], 0))
    if row.get(kind):
        return ("pet" if kind == "stroke" else kind), story, label
    return "", "今天想从哪里开始？摸摸头，或陪我玩一会儿吧。", ""
