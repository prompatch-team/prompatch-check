"""사진 확인 결과를 점검 결과에 덧붙일 조각으로 만들어요 (2026-12-01). 규칙은 여기 코드가 정하고, AI는 재료만 줘요.

- AI가 준 것: 번호 목록(find), 사진마다 읽은 글자와 또렷한지(read), 사진 내용 항목마다 그 내용이 보이는 사진 번호(show).
  사진 내용 항목은 두 가지예요: 사진 수 조건에 대상이 있는 것(subject), 사진을 봐야 아는 조건(judgment의 about: "photo". 분위기·느낌).
- 코드가 정하는 것: 맨 위인지(요청의 top), 읽은 글자가 협찬 문구인지(packages/checker/phrases.py의 표현 목록과 가이드 문구), 장수 세기, 상태.
- AI만으로 "고칠 것"(missing)을 만들지 않아요. AI만으로 "잘 지킨 것"(kept)도 만들지 않아요 (2026-12-01 카티 결정. 협찬 표시도, 사진 내용 항목도).
  바뀌는 것은 셋뿐이에요:
  1. 글자 협찬 문구가 맨 위에 없는데, 맨 위 사진·스티커·배너에서 협찬 문구를 또렷하게 읽음 → 직접 볼 것(hold)
  2. 주소로 알아본 맨 위 배너로 잘 지킨 것인데, 그 배너 글자가 흐리거나 읽을 수 없거나, 읽은 글자에 분명한 협찬 표현이 없음
     ('체험단'만 있는 배너 등. 글자 협찬 문구와 같은 목록으로 봐요) → 직접 볼 것(hold)
  3. 맨 위에는 없고 아래쪽 사진에만 협찬 문구가 있음 → 상태는 그대로, "맨 위로 옮겨 주세요"를 알려요
- 설명(note)은 "AI 참고"로 시작하고, 근거는 "N번째 그림"으로 적어요. 블로거가 바로 볼 수 있게요.
- 이 파일은 받은 사진과 읽은 글자를 화면, 로그, 파일에 남기지 않아요.
"""
from __future__ import annotations

import re

from . import engine, phrases

AI_NOTE = "AI 참고"
UNSURE = "그림 속 글자는 틀리게 읽을 수 있어요"
FAINT_BASIS = "공정위 점검 자료는 글자가 배경과 구별하기 어려운 배너를 부적절한 예로 들었어요"


def nth(numbers: list[int]) -> str:
    """[1, 3] → "1·3번째 그림"."""
    return "·".join(str(n) for n in numbers) + "번째 그림"


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def is_disclosure(text: str, guide_phrases: list[str]) -> bool:
    """읽은 글자가 협찬 문구인지. 글자 협찬 문구와 같은 목록으로 봐요 ('체험단'만 있으면 협찬 표시가 아니에요). 띄어쓰기는 보지 않아요."""
    flat = _squash(text)
    return bool(flat) and any(_squash(term) in flat for term in [*phrases.DISCLOSURE_TERMS, *guide_phrases] if _squash(term))


def tips(found: dict) -> list[dict]:
    """얼굴·차 번호 알림. 팁이라서 결과 개수에 넣지 않아요. 누구인지는 묻지도 받지도 않아요."""
    out = []
    if found.get("face"):
        out.append({"tip_id": "photo-face", "kind": "photo_face", "label": "사진 속 얼굴", "draft_spans": [],
                    "note": f"{AI_NOTE}: {nth(found['face'])}에 얼굴이 보여요. 올려도 되는지 확인해 주세요. 누구인지는 보지 않아요"})
    if found.get("plate"):
        out.append({"tip_id": "photo-plate", "kind": "photo_plate", "label": "사진 속 차 번호", "draft_spans": [],
                    "note": f"{AI_NOTE}: {nth(found['plate'])}에 차 번호가 보여요. 가릴지 확인해 주세요"})
    return out


def flagged(found: dict, pictures: list[dict], limit: int) -> list[int]:
    """read로 다시 볼 번호: 협찬 표시로 보이는 것, 주소로 알아본 배너, 글자가 든 것 차례로 limit개까지."""
    order = [*found.get("disclosure", []), *[p["n"] for p in pictures if p["kind"] == "banner"], *found.get("text", [])]
    return sorted(list(dict.fromkeys(order))[:limit])


def disclosure_patch(conditions: dict, request: dict, pictures: list[dict], readings: list[dict]) -> tuple[list[dict], list[dict]]:
    """읽은 글자로 협찬 표시 항목을 바꿀 조각 → (원칙 점검 항목들, 조건 결과들). 바뀌는 것이 없으면 빈 목록."""
    meta = {p["n"]: p for p in pictures}
    guide = engine.guide_disclosures(conditions["conditions"])
    read = [r for r in readings if r["n"] in meta]
    seen = lambda r: r["legible"] != "none" and is_disclosure(r["text"], guide)
    top_seen = [r["n"] for r in read if meta[r["n"]]["top"] and r["legible"] == "clear" and seen(r)]
    lower_seen = [r["n"] for r in read if not meta[r["n"]]["top"] and seen(r)]
    banners = [r for r in read if meta[r["n"]]["top"] and meta[r["n"]]["kind"] == "banner"]
    banner_faint = [r["n"] for r in banners if r["legible"] in ("faint", "unreadable")]
    banner_clear = [r["n"] for r in banners if r["legible"] == "clear" and is_disclosure(r["text"], guide)]
    # 또렷하게 읽었는데 분명한 협찬 표현이 없는 배너 ('체험단'만 있는 것 등), 글자가 아예 없다고 본 배너
    banner_vague = [r for r in banners if r["legible"] == "clear" and not is_disclosure(r["text"], guide)]
    banner_blank = [r["n"] for r in banners if r["legible"] == "none"]

    def changed(item: dict) -> dict | None:
        status, note = item["status"], None
        if status == "kept":
            if item["draft_spans"]:                       # 글자 협찬 문구로 지킨 것은 그대로 둬요
                return None
            if banner_faint:
                status, note = "hold", f"{AI_NOTE}: {nth(banner_faint)}의 협찬 글자가 흐려 보여요. 직접 확인해 주세요. {FAINT_BASIS}"
            elif banner_vague:
                word = next((w for w in (engine.unclear_only(r["text"]) for r in banner_vague) if w), None)
                why = (f"'{word}'만으로는 협찬인지 알기 어려워요. 공정위가 명확하지 않다고 밝힌 표현이에요" if word
                       else "읽은 글자에 '제공받아' 같은 협찬 표현이 없었어요 (표현 목록은 우리 기준)")
                status = "hold"
                note = (f"{AI_NOTE}: 맨 위 배너({nth([r['n'] for r in banner_vague])})에서 분명한 협찬 표현을 못 찾았어요. "
                        f"직접 확인해 주세요. {why}. {UNSURE}")
            elif banner_blank:
                status, note = "hold", f"{AI_NOTE}: 맨 위 배너({nth(banner_blank)})에서 글자를 읽지 못했어요. 직접 확인해 주세요. {FAINT_BASIS}"
            elif banner_clear:
                note = f"{AI_NOTE}: 맨 위 배너({nth(banner_clear)})의 글자가 또렷해 보여요. 협찬 표시가 있어요(맨 위 배너). {engine.BANNER_RULE}"
        elif top_seen:
            status = "hold"
            note = f"{AI_NOTE}: {nth(top_seen)}에 협찬 표시가 보여요. 또렷하게 보이는지 직접 확인해 주세요. {UNSURE}. {engine.BANNER_RULE}"
        elif lower_seen:
            note = f"{AI_NOTE}: {nth(lower_seen)}에 협찬 표시가 있어요. 글 맨 위로 옮겨 주세요. {UNSURE}. {engine.PATTERN_NOTE}"
        return {**item, "status": status, "note": note} if note else None

    static = engine.check(conditions, request)
    principles = [new for p in static["principles"] if p["rule_id"] == "p1" for new in [changed(p)] if new]
    # 가이드가 문구를 정한 협찬 조건은 그 문구가 글에 있어야 해서 사진으로 바꾸지 않아요
    loose = {c["id"] for c in engine.countable(conditions["conditions"], "disclosure")
             if not c["params"].get("phrase") and c["params"].get("position") in (None, "top")}
    # 체험단 배너를 맨 위에 넣으라는 가이드 항목(params.banner)도 p1과 같은 배너를 보는 것이라 같이 바꿔요 (2026-12-01)
    loose |= {c["id"] for c in conditions["conditions"] if c.get("type") == "judgment" and (c.get("params") or {}).get("banner") == "top"}
    results = [new for r in static["results"] if r["condition_id"] in loose for new in [changed(r)] if new]
    return principles, results


def subject_patch(asked: list[dict], found: dict[str, list[int]]) -> list[dict]:
    """사진 내용 항목의 결과. AI는 번호만 줬고, 장수는 여기서 세요. 가이드 숫자 이상이어도 직접 볼 것까지예요
    (AI 결과만으로 잘 지킨 것이 되지 않아요). 어느 사진을 그렇게 봤는지 번호로 알려요."""
    out = []
    for c in asked:
        if c["id"] not in found:
            continue                                      # AI가 답하지 않은 항목은 그대로 둬요
        if c["type"] != "photo_count":
            # 사진을 봐야 아는 조건(분위기·느낌, 장수 없는 장면): 가이드에 장수가 없어서 장수를 견주지 않아요. 그렇게 보이는 그림 번호만 알려요
            numbers = found[c["id"]]
            note = (f"{AI_NOTE}: 가이드가 말한 사진으로 보이는 것이 있어요 ({nth(numbers)}). 맞는지 사진을 보고 직접 확인해 주세요" if numbers
                    else f"{AI_NOTE}: 가이드가 말한 사진으로 보이는 것을 못 찾았어요. 사진을 보고 직접 확인해 주세요")
            out.append({"condition_id": c["id"], "label": c["label"], "status": "hold", "expected": None, "actual": None,
                        "unit": None, "note": note, "draft_spans": []})
            continue
        numbers, need = found[c["id"]], c["params"].get("min")
        need = need if isinstance(need, int) and not isinstance(need, bool) and need > 0 else 1
        if len(numbers) >= need:
            note = (f"{AI_NOTE}: 가이드가 말한 사진으로 보이는 것이 {len(numbers)}장 있어요 ({nth(numbers)}). "
                    f"맞는지 사진을 보고 직접 확인해 주세요. 가이드 {need}장 이상")
        else:
            where = f" ({nth(numbers)})" if numbers else ""
            note = (f"{AI_NOTE}: 가이드가 말한 사진으로 보이는 것이 {len(numbers)}장이에요{where}. 가이드 {need}장 이상. "
                    "사진을 보고 직접 확인해 주세요")
        out.append({"condition_id": c["id"], "label": c["label"], "status": "hold", "expected": None, "actual": None,
                    "unit": None, "note": note, "draft_spans": []})
    return out
