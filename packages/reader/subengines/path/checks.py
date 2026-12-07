"""들어오는 길(단계 코드 path)의 코드. AI를 쓰지 않아요. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

from ... import reader as common

NO_WORDS = "가이드에 키워드가 없어요. 넣고 싶은 키워드를 적어 주세요"


def search_words(conditions: dict, keywords: list[str] | None) -> list[dict]:
    """검색 고리의 낱말: 가이드의 제목·본문 키워드 항목, 그다음 블로거가 준 키워드. AI는 만들지 않아요."""
    out: list[dict] = []
    for c in conditions.get("conditions") or []:
        if c.get("type") in ("title_keyword", "keyword_count"):
            for w in (c.get("params") or {}).get("keywords") or []:
                if isinstance(w, str) and w.strip():
                    out.append({"word": common.cut(w, 40), "source": "guide"})
    out += [{"word": common.cut(w, 40), "source": "blogger"} for w in keywords or [] if isinstance(w, str) and w.strip()]
    seen, words = set(), []
    for w in out:
        if common.squeeze(w["word"]) not in seen:
            seen.add(common.squeeze(w["word"]))
            words.append(w)
    return words[:20]


def build(ctx: common.Ctx) -> dict:
    """결과의 search. 낱말은 Ctx가 search_words로 미리 정해 둔 것이에요."""
    return {"words": ctx.words, "note": None if ctx.words else NO_WORDS}
