"""끝까지 읽기(단계 코드 order: 글 구성)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요.

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
2026-12-06 (#179): 차례가 글 꼴(PromReader)과 가이드의 글자 수·사진 자리와 이어지게 코드가 맞춰요.
- 글 꼴: AI가 고른 꼴이 PromReader가 정한 꼴과 다르면 AI 차례를 버리고 그 꼴의 업종 차례를 써요 (글 꼴 카드와 어긋나지 않게).
- 개수: 가이드 글자 수와 사진 장수로 상한을 정해요 (우리 기준). 넘으면 앞쪽과 마지막(정리) 자리를 남겨요.
- 가이드 자리: 가이드가 넣으라고 한 사진·동영상·지도·링크가 차례에 없으면 더해요. 글 하단을 정한 것은 맨 끝으로 옮겨요.
"""
from __future__ import annotations

import re

from packages.draft import draft
from ... import promreader
from ... import reader as common

# 가이드가 정한 자리 (글 차례). 잠그는 일은 common.locks가 해요
# ponytail: 가이드 줄의 낱말로만 봐요 (우리 기준). 돌려 말한 가이드는 놓쳐서 잠그지 못할 수 있어요. 놓치면 낱말을 늘려요
ORDER_LOCK = re.compile(r"(?:글|포스팅|본문|원고|리뷰)\s*(?:순서|구성|흐름|차례)|소제목|목차|순서\s*(?:대로|로|는|:)")
DISCLOSURE_PART = {"part": "협찬 표시", "why": "공정위는 첫 부분에 두라고 안내해요"}
# (가이드 글자 수가 이보다 적으면, 차례 수 상한). 글자 수가 없으면 맨 앞 칸이고, 다 넘으면 MAX_PARTS예요 (우리 기준. prompt.py의 지시도 이 숫자)
CAP_BY_LENGTH = ((800, 4), (1500, 5))
MAX_PARTS, MIN_PARTS = 6, 3
SHAPES = ("story", "criteria")
SHAPE_WHY = {"story": "겪은 차례대로 따라 읽게 둬요", "criteria": "기준마다 한 자리라 골라 읽기 쉬워요"}


def cap(conditions: dict) -> int:
    """차례 수 상한 (협찬 표시 빼고). 가이드 사진 장수가 적으면 자리마다 한 장은 들어가게 줄여요 (대표 사진 한 장은 빼고)."""
    chars = promreader.mins(conditions, "length")
    n = next((c for below, c in CAP_BY_LENGTH if chars is None or chars < below), MAX_PARTS)
    photos = [p["min"] for p in promreader.has(conditions, "photo_count")
              if isinstance(p.get("min"), int) and p["min"] > 0 and not p.get("subject")]
    return max(MIN_PARTS, min(n, max(photos) - 1)) if photos else n


def spots(conditions: dict) -> list[tuple[str, str, str, bool]]:
    """가이드가 넣으라고 한 자리: (찾는 낱말, 없을 때 더할 part, why, 글 하단인지)."""
    out = []
    for p in promreader.has(conditions, "photo_count"):
        subject = p.get("subject")
        words = re.findall(r"[가-힣A-Za-z0-9]{2,}", subject) if isinstance(subject, str) else []
        if words:   # ponytail: 낱말 앞 두 글자로 봐요 ("완성한 그림" → "완성 그림"). 엉뚱하게 걸리면 낱말 전체로 바꿔요
            out.append(("|".join(re.escape(w[:2]) for w in words), f"{subject.strip()[:50]} 사진", "가이드가 넣으라고 한 사진 자리예요", False))
    if promreader.has(conditions, "video_count"):
        out.append(("영상", "동영상", "가이드가 넣으라고 한 동영상 자리예요", False))
    for kind, word in (("map", "지도"), ("link", "링크")):
        found = promreader.has(conditions, kind)
        if found:
            bottom = any(p.get("position") == "bottom" for p in found)
            out.append((word, word, f"가이드가 {'글 하단에 ' if bottom else ''}{word}{common.josa(word, '을를')} 넣으라고 했어요", bottom))
    return out


def shape_of(data: dict, ctx: common.Ctx) -> str:
    """PromReader가 정할 글 꼴 (같은 함수로 셈해요. 인용은 가이드에 있는 것만)."""
    words = [w["word"] for w in ctx.words]
    quote = data.get("shape_quote")
    ai = {"shape": data.get("shape"), "shape_quote": quote if isinstance(quote, str) and common.in_guide(quote, ctx.guide) else None}
    ind = promreader.industry(ctx.guide, ctx.product, words, data.get("meet"))
    return next(a["side"] for a in promreader.axes(ind, ctx.conditions, ctx.guide, words, "", ai) if a["axis"] == "shape")


def off_shape(data: dict, ctx: common.Ctx) -> str | None:
    """AI가 고른 꼴이 PromReader가 정한 꼴과 다르면 정한 꼴. 같거나 AI가 꼴을 안 냈으면 None."""
    shape = shape_of(data, ctx)
    return shape if data.get("shape") in SHAPES and data["shape"] != shape else None


def by_shape(shape: str, ctx: common.Ctx, meet) -> list[dict]:
    """그 꼴의 업종 차례 (PromReader의 업종 사전 그대로)."""
    kind = promreader.industry(ctx.guide, ctx.product, [w["word"] for w in ctx.words], meet)["kind"]
    _, _, story, criteria = promreader.INDUSTRY.get(kind) or promreader.OTHER
    return [{"part": name, "why": SHAPE_WHY[shape]} for name, _ in (story if shape == "story" else criteria)]


def fit(parts: list[dict], conditions: dict) -> list[dict]:
    """글 하단 자리는 먼저 떼어 두고, 개수를 상한에 맞추고(가이드 자리 몫은 비워 둬요), 빠진 가이드 자리를 더하고, 글 하단 자리를 맨 끝에 붙여요."""
    places, parts, tail = spots(conditions), list(parts), []
    for rx, part, why, bottom in places:
        if bottom:      # 떼어 두지 않으면 맨 끝의 지도가 "마지막 자리"로 남고 정리 자리가 잘려요
            hit = next((o for o in reversed(parts) if re.search(rx, o["part"])), None)
            if hit:
                parts.remove(hit)
            tail.append(hit or {"part": part, "why": why})
    missing = [(part, why) for rx, part, why, bottom in places if not bottom and not any(re.search(rx, o["part"]) for o in parts)]
    n = max(MIN_PARTS - 1, cap(conditions) - len(tail) - len(missing))
    if len(parts) > n:
        parts = parts[: n - 1] + parts[-1:]          # 마지막 자리(정리·마무리)는 남겨요
    for rx, part, why, bottom in places:
        if not bottom and not any(re.search(rx, o["part"]) for o in parts):
            parts.insert(max(0, len(parts) - 1), {"part": part, "why": why})   # 정리 자리 앞에
    return parts + tail


def misfits(data: dict, ctx: common.Ctx) -> list[str]:
    """AI 답 그대로의 차례가 글 꼴·분량·가이드 자리와 어긋난 곳 (평가 묶음에서 세요). 잠겼으면 빈 목록."""
    if ctx.locked["order"]:
        return []
    parts = [o for o in data.get("order") or [] if isinstance(o, dict) and (o.get("part") or "").strip()]
    out = ["글 꼴과 어긋남"] if off_shape(data, ctx) else []
    if not MIN_PARTS <= len(parts) <= cap(ctx.conditions):
        out.append("분량과 안 맞는 개수")
    for rx, part, _, bottom in spots(ctx.conditions):
        hits = [i for i, o in enumerate(parts) if re.search(rx, o["part"])]
        if not hits:
            out.append(f"가이드 자리 빠짐: {part}")
        elif bottom and hits[-1] != len(parts) - 1:
            out.append(f"글 하단이 아님: {part}")
    return out


def build(data: dict, ctx: common.Ctx) -> dict:
    """AI 답 → 결과의 read_to_end. 협찬 표시는 늘 맨 앞이고, 걸린 자리는 빼요."""
    order, cons = [], draft.asks_cons(ctx.conditions, ctx.guide)
    if not ctx.locked["order"]:
        for o in data.get("order") or []:
            part, why = ctx.blank(common.cut((o or {}).get("part"), 60)), ctx.blank(common.cut((o or {}).get("why"), 80))
            if not cons and draft.CONS_HEAD.search(f"{part} {why}"):
                part, why = draft.plain_head(part), ""         # 아쉬운 점 자리는 가이드가 적어 달라고 했을 때만 (2026-12-12)
            why = why if common.haeyo(why) else ""                 # 해요체가 아닌 까닭은 보이지 않아요 (차례는 그대로 써요)
            if part and not common.bad_words(f"{part} {why}", ctx) and not draft.SPONSOR_WORDS.search(part):
                order.append({"part": part, "why": why})
        shape = off_shape(data, ctx) if order else None
        if shape:
            order = by_shape(shape, ctx, data.get("meet"))       # 글 꼴 카드와 같은 꼴로
        if data.get("meet") in ("ship", "online"):               # 받아서 쓰면 가서 쓸 때만 있는 자리를 빼요 (글 꼴 카드와 같아요. 2026-12-11 N2)
            order = [o for o in order if o["part"] not in promreader.VISIT_ONLY]
        order = [DISCLOSURE_PART, *fit(order, ctx.conditions)[:7]] if order else []
    read_to_end = {"order": order, "locked": bool(ctx.locked["order"]), "note": ctx.locked["order"]}
    return read_to_end
