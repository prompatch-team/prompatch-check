"""엔진 안에서만 쓰는 말 목록과 막기 (2026-12-12, 테스터 의견). 화면에 나가는 엔진 글에 이 말이 있으면 안 돼요.

블로거는 "쓰임 쪽", "끼니 말", "글 꼴"이 무엇인지 몰라요. 코드와 지시문에서 부르는 이름이 문장으로 새어 나간 것이에요.
- AI가 쓴 글에 있으면 reader.problems가 까닭을 붙여 한 번 다시 불러요. 그래도 남으면 plain이 그 문장을 쉬운 말 틀로 바꿔요.
- 코드가 쓰는 문장(promreader의 까닭 한 줄)은 처음부터 이 말 없이 써요 (tests/reader/test_inner_words.py가 모든 갈래를 봐요).
- 가이드·제품 이름·키워드에 있는 말은 막지 않아요 ("스토리 카페"의 story처럼 가이드가 쓴 말이에요).

이름표(축 이름과 값, 유형 이름, 블록 이름)를 새로 더하면 여기 INNER나 ORDINARY 가운데 한 곳에 꼭 넣어야 해요. 넣지 않으면 시험이 실패해요.
"""
from __future__ import annotations

import re

from . import promreader_names as names

# 축 이름·유형 이름은 이름표에서 바로 읽어요. 이름표를 고치면 같이 바뀌어요
AXIS_TITLES = [a["title"] for a in names.AXES.values()]
TYPE_NAMES = [x for pair in names.TYPES.values() for x in pair]
# 코드와 지시문이 따로 부르는 말. 앞뒤를 보는 것은 무늬로, 나머지는 글자 그대로예요
INNER = ["우리 기준", "글 꼴", "훑기", "기준별로", "겪어 본 듯이", "나중에 쓸 것", "한눈에 정리", "위치 한 줄", "구하는 길", "세부 블록", "블록",
         "참고값", "기본값", "가설", "독자 유형", "독자 엔진", "서브 엔진", "PromReader", "ICP", "USP"]
PATTERNS = [r"(?:쓰임|분위기|저장|훑기|실속|특별함|읽는|끝까지)\s*쪽(?=이|으로|에|은|을|[\s,.!?)]|$)",
            r"(?:끼니|지역|평가|경험|효능|혜택|꾸밈)\s*말(?=이|을|은|도|로|[\s,.!?)]|$)", r"지역\s*·\s*끼니", r"(?<![A-Za-z])[QT][GP][VM][JB](?![A-Za-z])"]
# 이름표·블록 이름이지만 블로거도 흔히 쓰는 말이라 막지 않아요. 업종 블록(promreader.INDUSTRY의 "들어가는 길", "대표 메뉴" 같은 것)도 모두 흔한 말이라 막지 않아요
# (막으면 멀쩡한 글 차례까지 걸려요)
ORDINARY = {"훑어봐요", "끝까지 읽어요", "지금 쓸 것", "실속", "특별함",
            "총평", "대표 사진", "정리", "정리 표", "아쉬운 점", "위치", "가는 길", "지도", "링크", "협찬 문구", "마무리 · 태그", "가이드가 정한 첫 문단"}


def finder(schema: dict, system: str):
    """찾는 함수를 만들어요: (글, 가이드 등 아는 글) → 걸린 말 또는 None. AI 답의 칸 이름과 지시문의 표시 이름도 저절로 모아요."""
    code = set(re.findall(r"<([a-z_]+)>", system)) | set(names.AXES) | {k for a in names.AXES.values() for k in a if k != "title"}

    def walk(node: dict) -> None:
        for k, v in (node.get("properties") or {}).items():
            code.add(k)
            walk(v)
        code.update(x for x in node.get("enum") or [] if isinstance(x, str))
        if isinstance(node.get("items"), dict):
            walk(node["items"])

    walk(schema)
    words = sorted({*INNER, *AXIS_TITLES, *TYPE_NAMES, *code}, key=len, reverse=True)
    one = lambda w: (rf"(?<![A-Za-z_]){re.escape(w)}(?![A-Za-z_])" if w.isascii() else r"\s*".join(map(re.escape, w.split())))
    rx = re.compile("|".join([*PATTERNS, *map(one, words)]), re.IGNORECASE)

    def find(text, known: str = "") -> str | None:
        have = "".join((known or "").split()).lower()
        return next((m.group() for m in rx.finditer(text or "") if "".join(m.group().split()).lower() not in have), None)

    return find


MARK = "블로거가 모르는 안쪽 말"            # 다시 부르는 까닭의 표시. 다시 불러도 남으면 코드가 바꾸므로 "못 넘은 기준"으로 세지 않아요 (reader.build)

# 쉬운 말 틀: 칸마다 (가서 쓸 때, 받아서 쓰거나 화면으로 쓸 때)
PLAIN = {"who": ("처음 가 보는 사람", "처음 사 보는 사람"), "situation": ("어디로 갈지 고민하는", "무엇을 살지 고민하는"), "when": ("가기 전에", "사기 전에"),
         "wants": ("나에게 맞는 곳인지", "나에게 맞는 제품인지"), "alternative": ("비슷한 다른 곳", "비슷한 다른 제품"),
         "reason": ("가이드가 소개한 이곳의 특징", "가이드가 소개한 제품의 특징"), "cover_photo": ("가게의 대표 메뉴나 자리가 잘 보이는 장면", "제품 전체가 잘 보이는 장면"),
         "line": ("가기 전에 볼 점을 정리했어요.", "사기 전에 볼 점을 정리했어요."), "title": ("가기 전에 볼 점", "사기 전에 볼 점"),
         "part": ("이어서 소개할 내용",) * 2, "why": ("읽는 사람이 이 자리에서 궁금해할 내용이에요",) * 2}


def plain(data: dict, hit, title: str = "") -> dict:
    """AI 답에서 안쪽 말이 남은 글만 쉬운 말 틀로 바꾼 사본. hit(글)은 걸린 말 또는 None, title은 제목 틀 앞에 붙일 메인 키워드예요."""
    i = 0 if data.get("meet") not in ("ship", "online") else 1
    fix = lambda text, key: PLAIN[key][i] if isinstance(text, str) and hit(text) else text
    rows = lambda key, fields: [{**r, **{k: fix(r.get(k), name) for k, name in fields.items() if k in r}} if isinstance(r, dict) else r for r in data.get(key) or []]
    heads = lambda text: f"{title} {PLAIN['title'][i]}".strip() if isinstance(text, str) and hit(text) else text
    return {**data, "readers": rows("readers", {k: k for k in ("who", "situation", "when", "wants", "alternative")}),
            "reasons": rows("reasons", {"text": "reason"}), "order": rows("order", {"part": "part", "why": "why"}),
            "title": heads(data.get("title")), "more_titles": [heads(t) for t in data.get("more_titles") or []],
            "first_lines": [fix(x, "line") for x in data.get("first_lines") or []], "cover_photo": fix(data.get("cover_photo"), "cover_photo"),
            "to_check": [x for x in data.get("to_check") or [] if not (isinstance(x, str) and hit(x))]}
