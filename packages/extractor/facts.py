"""가이드에 적힌 가게 정보 줄 (2026-12-11): 영업시간, 방문 가능 시간, 주소·위치, 가격, 예약·웨이팅.

조건(항목)이 아니라 글에 쓸 사실이에요. 초안과 독자 엔진이 가이드 글에서 이 줄만 받아 빈칸 없이 쓰고, "가서 확인할 것"에 넣지 않아요.
캠페인 운영 줄(신청·발표 기간, 페널티, 체험권·쿠폰 규칙, 연장·취소, 콘텐츠 업로드)은 빼요. AI를 부르지 않고 코드로만 찾아요.
"""
from __future__ import annotations

import re

# 방문 가능 시간은 영업시간과 따로 둬요 (체험할 수 있는 때와 가게가 여는 때는 달라요). 차례대로 보고 처음 맞는 종류로 둬요
# ponytail: 줄의 낱말로만 봐요 (우리 기준). 돌려 말한 줄("밤 10시면 닫아요")은 놓쳐요. 놓치면 낱말을 늘려요
KINDS = (
    ("visit_hours", re.compile(r"(?:방문|체험)\s*(?:가능\s*|할\s*수\s*있는\s*)?시간")),
    ("hours", re.compile(r"영업\s*시간|운영\s*시간|여는\s*시간|오픈\s*시간|브레이크\s*타임|라스트\s*오더|정기\s*휴무|휴무일")),
    ("address", re.compile(r"주소\s*[:：]|[가-힣]+(?:구|군|시)\s+[가-힣0-9]+(?:로|길)\s*\d+|\d+\s*번\s*출구")),
    ("reservation", re.compile(r"예약|웨이팅|대기")),
    ("price", re.compile(r"\d[\d,.]*\s*(?:만\s*|천\s*)?원")),
)
LABELS = {"address": "주소·위치", "hours": "영업시간", "visit_hours": "방문 가능 시간", "price": "가격", "reservation": "예약·웨이팅"}
# 캠페인 운영 줄: 가게 정보가 아니라 체험단 규칙이에요
# 글에 무엇을 쓰라는 안내 줄("위치와 영업시간을 소개해 주세요")과 주소창 줄도 사실이 아니에요
ADMIN = re.compile(r"신청|선정|발표|페널티|패널티|노쇼|연장|취소|쿠폰|체험권|이용권|원고료|콘텐츠|포스팅|업로드|1\s*:\s*1|문의|본인\s*부담|수정\s*요청|인플루언서|기간"
                   r"|소개|기입|작성|언급|https?://")
HEAD_MAX = 12                        # 숫자 없이 이보다 짧고 "및"·"안내"가 들거나 "시간"·":"으로 끝나는 줄은 머리 줄이에요 ("주차 및 예약", "체험할 수 있는 시간")
HEAD = re.compile(r".*(?:및|안내).*|.*시간|.*[:：]")
BULLET = re.compile(r"^[\s\-*※★☆•·>]+")
LINE_MAX = 150                       # 이보다 긴 줄은 문단이라 사실 줄로 보지 않아요 (우리 기준)


def guide_facts(guide: str | None) -> list[dict]:
    """가이드 글 → [{"kind": 종류, "text": 그 가이드 줄}]. 가이드 차례 그대로, 같은 줄은 한 번만."""
    out, seen = [], set()
    for raw in (guide or "").splitlines():
        line = BULLET.sub("", raw).strip()
        head = len(line) <= HEAD_MAX and not re.search(r"\d", line) and HEAD.fullmatch(line)
        if not line or len(line) > LINE_MAX or line in seen or head or ADMIN.search(line):
            continue
        kind = next((k for k, rx in KINDS if rx.search(line)), None)
        if kind:
            seen.add(line)
            out.append({"kind": kind, "text": line})
    return out


def lines(facts: list[dict]) -> str:
    """AI에 줄 글: 종류 이름과 가이드 줄을 한 줄씩."""
    return "\n".join(f"- {LABELS[f['kind']]}: {f['text']}" for f in facts)
