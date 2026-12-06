"""들어오는 길(단계 코드 path)의 코드. AI를 쓰지 않아요. 2026-12-05에 ai/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(ai/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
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


READER_FIELDS = ("who", "situation", "wants", "quote")     # 대안(alternative)은 그 사람이 대신 고를 것이라 보지 않아요


def ties(result: dict, guide: str) -> list[dict]:
    """검색어마다 이어지는 읽을 사람과 찾는 때 (2026-12-06, #178). 검색어는 result의 search.words 그대로예요 (새로 만들지 않아요).

    - 읽을 사람: 검색어 낱말이 그 사람의 누구·상황·궁금한 것·가이드 인용에 가장 많이 나오는 사람이에요. 같으면 앞사람(고른 사람)이에요.
      겹치는 낱말이 없으면 None이에요 (억지로 잇지 않아요). reader_by는 그 사람이 가이드 문장으로 확인됐으면 guide, 아니면 guess예요.
    - 찾는 때: PromReader의 찾는 때 규칙을 이 검색어 하나에 다시 써요. AI가 가이드 문장으로 뒤집었으면 그 문장을 같이 둬요.
    아직 결과(search)에는 넣지 않아요. 연결 형식에 칸이 없어서예요.
    """
    from ... import draft, promreader
    pr = result.get("promreader") or {}
    axis = next((a for a in pr.get("axes") or [] if a.get("axis") == "time"), {})
    ai = {"time": axis.get("side"), "time_quote": axis.get("quote")} if axis.get("by") == "ai" else {}
    ind = pr.get("industry") or {"kind": promreader.OTHER[0], "meet": "visit"}
    readers = result.get("readers") or []
    seen = [common.squeeze(" ".join(r.get(k) or "" for k in READER_FIELDS)) for r in readers]
    out = []
    for w in (result.get("search") or {}).get("words") or []:
        parts = list(dict.fromkeys(draft.title_words(w["word"])))
        shared = [[p for p in parts if p in text] for text in seen]
        best = max(range(len(readers)), key=lambda i: (len(shared[i]), -i), default=None)
        if best is not None and not shared[best]:
            best = None
        r = readers[best] if best is not None else {}
        by = None if best is None else "guide" if r.get("source") == "guide" and common.in_guide(r.get("quote") or "", guide) else "guess"
        time = next(a for a in promreader.axes(ind, {}, guide, [w["word"]], "", ai) if a["axis"] == "time")
        out.append({"word": w["word"], "source": w["source"], "reader": best, "reader_by": by,
                    "shared": shared[best] if best is not None else [],
                    "time": time["side"], "time_by": time["by"], "time_why": time["say"], "time_quote": time["quote"]})
    return out
