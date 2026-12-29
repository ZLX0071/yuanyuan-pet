"""长期记忆（P1-1）：对话历史溢出时 LLM 摘要成"她记得的事实"，注入人格。

策略：chat_history 超过阈值（20 条）→ 把最旧一段（10 条）摘要为 ≤5 条事实
→ 存 memory_facts（上限 30 条，FIFO）→ 系统提示词注入最近 8 条。
摘要失败时保留原文以便重试，聊天窗口最多保留 40 条。
"""

from __future__ import annotations

from contextlib import nullcontext

HISTORY_THRESHOLD = 20   # 超过即触发摘要
SEGMENT = 10             # 每次摘要的条数
MAX_FACTS = 30
INJECT_TOP = 8

_SUMMARY_SYS = (
    "把下面这段主人和桌宠缘缘的对话，提炼成不超过 5 条'值得记住的事实'（每条 25 字内）。"
    "只记关于主人的稳定信息：喜好/习惯/重要的事/养了什么/重要日期。"
    "输出 JSON 数组，如 [\"主人喜欢喝美式\", ...]。没有值得记的就输出 []。"
)


ENABLED = "ai_summary.v1"


def history_rows(save):
    raw = save.get("chat_history")
    if not isinstance(raw, list):
        return []
    return [{"role": m["role"], "content": m["content"]} for m in raw
            if isinstance(m, dict) and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)]


def facts_saved(save):
    raw = save.get("memory_facts")
    return [f for f in raw if isinstance(f, str)] if isinstance(raw, list) else []


def snapshot(save):
    return save.get(ENABLED, True) is True, facts_saved(save), history_rows(save)


def summarize_segment(provider, segment: list[dict]) -> list[str] | None:
    """把一段对话摘要为事实列表；失败时保留原文，区别于成功返回空摘要。"""
    convo = "\n".join(f"{m['role']}: {m['content']}" for m in segment)
    try:
        reply, _ = provider.chat([
            {"role": "system", "content": _SUMMARY_SYS},
            {"role": "user", "content": convo[:4000]},
        ])
    except Exception:
        return None
    import json
    import re
    if not isinstance(reply, str):
        return None
    m = re.search(r"\[.*\]", reply, re.S)
    if not m:
        return None
    try:
        facts = json.loads(m.group(0))
    except (ValueError, RecursionError):
        return None
    return [str(f)[:60] for f in facts if isinstance(f, (str, int, float)) and str(f).strip()][:5]


def maintain(save, provider, *, lock=None, allowed=lambda: True) -> list[str]:
    """Network calls never hold the archive lock. Preserve concurrently appended rows."""
    guard = lock if lock is not None else nullcontext()
    with guard:
        if not allowed():
            return []
        enabled, facts, history = snapshot(save)
    if not enabled or len(history) < HISTORY_THRESHOLD or provider is None:
        return []
    segment = history[:SEGMENT]
    new_facts = summarize_segment(provider, segment)
    with guard:
        if new_facts is None or not allowed():
            return []
        active, current_facts, current = snapshot(save)
        if not active or current_facts != facts or current[:SEGMENT] != segment:
            return []
        changes = {"chat_history": current[SEGMENT:]}
        if new_facts:
            changes["memory_facts"] = (facts + new_facts)[-MAX_FACTS:]
        save.set_many(changes)
        return new_facts


def inject_block(save) -> str:
    if save.get(ENABLED, True) is not True:
        return ""
    facts = facts_saved(save)[-INJECT_TOP:]
    if not facts:
        return ""
    lines = "\n".join(f"- {f}" for f in facts)
    return f"\n你长期记得关于主人的这些事（自然地用，别一次全背出来）：\n{lines}"
