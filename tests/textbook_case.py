"""지어낸 교재 체험단 가이드 (2026-12-08). 엔진끼리 어긋나던 일을 다시 만들어 보는 시험 재료예요. 실제 가이드가 아니에요.

키워드 항목과 글자 수 항목은 없고, 제품 이름은 띄어 쓴 여러 낱말이에요. 사진 조건 셋, 유료 강의 화면을 넣지 말라는 조건, 글 차례 지정이 있어요.
가이드 글에는 강의 낱말(무료강의·유료 강의 여섯 번)이 교재 낱말(제품 이름의 워크북까지 다섯 번)보다 많아요.
"""

PRODUCT = "하루십분 영어 회화 워크북"
DISCLOSURE = "업체로부터 교재를 제공받아 작성한 글입니다"
GUIDE = f"""{PRODUCT} 체험단 안내
교재와 함께 무료강의를 들으며 공부한 후기를 써 주세요.
무료강의 링크는 따로 보내 드려요.
사진 1: 교재 표지와 내부 페이지 사진
사진 2: 무료강의를 틀어 두고 문제를 푸는 장면
사진 3: 무료강의 재생 화면을 찍은 사진
유료 강의 화면은 넣지 마세요.
글 차례: 교재 소개, 무료강의 소개, 공부한 방법, 느낀 점 순서로 써 주세요.
협찬 문구: {DISCLOSURE}
"""
MEMO = "출퇴근 지하철에서 하루 십 분씩 들었음. 무료강의 발음 설명이 쉬웠음. 2주 동안 매일 했음"


def _quote(text: str) -> dict:
    start = GUIDE.index(text)
    return {"text": text, "start": start, "end": start + len(text)}


def _cond(cid: str, kind: str, label: str, quote: str, countable: bool = True, **params) -> dict:
    return {"id": cid, "type": kind, "label": label, "countable": countable, "params": params, "guide_quote": _quote(quote)}


CONDITIONS = {"version": "0.4", "platform": None, "campaign_type": "체험", "conditions": [
    _cond("c1", "disclosure", "협찬 문구", DISCLOSURE, phrase=DISCLOSURE, position="any"),
    _cond("c2", "judgment", "교재 표지와 내부 페이지 사진", "교재 표지와 내부 페이지 사진", False,
          question="교재 표지와 내부 페이지 사진이 있는가", about="photo"),
    _cond("c3", "judgment", "무료강의를 틀어 두고 문제를 푸는 장면", "무료강의를 틀어 두고 문제를 푸는 장면", False,
          question="무료강의를 틀어 두고 문제를 푸는 장면 사진이 있는가", about="photo"),
    _cond("c4", "judgment", "무료강의 재생 화면을 찍은 사진", "무료강의 재생 화면을 찍은 사진", False, question="무료강의 재생 화면을 찍은 사진이 있는가", about="photo"),
    _cond("c5", "judgment", "유료 강의 화면 넣지 않기", "유료 강의 화면은 넣지 마세요.", False,
          question="유료 강의 화면을 넣지 않았는가", about="photo"),
    _cond("c6", "judgment", "글 차례", "글 차례: 교재 소개, 무료강의 소개, 공부한 방법, 느낀 점 순서로 써 주세요.", False,
          question="교재 소개, 무료강의 소개, 공부한 방법, 느낀 점 순서인가"),
]}
