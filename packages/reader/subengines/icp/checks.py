"""읽을 사람(단계 코드 who)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

from ... import reader as common


def who_guess(text: str, ctx: common.Ctx) -> str | None:
    """가이드에 없는 나이·성별 말 (가이드에 적혀 있으면 써도 돼요)."""
    return next((m.group() for m in common.WHO_WORDS.finditer(text or "") if m.group() not in ctx.guide), None)


def named(data: dict) -> list[dict]:
    """AI 답의 읽을 사람 가운데 who가 있는 것."""
    return [r for r in data.get("readers") or [] if isinstance(r, dict) and (r.get("who") or "").strip()]


# 아래 check_* 는 common.problems가 정해진 차례로 불러요 (맨 앞 까닭이 화면 말이 돼서 차례가 곧 결과예요)
def check_some(readers: list[dict]) -> list[str]:
    out = []
    if not readers:
        out.append("readers가 비었어요. 읽을 사람을 하나 이상 내 주세요")
    return out


def check_who(readers: list[dict], ctx: common.Ctx) -> list[str]:
    """읽을 사람에 든 가이드에 없는 나이·성별 말."""
    out = []
    for r in readers:
        if any(who_guess(r.get(k) or "", ctx) for k in ("who", "situation", "when", "wants")):
            out.append(f"{common.FACT}readers에 가이드에 없는 나이·성별 말이 있어요: 상황으로 다시 써 주세요")
            break
    return out


def build(data: dict, ctx: common.Ctx) -> list[dict]:
    """AI 답 → 결과의 readers. 걸린 사람은 빼고, 숫자·지역은 비우고, 출처를 달아요."""
    readers = []
    for r in data.get("readers") or []:
        if not isinstance(r, dict) or not (r.get("who") or "").strip():
            continue
        item = {k: ctx.blank(common.cut(r.get(k), 60 if k in ("who", "when", "alternative") else 80)) for k in ("who", "situation", "when", "wants", "alternative")}
        if any(common.bad_words(v, ctx, k in common.READER_SIDE) for k, v in item.items()) or any(who_guess(item[k], ctx) for k in ("who", "situation", "when", "wants")):
            continue
        q = (r.get("quote") or "").strip()
        good = bool(q) and common.in_guide(q, ctx.guide)
        readers.append({**item, "source": "guide" if good else "guess", "quote": common.cut(q, 300) if good else None})
    readers = sorted(readers, key=lambda r: r["source"] != "guide")[:3]       # 가이드가 정해 준 사람이 먼저예요 (가이드가 먼저)
    return readers
