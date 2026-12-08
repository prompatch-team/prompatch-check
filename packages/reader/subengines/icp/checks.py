"""읽을 사람(단계 코드 who)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

import re

from ... import reader as common

# 가이드 근거는 인용이 그 사람을 말할 때만이에요 (우리 기준, 2026-12-07, #176)
# 사람을 가리키는 말: "~하는 분께·분도·분들", 손님·고객 등. "30분"처럼 숫자 뒤의 "분"은 사람이 아니에요
PERSON_WORDS = re.compile(r"(?<![\d\s])\s?분(?:께|들|도|이|은|을|에게|만|$|[\s.,!])|손님|고객|이용객|대상|사람")
# who에서 겹침을 볼 때 빼는 흔한 말 (어느 사람에게나 붙어서 근거가 되지 않아요)
COMMON_TOKENS = {"사람", "하는", "있는", "찾는", "싶은", "고르는", "근처", "주변", "함께", "처음", "새로", "가는", "오는"}
JOSA = re.compile(r"(?:으로|에서|에게|까지|부터|과|와|을|를|이|가|은|는|에|의|도|로|만)$")
# 어디에나 맞는 꼴: 제품·업종에 "찾는 사람"만 붙인 사람 ("가벼운 청소기를 찾는 사람")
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
    """어디에나 맞는 사람: who가 "~를 찾는 사람" 꼴이에요. 다른 사람이 있으면 빼요 (그 하나뿐이면 남겨요)."""
    return bool(GENERIC_WHO.search((reader.get("who") or "").strip()))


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
        good = bool(q) and common.in_guide(q, ctx.guide) and about_reader(item, q)     # 인용이 그 사람을 말할 때만 가이드 근거예요
        readers.append({**item, "source": "guide" if good else "guess", "quote": common.cut(q, 300) if good else None})
    if any(not generic(r) for r in readers):
        readers = [r for r in readers if not generic(r)]                       # 어디에나 맞는 사람은 다른 사람이 있으면 빼요
    readers = sorted(readers, key=lambda r: r["source"] != "guide")[:3]       # 가이드가 정해 준 사람이 먼저예요 (가이드가 먼저)
    return readers
