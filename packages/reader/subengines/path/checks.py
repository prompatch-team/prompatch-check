"""들어오는 길(단계 코드 path)의 코드. AI를 쓰지 않아요. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

from packages.draft import draft

from ... import reader as common

NO_WORDS = "가이드에 키워드가 없어요. 넣고 싶은 키워드를 적어 주세요"


def search_words(conditions: dict, keywords: list[str] | None) -> list[dict]:
    """검색 고리의 낱말: 가이드의 제목·본문 키워드 항목, 그다음 블로거가 준 키워드. AI는 만들지 않아요."""
    out: list[dict] = []
    for c in conditions.get("conditions") or []:
        if c.get("type") in ("title_keyword", "keyword_count"):
            for w in (c.get("params") or {}).get("keywords") or []:
                if isinstance(w, str) and w.strip() and not draft.blank_word(w):      # 이름 자리("매장명")는 검색어가 아니에요 (2026-12-10 감사)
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


def parts(word: str) -> list[str]:
    """겹침을 볼 검색어 낱말. 흔한 낱말(글 종류 말, '되는'·'좋은' 같은 꾸밈말)은 빼요."""
    from packages.draft import draft
    # ponytail: 끝 글자 '는·은'으로 꾸밈말을 거르는 단순한 막이예요. 이름이 '은'으로 끝나 빠지는 일이 잦으면 낱말 목록으로 바꿔요
    return [p for p in dict.fromkeys(draft.title_words(word)) if p not in draft.TITLE_FRAME and p[-1] not in "는은"]


def ties(result: dict, guide: str) -> list[dict]:
    """검색어마다 이어지는 읽을 사람과 찾는 때 (2026-12-06, #178). 검색어는 result의 search.words 그대로예요 (새로 만들지 않아요).

    - 읽을 사람: 검색어 낱말이 그 사람의 누구·상황·궁금한 것·가이드 인용에 가장 많이 나오는 사람이에요. 같으면 앞사람(고른 사람)이에요.
      겹치는 낱말이 없으면 None이에요 (억지로 잇지 않아요). reader_by는 그 사람이 가이드 문장으로 확인됐으면 guide, 아니면 guess예요.
    - 찾는 때: 카드(PromReader)의 찾는 때를 그대로 써요. 검색어 하나에 규칙을 다시 쓰면 지역·끼니 말이 없는 검색어만 저장으로 뒤집혀요.
      time_from은 근거예요: guide(AI가 가이드 문장으로 정함, 그 문장을 둬요), word(이 검색어에 지역·끼니 말이 있음), card(카드를 따름).
      지금 규칙에서는 카드와 다르게 정할 분명한 근거가 없어요: 가이드 문장이 가장 세고, 받아서 쓰는 것·미리 알아보는 업종은 낱말보다 앞서요.
    아직 결과(search)에는 넣지 않아요. 연결 형식에 칸이 없어서예요.
    """
    from ... import promreader
    pr = result.get("promreader") or {}
    axis = next((a for a in pr.get("axes") or [] if a.get("axis") == "time"), {})
    ind = pr.get("industry") or {"kind": promreader.OTHER[0], "meet": "visit"}
    by_word = ind.get("meet") == "visit" and ind.get("kind") not in promreader.SAVE_KINDS and axis.get("side") == "now"
    readers = result.get("readers") or []
    seen = [common.squeeze(" ".join(r.get(k) or "" for k in READER_FIELDS)) for r in readers]
    out = []
    for w in (result.get("search") or {}).get("words") or []:
        shared = [[p for p in parts(w["word"]) if p in text] for text in seen]
        best = max(range(len(readers)), key=lambda i: (len(shared[i]), -i), default=None)
        if best is not None and not shared[best]:
            best = None
        r = readers[best] if best is not None else {}
        by = None if best is None else "guide" if r.get("source") == "guide" and common.in_guide(r.get("quote") or "", guide) else "guess"
        cue = by_word and bool(promreader.rules.REGION.search(w["word"]) or promreader.MEAL.search(w["word"]))
        time_from = "guide" if axis.get("by") == "ai" else "word" if cue else "card"
        out.append({"word": w["word"], "source": w["source"], "reader": best, "reader_by": by,
                    "shared": shared[best] if best is not None else [],
                    "time": axis.get("side"), "time_from": time_from, "time_quote": axis.get("quote") if time_from == "guide" else None})
    return out
