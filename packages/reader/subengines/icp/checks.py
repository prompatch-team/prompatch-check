"""읽을 사람(단계 코드 who)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

import re

from packages.draft import draft

from ... import reader as common
from ..usp import own as usp_own

# 가이드 근거는 인용이 그 사람을 말할 때만이에요 (우리 기준, 2026-12-07, #176)
# 사람을 가리키는 말: "~하는 분께·분도·분들", 손님·고객 등. "30분"처럼 숫자 뒤의 "분"은 사람이 아니에요
PERSON_WORDS = re.compile(r"(?<![\d\s])\s?분(?:께|들|도|이|은|을|에게|만|$|[\s.,!])|손님|고객|이용객|대상|사람")
# who에서 겹침을 볼 때 빼는 흔한 말 (어느 사람에게나 붙어서 근거가 되지 않아요)
COMMON_TOKENS = {"사람", "하는", "있는", "찾는", "싶은", "고르는", "근처", "주변", "함께", "처음", "새로", "가는", "오는"}
JOSA = re.compile(r"(?:으로|에서|에게|까지|부터|과|와|을|를|이|가|은|는|에|의|도|로|만)$")
# 어디에나 맞는 꼴: 제품·업종에 "찾는 사람"만 붙인 사람 ("가벼운 청소기를 찾는 사람")
WANT = 3                                                   # 주 독자 한 명과 곁 독자 두 명 (2026-12-12 카티 결정)
FEW = "readers에서 쓸 수 있는 사람이"                        # 모자란 까닭의 앞머리. 다시 부르기만 하고 못 넘은 기준으로 세지 않아요 (reader.build). 화면은 "더 찾지 못했어요"로 알려요
SAME = 0.6                                                 # who의 낱말이 이만큼 겹치면 같은 사람으로 봐요 (우리 기준)
GENERIC_WHO = re.compile(r"[을를]\s*(?:찾는|고르는|사려는|알아보는|구하는)\s*(?:사람|분)$")


def tokens(text: str) -> set[str]:
    """두 글자 넘는 낱말에서 조사를 뗀 것 (흔한 말은 빼요)."""
    out = set()
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text or ""):
        w = JOSA.sub("", w)
        if len(w) >= 2 and w not in COMMON_TOKENS:
            out.add(w)
    return out


def about_reader(reader: dict, quote: str) -> bool:
    """인용이 그 사람을 말하는지: 사람을 가리키는 말이 있거나, who의 낱말이 인용에 있어요.
    인용이 가이드에 있기만 하고 메뉴·제품 이야기면 그 사람의 근거가 아니에요 ("대표 메뉴는 깜빠뉴예요" → "빵 사러 가는 사람").
    situation은 보지 않아요: "갓 구운 빵을"의 "구운"처럼 꾸밈말이 메뉴 문장과 겹쳐도 사람의 근거가 아니에요."""
    if PERSON_WORDS.search(quote):
        return True
    flat = "".join(quote.split())
    return any(t in flat for t in tokens(reader.get("who") or ""))


def generic(reader: dict) -> bool:
    """어디에나 맞는 사람: who가 제품·업종에 "찾는 사람"만 붙인 꼴이에요 ("가벼운 청소기를 찾는 사람"). 셋을 채울 때만 맨 뒤에 써요.
    앞에 낱말이 셋 넘으면 그 사람의 사정이 있는 거라 어디에나 맞는 사람이 아니에요 ("주말에 친구와 만날 장소를 찾는 사람").
    2026-12-12: 전에는 꼴만 보고 모두 빼서, AI가 준 세 명이 한 명만 남았어요 (테스터 의견)."""
    who = (reader.get("who") or "").strip()
    m = GENERIC_WHO.search(who)
    return bool(m) and len([w for w in who[:m.start()].split() if JOSA.sub("", w) not in COMMON_TOKENS]) <= 2


def same(a: dict, b: dict) -> bool:
    """말만 바꾼 같은 사람인지 ("근처 직장인"과 "가게 근처 직장인")."""
    x, y = (tokens(r.get("who") or "") for r in (a, b))
    if not x or not y:
        return common.squeeze(a.get("who") or "") == common.squeeze(b.get("who") or "")
    return len(x & y) / len(x | y) >= SAME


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


def check_count(data: dict, ctx: common.Ctx) -> list[str]:
    """세 명인지 코드가 세요 (2026-12-12). AI가 적은 수가 아니라 걸린 사람, 겹친 사람, 어디에나 맞는 사람을 뺀 뒤의 수예요."""
    n = sum(not generic(r) for r in build(data, ctx))
    if not named(data) or n >= WANT:                       # 아예 비었으면 check_some이 말해요
        return []
    return [f"{FEW} {n}명뿐이에요: 서로 다른 사람으로 꼭 {WANT}명을 써 주세요. \"~를 찾는 사람\"처럼 어디에나 맞는 말과 가이드에 없는 나이·성별 말은 빼고 세요"]


def fill(data: dict, other: dict | None, ctx: common.Ctx) -> dict:
    """다시 불러도 모자라면 다른 쪽 답의 사람으로 채워요 (거르기와 차례는 build가 똑같이 봐요)."""
    if not other or len(build(data, ctx)) >= WANT:
        return data
    return {**data, "readers": [*named(data), *named(other)]}


def build(data: dict, ctx: common.Ctx) -> list[dict]:
    """AI 답 → 결과의 readers. 걸린 사람은 빼고, 숫자·지역은 비우고, 출처를 달아요. 첫째가 주 독자, 나머지가 곁 독자예요."""
    readers = []
    for r in data.get("readers") or []:
        if not isinstance(r, dict) or not (r.get("who") or "").strip():
            continue
        item = {k: ctx.blank(common.cut(r.get(k), 60 if k in ("who", "when", "alternative") else 80)) for k in ("who", "situation", "when", "wants", "alternative")}
        if any(common.bad_words(v, ctx, k in common.READER_SIDE) for k, v in item.items()) or any(who_guess(item[k], ctx) for k in ("who", "situation", "when", "wants")):
            continue
        q = (r.get("quote") or "").strip()
        good = bool(q) and common.in_guide(q, ctx.guide) and about_reader(item, q)     # 인용이 그 사람을 말할 때만 가이드 근거예요
        readers.append({**item, "source": "guide" if good else "guess", "quote": common.cut(q, 300) if good else None})
    out: list[dict] = []
    for r in sorted(readers, key=lambda r: (generic(r), r["source"] != "guide")):      # 가이드가 정해 준 사람이 먼저, 어디에나 맞는 사람은 맨 뒤
        if not any(same(r, o) for o in out):
            out.append(r)
    return out[:WANT]


def merge(old: list[dict], given: list[dict], ctx: common.Ctx) -> list[dict]:
    """다시 보기의 보태기 (2026-12-12 카티 결정): 메모나 적은 말과 이어지는 사람만 그 자리에서 바꾸고, 나머지는 그대로 둬요.
    늘 주 독자 한 명과 곁 독자 두 명이라 셋보다 적을 때만 더해요. 가이드가 정해 준 사람은 바꾸지 않아요."""
    about = lambda r: usp_own.words(" ".join(str(r.get(k) or "") for k in ("who", "situation", "wants"))) - {w[:2] for w in COMMON_TOKENS} - usp_own.fixed(ctx)
    rows = [usp_own.words(row) for _, rows in ctx.own for row in rows if draft.leaning(row) != "down" and not any(w in row for w in draft.MEMO_DOWN)]
    out = list(old)
    for r in given:
        item = next(iter(build({"readers": [r]}, ctx)), None)
        if not item or generic(item) or any(common.BLANK in (item[k] or "") or common.find_inner(item[k] or "", ctx.known) for k in ("who", "situation", "when", "wants", "alternative")):
            continue
        said = set().union(*(row for row in rows if row & about(item)))      # 이 사람과 이어지는 메모 줄의 낱말
        n = (r.get("replaces") or 0) - 1
        if not said or any(same(item, o) for i, o in enumerate(out) if i != n):
            continue
        if len(out) < WANT:
            out.append(item)
        elif 0 <= n < len(old) and out[n] is old[n] and old[n]["source"] != "guide" and any(item[k] != old[n][k] for k in ("who", "situation")) and (
                about(old[n]) & said or usp_own.covers(item["who"], old[n]["who"])):      # 메모와 이어지던 사람이거나, 같은 사람을 더 또렷하게 쓴 것
            out[n] = item
    return out
