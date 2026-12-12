"""고를 이유가 이 가게(제품)만의 말인지 보기와, 블로거가 준 사실의 출처 (2026-12-12 카티 결정, 테스터 의견).

글 방향은 첫 초안 앞에 가이드만 보고 받아서, 고를 이유가 제공 내역을 옮긴 말뿐일 때가 있었어요.
- thin: 이 가게만의 사실이 하나도 없는지. 그러면 카드가 "한 줄 적어 주세요" 칸을 띄워요 (결과의 reasons_thin).
- source_of: 이유가 메모에서 왔는지(memo), 블로거가 적은 한 줄이나 내 글에서 왔는지(blogger). AI 말이 아니라 코드가 대조해요.

ponytail: 낱말과 줄 모양으로만 봐요 (우리 기준). 잘못 걸려도 안 채워도 되는 칸 하나가 더 보일 뿐이에요. 놓치면 낱말을 늘려요
"""
from __future__ import annotations

import re

from packages.draft import draft

# 제공 내역 줄 ("2인 세트 1회 이용권")과 블로거에게 시키는 줄 ("사진을 찍어 주세요")은 이 가게의 특징이 아니에요
PROVIDE = re.compile(r"제공|증정|지원\s*품|(?:이용|체험|수강|숙박|식사|상품|시술)권|무상|체험\s*(?:내용|항목|상품)|결제|정산|페이백|송금|주문처|주문\s*(?:캡처|번호|페이지|링크)|돈\s*(?:낼|내)")
ASKED = re.compile(r"주세요|주시|주십|십시오|마세요|바랍니다|부탁|필수|키워드|해시태그|지도|예약|금지|마감|서술|첨부|배너|위주로|중심으로|글자\s*수|\d+\s*(?:장|자|회|번|매)\s*(?:이상|내외|정도|쯤)"
                   r"|(?:[할을쓸찍] 것|(?:하|넣|붙이|찍|가리|적|쓰|올리|남기|담|알리|지키)기)\s*[.!]?\s*$")
# 시키는 줄이어도 특징을 알려 주는 줄은 특징으로 봐요 ("직접 뽑은 면을 강조해 주세요")
POINT = re.compile(r"강조|특징|장점|자랑|소개해|알려")
SECTION = re.compile(r"^\s*(?:\[[^\]]+\]|【[^】]+】|<[^>]+>|[가-하]\.\s.{1,14}|#+\s*\S.*|[^\s\-*•·].{0,14}[:：])\s*$")
# 어느 가게·제품에나 맞는 낱말의 앞 두 글자. 이 낱말만으로 된 이유는 이 가게의 말이 아니에요 ("음식과 음료 한 세트")
COMMON = {"음료", "디저", "세트", "메뉴", "식사", "음식", "커피", "제공", "방문", "분위", "매장", "가게", "카페", "제품", "상품", "구성", "이용", "체험", "서비", "사진",
          "후기", "추천", "맛있", "맛집", "좋은", "친절", "깨끗", "편안", "편한", "편하", "다양", "특별", "정성", "신선", "인기", "함께", "즐기", "즐길", "있는", "먹는", "먹을",
          "어울", "나오", "한잔", "한번", "한끼", "대표", "모습", "공간", "자리", "내부", "외관", "선물", "가격", "수업", "강의", "객실", "숙박", "시술", "관리", "직원", "사장", "보내", "받는", "받을",
          "고르", "가성", "무료", "직접", "느낌", "기분", "하루", "특징", "장점", "코스", "한상", "조각", "여유", "맛보", "담긴", "준비", "과정", "잔과", "개와"}
CUT = re.compile(r"\n+|(?<=[.!?])\s+|[,，]\s+")


def lines(text: str | None) -> list[str]:
    """블로거가 적은 글을 사실 한 줄씩. 대가를 부정하는 줄, 예시로 표시된 문장, 빈칸이 남은 문장은 빼요 (AI로 보내지 않아요)."""
    whole = (" ".join(s.split()) for s in re.split(r"\n+|(?<=[.!?])\s+", draft.without_denial(text or "") or ""))
    return [s.strip() for w in whole if draft.EXAMPLE_MARK not in w and draft.BLANK_MARK not in w for s in CUT.split(w) if s.strip()]


ENDS = set("은는이임움운인")                # 메모 대조 열쇠(draft.memo_key)에 더 보는 어미: "작은"과 "작아서", "보이는"과 "보임", "구운"과 "구움"


def stems(text: str) -> set[str]:
    """견줄 낱말 열쇠 (메모 대조와 같은 열쇠: "넓게"와 "넓음"이 같아요)."""
    keys = (draft.memo_key(w) for w in draft.title_words(text) if w[:2] not in draft.MEMO_STOP)
    return {k[0] + "~" if k[1:2] in ENDS else k for k in keys if k}


def source_of(text: str, quote: str, own: list[tuple[str, list[str]]], known: str) -> str | None:
    """이유가 블로거가 준 어느 글에서 왔는지 (memo, blogger). 아니면 None.
    그 글의 한 줄과 낱말이 겹치고(댄 줄이면 하나, 아니면 절반), 아는 글에 없는 낱말이 하나 넘게 붙지 않았을 때만이에요 (지어낸 것을 블로거의 사실로 두지 않아요)."""
    words, flat = stems(text), "".join((quote or "").split())
    if not words or len(words - stems(known)) > 1:
        return None
    for kind, rows in own:
        for row in rows:
            hit, line = words & stems(row), "".join(row.split())
            named = len(flat) >= 2 and (flat in line or line in flat)
            if hit and (named or len(hit) * 2 >= len(words)):
                return None if draft.leaning(row) == "down" or any(w in text for w in draft.MEMO_DOWN) else kind
    return None


def down(text: str, own: list[tuple[str, list[str]]]) -> bool:
    """아쉬운 점을 옮긴 이유인지 ("주차 불편"). 고를 이유로 쓰지 않아요."""
    words = stems(text)
    return any(draft.leaning(row) == "down" and len(words & stems(row)) * 2 >= len(words) for _, rows in own for row in rows) if words else False


def about_shop(quote: str, guide: str) -> bool:
    """댄 가이드 문장이 가게·제품을 말하는 줄인지 (제공 내역이나 블로거에게 시키는 줄이 아닌지)."""
    flat, head = "".join(quote.split()), ""
    for row in guide.splitlines():
        if SECTION.match(row):
            head = row
        line = "".join(row.split())
        if line and (flat in line or line in flat):
            said = f"{head} {row}"
            return bool(POINT.search(row)) or not (PROVIDE.search(said) or ASKED.search(row))
    return not (PROVIDE.search(quote) or ASKED.search(quote))


def special(text: str, ctx) -> bool:
    """흔한 낱말·키워드·이름 밖의 말이 있는지."""
    fixed = {w[:2] for w in draft.title_words(" ".join([ctx.product, *(w["word"] for w in ctx.words)]))}
    return bool({w[:2] for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text)} - COMMON - draft.MEMO_STOP - fixed)


def own_fact(reason: dict, ctx) -> bool:
    """이 가게만의 사실인 이유인지: 블로거가 준 사실이거나, 가게를 말하는 가이드 줄을 대고 흔한 말 밖의 말이 있어요."""
    return reason["source"] in ("memo", "blogger") or (reason["source"] == "guide" and special(reason["text"], ctx) and about_shop(reason["quote"] or "", ctx.guide))


def thin(reasons: list[dict], ctx) -> bool:
    """고를 이유에 이 가게만의 사실이 하나도 없는지."""
    return not any(own_fact(r, ctx) for r in reasons)
