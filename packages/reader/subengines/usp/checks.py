"""고를 이유(단계 코드 why)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

import re

from packages.draft import draft

from ... import reader as common
from . import own

# 고를 이유를 맨 앞 읽을 사람과 잇기 (우리 기준, 2026-12-08, #177)
# ICP가 정한 사람의 who·situation·wants와 겹치는 이유가 그 사람에게 이곳을 고를 까닭이라 앞에 세워요
JOSA = re.compile(r"(?:으로|에서|에게|까지|부터|과|와|을|를|이|가|은|는|에|의|도|로|만)$")
COMMON_TOKENS = {"사람", "하는", "있는", "찾는", "싶은", "싶음", "고르는", "근처", "주변", "함께", "처음", "새로", "가는", "오는",
                 "확인", "확인하고", "되는지", "궁금해요", "알고", "싶어요"}


def tokens(text: str) -> set[str]:
    """두 글자 넘는 낱말에서 조사를 뗀 것 (흔한 말은 빼요)."""
    out = set()
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text or ""):
        w = JOSA.sub("", w)
        if len(w) >= 2 and w not in COMMON_TOKENS:
            out.add(w)
    return out


def fit(reason: dict, reader: dict | None) -> int:
    """이유(text·quote)가 읽을 사람(who·situation·wants)과 겹치는 낱말 수."""
    if not reader:
        return 0
    want = tokens(" ".join(str(reader.get(k) or "") for k in ("who", "situation", "wants")))
    have = "".join(f"{reason.get('text') or ''} {reason.get('quote') or ''}".split())
    return sum(w in have for w in want)


def first_reader(data: dict, ctx: common.Ctx) -> dict | None:
    """결과에 맨 앞으로 서는 읽을 사람 (ICP와 같은 검사로 골라요)."""
    from ..icp import checks as icp_checks          # 함수 안에서 불러요 (서브 엔진과 reader가 서로를 불러서)
    readers = icp_checks.build(data, ctx)
    return readers[0] if readers else None


def named(data: dict) -> list[dict]:
    """AI 답의 고를 이유 가운데 text가 있는 것."""
    return [r for r in data.get("reasons") or [] if isinstance(r, dict) and (r.get("text") or "").strip()]


# common.problems가 정해진 차례로 불러요 (맨 앞 까닭이 화면 말이 돼서 차례가 곧 결과예요)
def check_some(reasons: list[dict]) -> list[str]:
    out = []
    if not reasons:
        out.append("reasons가 비었어요. 고를 이유를 하나 이상 내 주세요")
    return out


NO_OWN = "reasons에 블로거가 적은 사실이"            # 다시 볼 때 블로거가 준 사실이 빠진 까닭의 앞머리. 다시 부르기만 하고 못 넘은 기준으로 세지 않아요 (reader.build)


def check_own(data: dict, ctx: common.Ctx) -> list[str]:
    """다시 보기(2026-12-12): 블로거가 적은 사실이 고를 이유에 하나는 들어가야 해요."""
    if not ctx.own or any(r["source"] in ("memo", "blogger") for r in build(data, ctx)):
        return []
    return [f"{NO_OWN} 하나도 없어요: <said>, <memo>, <post>에 있는 이 가게만의 사실을 짧은 명사구로 쓰고, 그 줄을 quote에 글자 그대로 옮겨 주세요"]


def with_own(reasons: list[dict], ctx: common.Ctx) -> list[dict]:
    """다시 볼 때의 고를 이유: 이 가게만의 사실이 있으면 제공 내역이나 시키는 말을 옮긴 이유와 짐작은 빼요.
    다시 불러도 AI가 블로거의 사실을 쓰지 않았으면 적은 줄을 그대로 맨 앞에 둬요 (막는 말, 아쉬운 점, 흔한 말뿐인 줄, "~요·~다" 문장, 긴 줄은 빼요)."""
    if not any(r["source"] in ("memo", "blogger") for r in reasons):
        for kind, row in ((k, row.rstrip(".!? ")) for k, rows in ctx.own for row in rows):
            if len(row) <= 30 and own.special(row, ctx) and not row.endswith(("요", "다")) and not common.bad_words(row, ctx) \
                    and not common.find_inner(row, ctx.known) and draft.leaning(row) != "down" and not any(w in row for w in draft.MEMO_DOWN):
                reasons = [{"text": row, "source": kind, "quote": None}, *reasons]
                break
    mine = [r for r in reasons if own.own_fact(r, ctx)]
    return (mine or reasons)[:3]


RANK = {"blogger": 0, "memo": 0, "guide": 1, "guess": 2}


def build(data: dict, ctx: common.Ctx) -> list[dict]:
    """AI 답 → 결과의 reasons. 걸린 이유는 빼고, 숫자·지역은 비우고, 출처를 달아요."""
    reasons = []
    for r in data.get("reasons") or []:
        text = ctx.blank(common.cut((r or {}).get("text"), 60)) if isinstance(r, dict) else ""
        if not text or common.bad_words(text, ctx):
            continue
        q = (r.get("quote") or "").strip()
        good = bool(q) and common.in_guide(q, ctx.guide)
        if ctx.own and own.down(text, ctx.own):
            continue
        mine = own.source_of(text, q, ctx.own, ctx.known) if ctx.own else None      # 메모·블로거가 적은 사실인지 코드가 대조해요 (2026-12-12)
        if mine and not (good and own.stems(text) <= own.stems(q)):
            reasons.append({"text": text, "source": mine, "quote": None})
            continue
        reasons.append({"text": text, "source": "guide" if good else "guess", "quote": common.cut(q, 300) if good else None})
    reader = first_reader(data, ctx)
    # 블로거가 준 사실이 맨 앞 (다시 볼 때만 있어요), 다음이 가이드 근거가 있는 이유, 그 안에서는 맨 앞 읽을 사람과 이어지는 이유가 먼저예요 (같으면 AI가 낸 차례)
    reasons = sorted(reasons, key=lambda r: (RANK[r["source"]], -fit(r, reader)))[:3]
    return reasons
