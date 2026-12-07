"""끝까지 읽기(단계 코드 order: 글 구성)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

import re

from packages.draft import draft
from ... import reader as common

# 가이드가 정한 자리 (글 차례). 잠그는 일은 common.locks가 해요
# ponytail: 가이드 줄의 낱말로만 봐요 (우리 기준). 돌려 말한 가이드는 놓쳐서 잠그지 못할 수 있어요. 놓치면 낱말을 늘려요
ORDER_LOCK = re.compile(r"(?:글|포스팅|본문|원고|리뷰)\s*(?:순서|구성|흐름|차례)|소제목|목차|순서\s*(?:대로|로|는|:)")
DISCLOSURE_PART = {"part": "협찬 표시", "why": "공정위는 첫 부분에 두라고 안내해요"}


def build(data: dict, ctx: common.Ctx) -> dict:
    """AI 답 → 결과의 read_to_end. 협찬 표시는 늘 맨 앞이고, 걸린 자리는 빼요."""
    order = []
    if not ctx.locked["order"]:
        for o in data.get("order") or []:
            part, why = ctx.blank(common.cut((o or {}).get("part"), 60)), ctx.blank(common.cut((o or {}).get("why"), 80))
            why = why if common.haeyo(why) else ""                 # 해요체가 아닌 까닭은 보이지 않아요 (차례는 그대로 써요)
            if part and not common.bad_words(f"{part} {why}", ctx) and not draft.SPONSOR_WORDS.search(part):
                order.append({"part": part, "why": why})
        order = [DISCLOSURE_PART, *order[:7]] if order else []
    read_to_end = {"order": order, "locked": bool(ctx.locked["order"]), "note": ctx.locked["order"]}
    return read_to_end
