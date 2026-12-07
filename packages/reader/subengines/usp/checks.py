"""고를 이유(단계 코드 why)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

from ... import reader as common


def named(data: dict) -> list[dict]:
    """AI 답의 고를 이유 가운데 text가 있는 것."""
    return [r for r in data.get("reasons") or [] if isinstance(r, dict) and (r.get("text") or "").strip()]


# common.problems가 정해진 차례로 불러요 (맨 앞 까닭이 화면 말이 돼서 차례가 곧 결과예요)
def check_some(reasons: list[dict]) -> list[str]:
    out = []
    if not reasons:
        out.append("reasons가 비었어요. 고를 이유를 하나 이상 내 주세요")
    return out


def build(data: dict, ctx: common.Ctx) -> list[dict]:
    """AI 답 → 결과의 reasons. 걸린 이유는 빼고, 숫자·지역은 비우고, 출처를 달아요."""
    reasons = []
    for r in data.get("reasons") or []:
        text = ctx.blank(common.cut((r or {}).get("text"), 60)) if isinstance(r, dict) else ""
        if not text or common.bad_words(text, ctx):
            continue
        q = (r.get("quote") or "").strip()
        good = bool(q) and common.in_guide(q, ctx.guide)
        reasons.append({"text": text, "source": "guide" if good else "guess", "quote": common.cut(q, 300) if good else None})
    reasons = reasons[:3]
    return reasons
