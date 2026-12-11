"""규칙 엔진: 조건 목록 + 점검 요청 → 점검 결과 (contracts 0.4).

- 셀 수 있는 조건은 전부 여기서 코드로 판정해요. LLM을 부르지 않아요.
- 받은 가이드·원고 글을 화면이나 로그, 파일에 남기지 않아요. 이 파일에서는 출력 함수와 로그 모듈을 쓰지 않아요.
- 위치는 코드 포인트(파이썬 문자열 위치)예요. end는 포함하지 않아요.
- 같은 입력이면 항상 같은 결과가 나와요.
- "도움이 될 팁"(tips)은 판정과 따로예요. 상태가 없고 요약 개수에 들어가지 않아요.
"""
from __future__ import annotations

import bisect
import json
import os
import re
import unicodedata

from . import phrases

VERSION = "0.4"
MARKS = {"[사진]": "photo", "[동영상]": "video", "[지도]": "map"}
# 네이버 글쓰기 화면에서 본문을 복사하면 같이 딸려 오는 편집 화면 줄. 줄 전체가 이것과 같을 때만 빼요.
EDITOR_LINES = {"대표사진 삭제", "대표사진 설정", "AI 활용 설정", "사진 설명을 입력하세요.", "동영상 설명을 입력하세요.",
                # 2026-11-27 글쓰기 화면 복사 시험(samples/editor/)에서 찾은 단추 글자: 대표 지정, 슬라이드 넘기기, 정렬, 지우기
                "대표", "이전 이미지", "다음 이미지", "이전 이미지다음 이미지", "이전 이미지 다음 이미지",
                "오른쪽 정렬", "왼쪽 정렬", "가운데 정렬", "삭제", "사진 삭제", "이미지 삭제", "이미지 썸네일 삭제"}
PHOTO_LINES = ("대표사진 삭제", "대표사진 설정")       # 사진 하나에 이 줄이 하나씩 붙는다고 봐요 (실제 에디터로 확인할 것)
HIDDEN = re.compile("[​⁠﻿\r]")        # 숨은 문자(apps/web-legacy/analyze.js의 zw와 같은 것)와 \r. 글자 수에 넣지 않아요

# 발행된 글을 보기 화면에서 복사하면 딸려 오는 줄 (실제 보기 화면에서 본 모양). 글자 수와 키워드 찾기에서 빼요.
# 줄 전체(공백은 하나로 묶어서)가 이것과 같거나, 아래 모양일 때만 빼요.
VIEWER_LINES = {"프로파일", "URL 복사 이웃추가", "본문 기타 기능", "접기/펴기", "Previous imageNext image", "인쇄", "태그",
                "AI 활용", "이웃추가본문 기타 기능", "이웃추가"}            # 뒤의 둘: 모바일 보기 화면 머리 (2026-11-27)
VIEWER_PREFIX = ("저작자 명시 필수", "블로그 보내기")
# [출처] 제목|작성자 이름 — 본문에 쓴 "[출처] 네이버 지식백과" 같은 인용 줄과 헷갈리지 않게 "|작성자"가 있을 때만
SOURCE_LINE = re.compile(r"\[출처\].*\|작성자.*")
# 작성자 ・ 2026. 11. 15. 12:08, 또는 방금 올린 글의 "2시간 전", "어제"
AUTHOR_DATE = re.compile(r".{1,40}\s・\s(\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\..*|\d+\s*(초|분|시간|일)\s*전|방금\s*전|어제.*)")
LIKES = re.compile(r"공감\s*\d*\s+이 글에 공감한 블로거.*")                          # 공감 12 이 글에 공감한 블로거 … 댓글 쓰기
BARE_DOMAIN = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+", re.I)                          # 링크 카드 맨 아래 도메인 줄
VIDEO_TITLE = re.compile(r".*\(\d+\)")                                                # 접기/펴기 다음 동영상 제목 "글 제목 (1)"
AI_MARK = "AI 활용"           # 보기 화면의 "AI 활용" 표시 줄 (네이버가 붙이는 표시인지는 확인 필요)
HEADER_LINES = 5              # 맨 위 몇 줄 안에 "프로파일"이 있으면 그 위(제목·카테고리)는 머리로 봐요 (우리 기준)
SENTENCE = re.compile(r"[^.!?\n]+")
URL = re.compile(r"https?://[^\s<>\"'()\[\]]+")
INLINE_MARK = re.compile("|".join(re.escape(m) for m in MARKS))      # 줄 가운데에 글자로 들어온 "[사진]" 같은 자리 글자
WORD_CHAR = re.compile(r"[0-9A-Za-z가-힣]")



def _setting(name: str, default: int) -> int:
    """환경 변수의 양의 정수 설정. 없거나 잘못된 값이면 기본값이에요."""
    value = os.environ.get(name, "")
    return int(value) if value.isdigit() and int(value) > 0 else default


EXTRA_LINK_LIMIT = 3          # p4: 가이드 필수 링크 밖의 링크가 이 수를 넘으면 알림 (우리 기준)
# p3: 가이드 요구 횟수의 이 배수를 넘으면 "확인해 보세요" (우리 기준. 네이버 공식 숫자는 없어요)
KEYWORD_REPEAT_FACTOR = _setting("PROMPATCH_KEYWORD_REPEAT_FACTOR", 2)
# 글자 수 기준 (2026-11-27 카티 결정): "네이버 블로그 본문 글 블록에 쓴 글자"
#   - 서식(HTML)이 있으면 화면(analyze.js)이 스마트에디터 구조로 글 블록 글자만 draft_text에 넣어요.
#     글 중간에 직접 쓴 #해시태그와 주소도 글 블록이라 세요.
#   - 글만 있으면 보기 화면에서 딸려 온 줄(viewer_skip)을 빼서 최대한 같게 맞추고 "글자만으로 센 값"이라고 적어요.
#   - 사진 설명(캡션): 요청의 captions 자리. 늘 세요 (2026-12-05 카티 결정. 끄는 설정은 없어요).
TITLE_REPEAT_MIN = 2          # p3: 제목 안에 같은 키워드가 이 횟수 이상이면 "직접 볼 것" (우리 기준. 공식 숫자는 없어요)
BODY_FRONT_CHARS = 300        # 본문 키워드 위치 안내: 본문 앞 300자 안에 한 번 나오면 "앞부분" (우리 기준)
MAX_SPANS = 200               # 항목 하나가 돌려주는 위치 개수의 상한 (응답이 한없이 커지는 것을 막아요)
CHARS_PER_PHOTO = 30          # p5: 사진 1장당 공백 제외 글자 수가 이보다 적으면 알림 (우리 기준)
FLAT_MIN_CHARS = 300          # 구조가 빠진 붙여넣기: 서식 없이 띄어쓰기 빼고 이 글자 수 이상인데 (우리 기준)
FLAT_MAX_LINES = 2            # 글 있는 줄이 이 수 이하면 줄바꿈이 빠진 것으로 봐요 (우리 기준)
COPY_CHARS = 20               # p8: 가이드와 띄어쓰기를 빼고 이 글자 수를 넘게 똑같은 구절이면 알림 (우리 기준. 공식 숫자는 없어요)

BASIS = {
    "p1": "공정위 추천·보증 심사지침(2024-12-01 시행), 네이버 D.I.A.+(2020-11-18)",
    "p2": "공정위 추천·보증 심사지침(2024-12-01 시행)",
    "p3": "네이버 콘텐츠 작성 가이드(2026-05-26) \"맥락과 관계 없는 키워드를 억지로 끼워 넣지 마세요\"",
    "p4": "네이버 콘텐츠 작성 가이드(2026-05-26) \"외부로 이동하는 URL을 과도하게\"",
    "p5": "네이버 콘텐츠 작성 가이드(2026-05-26) \"핵심 내용은 텍스트로도\"",
    "p6": "ㄹ 체험단 기자단 가이드 \"직접 체험한 것처럼 여겨지는 표현 및 내용은 사용 불가\", "
          "공정위 심사지침 개정(2026-06-01 시행)",
    "p8": "네이버 검색 공식블로그(2020-10-14) \"업체가 전달한 원고를 올리지 않습니다.\" "
          "몇 자부터 알릴지는 우리 기준이에요(공식 숫자 없음)",
    "p10": "네이버 콘텐츠 작성 가이드(2026-05-26) \"반복적인 키워드 나열\" … \"걸러질 가능성이 높습니다\", "
           "네이버 검색 공식블로그(2016) \"제목은 글의 내용을 대표할 수 있는, 명확하고 간결한 것이 좋습니다.\"",
    "p9": "우리 기준, 공식 근거 아님: PromPatch AI 초안이 블로거가 자기 경험으로 바꿔 쓸 자리에 붙인 [예시] 표시가 남아 있어요 (2026-12-02 카티 결정)",
    "p11": "공정위 추천보증심사지침(2024-12-01 시행) 예시 \"추천글을 작성한 후, 구매대금을 환급받는 경우\", "
           "공정위 안내서 Q&A(2025-12-02) \"경제적 이해관계를 표시해야 합니다.\" "
           "직접 샀다는 말을 짚는 것은 우리 기준이에요(공식 근거 아님). 사실일 수 있어서 막지 않고 직접 보게 해요 (2026-12-03 카티 결정)",
    "p7": "우리 기준, 공식 근거 아님: 일부 체험단 플랫폼 가이드에 생성형 AI 이용을 막는 안내가 흔해요. \"AI 활용\" 표시가 네이버가 붙이는 것인지는 확인 필요",
}
PATTERN_NOTE = "네이버·공정위가 불리하다고 밝힌 패턴이에요"     # p1 (근거가 둘 다)
FTC_NOTE = "공정위가 부적절하다고 밝힌 표현이에요"               # p2
# 숫자만 우리가 정한 원칙 점검(p3, p4, p5, p8)의 설명: 공식 방향과 우리 숫자를 나눠 적어요 (2026-12-01)
LINK_NOTE = "네이버는 홍보만을 위한 바깥 링크를 지나치게 넣지 말라고 안내해요"        # p4 (2026-12-01 카티가 정한 문구)
TEXT_NOTE = "네이버는 핵심 내용을 글로도 적으라고 안내해요"                          # p5
OURS_NUMBER = "이 숫자는 우리 기준이에요"
OURS_COUNT = "횟수 기준은 우리 기준이에요"                                           # p3
# p3: 공식 숫자 기준이 없어서 공식 안내 문장만 옮겨요. 직접 볼 것이라 설명에 "줄일지 직접 확인해 주세요"를 앞에 둬요 (p4와 같아요)
KEYWORD_NOTE = "네이버는 관련 없는 키워드를 억지로 넣지 말라고 안내해요"
# p3 제목: 네이버 검색 공식블로그(2016) "제목은 글의 내용을 대표할 수 있는, 명확하고 간결한 것이 좋습니다". 횟수 기준은 우리가 정했어요
TITLE_REPEAT_NOTE = "한 번으로 줄일지 확인해 보세요. 네이버는 제목을 명확하고 간결하게 쓰라고 안내해요"
TITLE_UNKNOWN = "제목을 몰라서 아직 못 봤어요. 제목을 적어 주시면 함께 볼게요"
# 가이드가 이름을 넣을 자리로 둔 말 ("[매장명] 방문 후기"의 [매장명]). 글자 그대로 찾을 말이 아니에요 (2026-12-10. 낱말 목록은 우리 기준)
# 점검 요청에는 제품 이름이 없어서 직접 확인으로 둬요. 초안은 블로거가 확인한 이름으로 바꿔요 (packages/draft/draft.py의 named)
NAME_SLOT = re.compile(r"[\[(【<{]?(?<![가-힣])(?:매장|제품|업체|상호|브랜드|가게|상품|업장)명[\])】>}]?")
SLOT_NOTE = "가이드의 {slot}은 이름을 넣을 자리예요. 실제 이름을 넣었는지 직접 확인해 주세요"
# 협찬 문구·표기에서는 괄호로 감싼 "[출판사명]" 같은 말도 이름 자리로 봐요 (2026-12-10. 초안이 이름을 채우는 NAME_SLOT은 그대로)
ANY_SLOT = re.compile(NAME_SLOT.pattern + r"|[\[【<{][가-힣]{1,6}명[\]】>}]")
SLOT_JOSA = (("으로", "(?:으로|로)"), ("로", "(?:으로|로)"), ("과", "[과와]"), ("와", "[과와]"), ("이", "[이가]"), ("가", "[이가]"),
             ("은", "[은는]"), ("는", "[은는]"), ("을", "[을를]"), ("를", "[을를]"))
SLOT_GAPS_MAX = 2


def phrase_spans(text: str, phrase: str) -> list[tuple[int, int]]:
    """가이드 문구가 든 자리. 문구 속 이름 자리는 아무 이름과 맞고, 바로 뒤 조사는 받침에 따라 달라도 돼요 (2026-12-10).
    이름 자리를 채우지 않고 "[매장명]"·"○○"를 그대로 둔 곳은 문구가 든 자리가 아니에요 (2026-12-10 품질 점검 #3)."""
    parts = ANY_SLOT.split(phrase)
    if len(parts) == 1:
        return [(s, s + len(phrase)) for s in find_all(text, phrase)]
    # 이름 자리마다 되짚기가 30배씩 늘어요. 셋부터는 찾지 않아요 (긴 글에서 서버가 멈추지 않게. 글자 그대로 있으면 채우지 않은 것이에요)
    if len(parts) > SLOT_GAPS_MAX + 1:
        return []
    pattern = re.escape(parts[0])
    for part in parts[1:]:
        josa = next(((j, alt) for j, alt in SLOT_JOSA if part.startswith(j)), ("", ""))
        pattern += r"([^\n]{1,30}?)" + josa[1] + re.escape(part[len(josa[0]):])
    unfilled = lambda gap: ANY_SLOT.fullmatch(gap.strip()) or GUIDE_BLANK.search(gap)
    return [m.span() for m in re.finditer(pattern, text) if not any(unfilled(g) for g in m.groups())]


SLOT_BLANK = r"(?:" + ANY_SLOT.pattern + r"|[○◯△□]{2,}|ㅇㅇ|(?<![A-Za-z])(?:OO|XX)(?![A-Za-z]))"


def slot_left(text: str, phrase: str) -> bool:
    """가이드 문구를 옮겼는데 이름 자리를 "[매장명]" 그대로나 "○○"로 남겼는지 (2026-12-10. 초안은 이름을 모르면 ○○로 채워요)."""
    parts = ANY_SLOT.split(phrase)
    if len(parts) > SLOT_GAPS_MAX + 1:
        return phrase in text
    pattern = re.escape(parts[0])
    for part in parts[1:]:
        josa = next(((j, alt) for j, alt in SLOT_JOSA if part.startswith(j)), ("", ""))
        pattern += SLOT_BLANK + josa[1] + re.escape(part[len(josa[0]):])
    return re.search(pattern, text) is not None


# 화면 문구 (docs/plain-words.md): "(지금 N · 가이드 M 이상)" 모양으로 목표 숫자를 같이 보여 줘요.
# 가이드의 이상·이하를 그대로 써요. "넘게", "보다 많이"로 바꾸지 않아요.
def now(actual: int, need: int, unit: str, op: str = "이상") -> str:
    return f"(지금 {actual:,}{unit} · 가이드 {need:,}{unit} {op})"


def ieyo(unit: str) -> str:
    """단위 뒤의 "이에요/예요" (장이에요, 개예요)."""
    last = unit[-1] if unit else "요"
    return "이에요" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "예요"


# ── 원고 읽기 ────────────────────────────────────────────────────────────

class Draft:
    """점검 요청에서 판정에 쓰는 값을 한 번만 계산해 둬요."""

    def __init__(self, request: dict):
        self.req = request
        # 태그 칸까지 세는 방식의 키워드들 (check가 조건을 보고 채워요). 이 키워드는 횟수·반복·제목 키워드를 모두 같은 낱말만으로 봐요
        self.exact_words: set[str] = set()
        self.title_locked = False                    # 가이드가 제목을 정했는지 (check가 title_lock으로 채워요)
        # 자모가 나뉜 한글(NFD)은 합친 글자(NFC)로 바꿔 찾고 세요. 길이가 달라지니 원래 위치로 돌아갈 표를 둬요.
        self.title, self.title_map = nfc(request.get("title"))      # 제목 None = 모름
        draft, self.body_map = nfc(request["draft_text"])
        self.by_user = request.get("counts_source") == "user"
        self.text_mode = request.get("input_mode") == "text"
        # 체험단 배너가 글 맨 위에 있는지 (화면이 서식에서 찾아요). 글만 붙여 넣으면 그림을 못 봐서 None(모름)
        banner = request.get("banner_top")
        self.banner_top = banner if isinstance(banner, bool) and not self.text_mode else (None if self.text_mode else False)
        # 배너 후보 (2026-12-01): 글 맨 위에 있는 네이버 밖 주소 사진의 사이트 이름 (화면이 서식에서 찾아요). 목록에 없는 체험단 배너일 수 있어요
        guess = request.get("banner_candidate_host")
        self.banner_guess = guess.strip()[:80] if isinstance(guess, str) and guess.strip() and not self.text_mode and not self.banner_top else None

        # 원고를 줄마다 한 번 훑어서 두 가지를 만들어요.
        # - self.text: 찾을 때 쓰는 사본. 편집 화면 줄과 숨은 문자만 있는 줄을 같은 길이의 빈칸으로 바꿔요.
        #   길이가 원고와 같아서, 여기서 찾은 위치가 그대로 원고(draft_text)의 위치예요.
        # - body: 글자 수를 세는 본문. [사진] [동영상] [지도] 줄과 편집 화면 줄을 빼고, 숨은 문자와 \r을 지워요.
        search, counted = [], []
        self.inline_marks = 0          # 줄 가운데에 글자로 들어온 자리 글자 수 (줄바꿈이 빠진 붙여넣기)
        self.editor_lines = self.editor_photos = self.caption_lines = 0
        lines = draft.split("\n")
        skip = viewer_skip(lines)
        self.viewer_lines = sum(_key(lines[i]) not in EDITOR_LINES for i in skip)    # 편집 화면 줄과 겹치면 편집 화면 줄로만 세요        # 글만 붙여 넣었을 때만: 글쓰기 화면 블록의 동영상 제목·링크 카드 설명·지도 장소 이름과 주소 (서식이 있으면 구조로 이미 빠져요)
        # 맨 아래 태그 칸 (태그 칸까지 세는 키워드 횟수에만 써요, 2026-11-28). 요청의 tag_area(서식에서 찾았거나 블로거가 적은 것)와,
        # 보기 화면 줄 빼기로 뺀 줄 중 "#태그"로만 된 줄을 합쳐요(같은 태그는 한 번). "+11"처럼 접힌 태그는 글자가 없어서 수만 알아요
        tags = [w for i in sorted(skip) if (k := _key(lines[i])) and all(w.startswith("#") for w in k.split()) for w in k.split()]
        given = [nfc(t)[0] for t in request.get("tag_area") or [] if isinstance(t, str) and t.strip()]
        self.tag_area = list(dict.fromkeys(t.strip().lstrip("#") for t in given + tags))
        filled = [i for i, line in enumerate(lines) if _key(line)]
        last = _key(lines[filled[-1]]) if filled else ""
        self.hidden_tags = int(last[1:]) if not given and filled and filled[-1] in skip and MORE_TAGS.fullmatch(last) else 0
        editor = editor_skip(lines) - skip if self.text_mode else set()
        skip |= editor
        captions = [(s, e) for c in request.get("captions") or []
                    if (s := self.to_norm(c.get("start"))) is not None and (e := self.to_norm(c.get("end"))) is not None]
        self.ai_marks, pos = [], 0
        for i, line in enumerate(lines):
            clean = HIDDEN.sub("", line)
            key = clean.strip()
            if " ".join(key.split()) == AI_MARK:
                at = pos + line.index("AI")
                self.ai_marks.append((at, at + len(AI_MARK)))
            caption = bool(key) and any(s <= pos and pos + len(line) <= e for s, e in captions)
            pos += len(line) + 1
            if key in EDITOR_LINES or i in editor:
                self.editor_lines += 1
                self.editor_photos += key in PHOTO_LINES
            drop = key in EDITOR_LINES or i in skip
            if drop and counted and not counted[-1].strip():
                counted.pop()           # 뺀 줄 바로 앞의 빈 줄도 빼요 (서식으로 센 값과 공백 포함 수를 맞춰요)
            search.append(" " * len(line) if not key or drop else line)
            # 사진 설명 줄: 찾는 사본에도 글자 수에도 넣고, 몇 줄인지 설명에 적어요
            self.caption_lines += caption and not drop
            if key not in MARKS and not drop:
                marks = len(INLINE_MARK.findall(clean))
                self.inline_marks += marks
                counted.append(INLINE_MARK.sub("", clean) if marks else clean)      # 자리 글자는 글자 수에 넣지 않아요
        self.text = "\n".join(search)
        body = "\n".join(counted)
        self.chars = len(re.sub(r"\s", "", body))        # 공백 제외
        # 공백 포함 = 문단 안의 글자와 띄어쓰기만 (2026-11-28 카티 결정). 줄바꿈·빈 줄·줄 앞뒤 공백은 세지 않아요.
        # 그래서 보기 화면·글쓰기 화면·글만 붙여넣기 어디서 복사해도 같은 값이에요
        self.chars_with_spaces = sum(len(line.strip()) for line in counted)
        # 구조가 빠진 붙여넣기 (2026-12-01, 우리 기준): 자리 글자가 줄 가운데에 있거나, 글만 붙여 넣었는데 글이 긴데도 글 있는 줄이
        # 거의 없을 때. 줄바꿈이 없으면 첫 문단과 사진 자리를 알 수 없어요. 서식째 읽은 글(확장, 글쓰기 화면 복사)은 문단이 그대로라서
        # 줄 수로는 보지 않아요 (사진을 아직 안 넣은 쓰는 중인 글을 잘못 알리지 않으려고요)
        self.flat = bool(self.inline_marks) or (self.text_mode and self.chars >= FLAT_MIN_CHARS
                                                and sum(1 for line in counted if line.strip()) <= FLAT_MAX_LINES)

        self.first_para = self._first_paragraph()
        self.sentences = [
            (m.start() + len(m.group()) - len(m.group().lstrip()), m.start() + len(m.group().rstrip()))
            for m in SENTENCE.finditer(self.text)
            if m.group().strip() and m.group().strip() not in MARKS
        ]
        self.sentence_starts = [start for start, _ in self.sentences]
        self.links = self._links()
        self.map_starts = [p for m in request.get("media") or []
                           if m.get("kind") == "map" and (p := self.to_norm(m.get("start"))) is not None]

    def to_norm(self, pos):
        """요청에 적힌 원고 위치 → 찾는 사본(NFC)의 위치. 글자 경계가 아니면 None."""
        if not isinstance(pos, int) or isinstance(pos, bool):
            return None
        if self.body_map is None:
            return pos
        starts = self.body_map[0]
        i = bisect.bisect_left(starts, pos)
        return i if i < len(starts) and starts[i] == pos else None

    def to_orig(self, s: dict) -> None:
        """찾은 위치(NFC 사본 기준)를 받은 원고 그대로의 위치로 바꿔요."""
        table = self.title_map if s.get("field") == "title" else self.body_map
        if table and s["end"] > s["start"]:
            s["start"], s["end"] = table[0][s["start"]], table[1][s["end"] - 1]

    def _first_paragraph(self) -> tuple[int, int]:
        """본문 첫 문단: 첫 글 줄부터 첫 빈 줄(또는 첫 미디어 줄) 전까지."""
        start = end = None
        pos = 0
        for line in self.text.split("\n"):
            blank_or_mark = not line.strip() or line.strip() in MARKS
            if start is None:
                if not blank_or_mark:
                    start = pos
                    end = pos + len(line)
            elif blank_or_mark:
                break
            else:
                end = pos + len(line)
            pos += len(line) + 1
        return (start, end) if start is not None else (0, 0)

    def _links(self) -> list[dict]:
        """요청의 links와 본문에 적힌 주소를 모아, 같은 주소는 하나로 세요."""
        found: dict[str, dict] = {}

        def add(url: str, start):
            key = norm_url(url)
            if not key:
                return
            span = None
            if isinstance(start, int) and self.text[start:start + len(url)] == url:
                span = body_span(start, start + len(url))
            item = found.setdefault(key, {"url": url, "span": None})
            item["span"] = item["span"] or span

        for link in self.req.get("links") or []:
            add(link.get("url") or "", self.to_norm(link.get("start")))
        for m in URL.finditer(self.text):
            url = m.group().rstrip(".,;:!?")
            add(url, m.start())
        return list(found.values())

    def sentence_at(self, pos: int) -> tuple[int, int]:
        """pos가 든 문장의 위치. 끝에는 마침표(. ! ?)까지 넣어요."""
        for start, end in self.sentences:
            if start <= pos < end:
                while end < len(self.text) and self.text[end] in ".!?":
                    end += 1
                return start, end
        return pos, pos + 1

    def text_after(self, pos: int) -> bool:
        """pos가 있는 줄 뒤에 글 문단이 있는지. 빈 줄, 해시태그 줄, 주소 줄, [사진] 같은 자리 표시 줄은 글이 아니에요."""
        for line in self.text[pos:].split("\n")[1:]:
            words = line.split()
            if words and line.strip() not in MARKS and not all(w.startswith("#") or URL.fullmatch(w) for w in words):
                return True
        return False

    def in_first_para(self, pos: int) -> bool:
        return self.first_para[0] <= pos < self.first_para[1]


def _key(line: str) -> str:
    return " ".join(HIDDEN.sub("", line).split())


def viewer_skip(lines: list[str]) -> set[int]:
    """보기 화면에서 딸려 온 줄 번호: 머리(제목·카테고리·프로파일·작성자 줄), 꼬리(CCL, 태그 목록, 공감, [출처]),
    링크 카드 글(주소 줄 아래 상품명·설명·도메인), 접기/펴기, 슬라이드 단추 글, 동영상 제목 줄."""
    keys = [_key(l) for l in lines]
    skip = set()
    filled = [i for i, k in enumerate(keys) if k]
    first = filled[:HEADER_LINES]
    for n, i in enumerate(first):
        if keys[i] in PROFILE_LINES:
            skip.update(j for j in range(i))         # 프로파일(모바일은 "프로필") 위는 제목과 카테고리
            skip.add(i)
            # 모바일: 프로필 → 작성자 이름 줄 → 날짜 줄이 따로 와요
            nxt = filled[n + 1:n + 3]
            if len(nxt) == 2 and len(keys[nxt[0]]) <= 20 and DATE_ONLY.fullmatch(keys[nxt[1]]):
                skip.update(nxt)
            break
    skip |= mobile_skip(keys, filled)
    in_tags = False
    for i, k in enumerate(keys):
        if not k:
            continue
        if (k in VIEWER_LINES or k.startswith(VIEWER_PREFIX) or SOURCE_LINE.fullmatch(k) or AUTHOR_DATE.fullmatch(k)
                or LIKES.fullmatch(k)):
            skip.add(i)
            in_tags = k == "태그"
            if k == "접기/펴기":
                nxt = next((j for j in range(i + 1, len(keys)) if keys[j]), None)
                if nxt is not None and VIDEO_TITLE.fullmatch(keys[nxt]):
                    skip.add(nxt)
            continue
        if in_tags and all(w.startswith("#") for w in k.split()):
            skip.add(i)                               # "태그" 아래 태그 목록
            continue
        in_tags = False
        if BARE_DOMAIN.fullmatch(k) and not URL.match(k):
            # 링크 카드: 주소 줄 → (빈 줄) → 상품명·설명 → (빈 줄) → 도메인 줄. 주소 줄을 찾을 때만 그 사이 글을 빼요
            # (주소 줄 자체는 글자 수 규칙 A대로 세고, 링크로도 세요)
            card, j = [i], i - 1
            while j >= 0 and i - j <= 6:
                if URL.fullmatch(keys[j]):
                    skip.update(card)
                    break
                if keys[j]:
                    card.append(j)
                j -= 1
    return skip


# ── 모바일 보기 화면 (2026-11-27 실제 모바일 화면에서 본 모양, 우리 기준) ─────────────────────────────
# 블록마다 앞뒤 기준 줄이 있을 때만 빼요. 블로거가 본문에 직접 쓴 줄은 기준 줄 사이가 아니면 남아요.
PROFILE_LINES = {"프로파일", "프로필"}
DATE_ONLY = re.compile(r"\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\.(\s*\d{1,2}:\d{2})?|\d+\s*(초|분|시간|일)\s*전|방금\s*전|어제.*")
MAP_ANCHOR = "© NAVER Corp."
MAP_TAIL = {"예약", "이 장소의 다른 글", "길찾기", "공유"}       # 끝 줄까지의 사이 줄(체크인 안내 등)도 함께 빠져요
DISTANCE = re.compile(r"\d+(\.\d+)?\s?(m|km)")
CARD_TITLE = re.compile(r".+\s-\s[^-]{1,30}")                                           # 링크 카드 제목 "글 제목 - 사이트"
TAG_LINE = re.compile(r"#[^\s#]+")
MORE_TAGS = re.compile(r"\+\d+")                                                        # 태그 칸의 "+11"
MAP_BACK = 12                 # 지도 블록 앞쪽 장소 정보(영업시간·주차 등)를 찾는 줄 수


def mobile_skip(keys: list[str], filled: list[int]) -> set[int]:
    """모바일 보기 화면의 블록 글 줄 번호 (서식이 있든 없든 써요. 서식에서는 이런 줄이 원래 없어요).
    - 지도: "© NAVER Corp." 줄을 기준으로 뒤의 장소 이름·주소·예약·"이 장소의 다른 글"(그 사이 줄 포함), 앞의 거리 줄,
      그리고 같은 장소 이름이 앞쪽에 다시 나오면 거기부터(영업시간·주차 안내 등).
    - 동영상: 길이 줄(00:02) 뒤 2줄 안에 "재생"이 있을 때, 길이·제목·재생·재생 수·좋아요·좋아요 수·다시 나오는 제목.
    - 상품·링크 카드: 도메인만 있는 줄 위 3줄 안에 "제목 - 사이트" 줄이 있으면 그 줄부터 도메인 줄까지.
    - 태그 칸: 글 맨 끝에 "#태그" 하나씩인 줄이 이어지고, "+숫자" 줄이 있거나 그 태그가 모두 본문에 이미 있을 때."""
    skip = set()
    pos = {i: n for n, i in enumerate(filled)}
    for n, i in enumerate(filled):
        k = keys[i]
        if k == MAP_ANCHOR:
            block = [i]
            after = filled[n + 1:n + 6]
            tail = max((m for m, j in enumerate(after) if keys[j] in MAP_TAIL), default=None)
            name = keys[after[0]] if after else None
            if tail is not None:
                block += after[:tail + 1]
            elif len(after) >= 2 and ADDRESS.fullmatch(keys[after[1]]):
                block += after[:2]
            else:
                name = None
            before = filled[max(0, n - MAP_BACK):n]
            if before and DISTANCE.fullmatch(keys[before[-1]]):
                block.append(before[-1])
            start = next((j for j in before if name and keys[j] == name), None)
            if start is not None:
                block += [j for j in before if j >= start]
            skip.update(block)
        elif DURATION.fullmatch(k):
            after = filled[n + 1:n + 3]
            play = next((m for m, j in enumerate(after) if keys[j] == "재생"), None)
            if play is None:
                continue
            titles = [keys[j] for j in after[:play]]
            block, m = [i] + after[:play + 1], n + play + 2
            for want in ("count", "좋아요", "count"):                # 재생 수 → 좋아요 → 좋아요 수
                if m < len(filled) and (keys[filled[m]].isdigit() if want == "count" else keys[filled[m]] == want):
                    block.append(filled[m])
                    m += 1
            if m < len(filled) and keys[filled[m]] in titles:        # 영상 아래에 다시 나오는 제목
                block.append(filled[m])
            skip.update(block)
        elif BARE_DOMAIN.fullmatch(k) and not URL.match(k):
            above = filled[max(0, n - 3):n]
            top = next((j for j in above if CARD_TITLE.fullmatch(keys[j])), None)
            if top is not None:
                skip.update(j for j in above if j >= top)
                skip.add(i)
    # 태그 칸: 글 맨 끝의 "+숫자"와 그 위 "#태그" 하나씩인 줄들
    end = len(filled)
    more = end > 0 and bool(MORE_TAGS.fullmatch(keys[filled[-1]]))
    if more:
        end -= 1
    run = []
    while end - 1 - len(run) >= 0 and TAG_LINE.fullmatch(keys[filled[end - 1 - len(run)]]):
        run.append(filled[end - 1 - len(run)])
    if run:
        earlier = " ".join(keys[j] for j in filled[:pos[run[-1]]]).split()
        if more or all(keys[j] in earlier for j in run):
            skip.update(run)
            if more:
                skip.add(filled[-1])
    return skip


# 글쓰기 화면에서 글만 복사했을 때 블록 글을 알아보는 모양 (2026-11-27, 우리 기준)
DURATION = re.compile(r"\d{1,2}:\d{2}(:\d{2})?")                                       # 동영상 길이 00:03
VIDEO_BLOCK_END = {"대표", "AI 활용 설정", "동영상 설명을 입력하세요."}
ADDRESS = re.compile(r"(서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청|충북|충남|전라|전북|전남|경상|경북|경남|제주)\S*"
                     r"(\s+\S+)*\s+\S+(시|군|구|읍|면|동|로|길)(\s+\S+)*")
SENTENCE_END = re.compile(r".*[.!?~요다]")


def editor_skip(lines: list[str]) -> set[int]:
    """글쓰기 화면에서 글만 복사했을 때 딸려 오는 블록 글의 줄 번호 (서식이 없을 때만 써요).
    - 동영상: 길이 줄(00:03)과 그 뒤 제목 줄(같은 제목이 두 번 올 수 있어요). 길이 줄 뒤 3줄 안에 "대표" 같은 편집 화면 줄이 있을 때만.
    - 링크 카드: "이미지 썸네일 삭제" 줄 뒤 도메인 줄까지의 제목·설명.
    - 지도: 주소 모양 줄(문장으로 끝나지 않는 것)과 바로 위 장소 이름 줄. 본문에 직접 쓴 주소 줄도 빠질 수 있어서
      글만 붙여 넣었을 때만 써요."""
    keys = [_key(l) for l in lines]
    filled = [i for i, k in enumerate(keys) if k]
    skip = set()
    for n, i in enumerate(filled):
        k = keys[i]
        if DURATION.fullmatch(k):
            after = filled[n + 1:n + 4]
            end = next((m for m, j in enumerate(after) if keys[j] in VIDEO_BLOCK_END), None)
            if end is not None:
                skip.add(i)
                skip.update(after[:end])                 # 길이 줄과 편집 화면 줄 사이 = 동영상 제목
        elif k == "이미지 썸네일 삭제":
            after = filled[n + 1:n + 5]
            dom = next((m for m, j in enumerate(after) if BARE_DOMAIN.fullmatch(keys[j]) and not URL.match(keys[j])), None)
            if dom is not None:
                skip.update(after[:dom + 1])
        elif len(k) <= 60 and ADDRESS.fullmatch(k) and not SENTENCE_END.fullmatch(k):
            skip.add(i)
            above = keys[filled[n - 1]] if n > 0 else ""
            if (above and len(above) <= 40 and not SENTENCE_END.fullmatch(above) and above not in MARKS
                    and above not in EDITOR_LINES and not URL.match(above)):
                skip.add(filled[n - 1])
    return skip


def guess_title(text: str) -> str | None:
    """보기 화면에서 복사한 글의 제목: [출처] 줄이 있으면 거기서, 없으면 머리 줄("프로파일", 모바일은 "프로필") 바로 위 줄.
    머리 줄은 글 맨 위 몇 줄 안에 있을 때만 봐요 (본문에 쓴 "프로필" 같은 낱말과 헷갈리지 않게). 없으면 None."""
    keys = [_key(l) for l in (text or "").split("\n")]
    for k in reversed(keys):
        if SOURCE_LINE.fullmatch(k):
            return k[len("[출처]"):].rsplit("|작성자", 1)[0].strip() or None
    filled = [i for i, k in enumerate(keys) if k]
    for i in filled[:HEADER_LINES]:
        if keys[i] in PROFILE_LINES:
            above = [x for x in keys[:i] if x]
            return above[-1] if above else None
    return None


def count_posts(text: str) -> int:
    """글 개수: 머리 줄("프로파일"/"프로필") 바로 다음(빈 줄 건너뜀)에 작성자 ・ 날짜 줄이 오거나,
    모바일처럼 작성자 이름 줄과 날짜 줄이 따로 오는 곳의 수. 보기 화면이 아니면 0이에요."""
    keys = [k for k in (_key(l) for l in (text or "").split("\n")) if k]

    def head(i: int) -> bool:
        if keys[i] not in PROFILE_LINES or i + 1 >= len(keys):
            return False
        return bool(AUTHOR_DATE.fullmatch(keys[i + 1])) or (
            i + 2 < len(keys) and len(keys[i + 1]) <= 20 and bool(DATE_ONLY.fullmatch(keys[i + 2])))
    return sum(head(i) for i in range(len(keys)))


# 앞 글자와 합쳐지는 글자: 결합 부호, 한글 가운뎃소리·끝소리 자모 (U+1160~11FF, U+D7B0~D7FF)
def _joins(ch: str) -> bool:
    return bool(unicodedata.combining(ch)) or "\u1160" <= ch <= "\u11ff" or "\ud7b0" <= ch <= "\ud7ff"


def nfc(text):
    """(NFC로 바꾼 글, 위치 표). 이미 NFC면 표는 None이에요.

    표는 (starts, ends): 바꾼 글의 k번째 글자가 원래 글의 starts[k]부터 ends[k] 전까지에서 왔다는 뜻이에요.
    합쳐지는 글자 묶음마다 따로 바꿔요. ponytail: 묶음 사이에서 합쳐지는 드문 글자는 합치지 않아요.
    """
    if text is None or unicodedata.is_normalized("NFC", text):
        return text, None
    out, starts, ends, i = [], [], [], 0
    while i < len(text):
        j = i + 1
        while j < len(text) and _joins(text[j]):
            j += 1
        piece = unicodedata.normalize("NFC", text[i:j])
        out.append(piece)
        starts += [i] * len(piece)
        ends += [j] * len(piece)
        i = j
    return "".join(out), (starts, ends)


def norm_url(url: str) -> str:
    return url.strip().rstrip("/")


def in_hashtag(text: str, pos: int) -> bool:
    """pos가 해시태그(#부터 공백 전까지) 안에 있는지."""
    while pos > 0 and not text[pos - 1].isspace():
        pos -= 1
        if text[pos] == "#":
            return True
    return False


def find_all(text: str, needle: str) -> list[int]:
    """겹치지 않게 앞에서부터 찾은 위치."""
    out, i = [], 0
    if not needle:
        return out
    while (i := text.find(needle, i)) != -1:
        out.append(i)
        i += len(needle)
    return out


def body_span(start: int, end: int) -> dict:
    return {"start": start, "end": end}


def span(field: str, start: int, end: int) -> dict:
    return {"start": start, "end": end, "field": "title"} if field == "title" else body_span(start, end)


def ordered(spans: list[dict]) -> list[dict]:
    """제목 먼저, 그다음 본문 앞에서부터. 같은 자리는 한 번만."""
    seen, out = set(), []
    for s in sorted(spans, key=lambda s: (s.get("field") != "title", s["start"], s["end"])):
        key = (s.get("field"), s["start"], s["end"])
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def fields(d: Draft, scope: str) -> tuple[list[tuple[str, str]], bool]:
    """scope에 맞는 (field, 글) 목록과, 제목을 몰라서 못 본 곳이 있는지."""
    if scope not in ("title", "body", "title_and_body"):
        raise ValueError("scope")
    out, unknown = [], False
    if scope != "body":
        if d.title is None:
            unknown = True
        else:
            out.append(("title", d.title))
    if scope != "title":
        out.append(("body", d.text))
    return out, unknown


def strs(value, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError("list of strings")
    if not value and not allow_empty:
        raise ValueError("empty list")
    return value


def number(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("number")
    return value


def quoted(items) -> str:
    return ", ".join(f'"{i}"' for i in items)


def capped(spans, note: str) -> tuple[list[dict], str]:
    """위치가 너무 많으면 앞에서부터 MAX_SPANS곳만 남기고, 그렇게 했다고 note에 적어요. 개수(actual)는 그대로예요."""
    spans = ordered(list(spans))
    if len(spans) > MAX_SPANS:
        return spans[:MAX_SPANS], f"{note} (위치는 앞에서부터 {MAX_SPANS}곳만 표시해요)"
    return spans, note


def result(cond: dict, status: str, note: str, spans=(), expected=None, actual=None, unit=None) -> dict:
    spans, note = capped(spans, note)
    return {
        "condition_id": cond["id"],
        "label": cond["label"],
        "status": status,
        "expected": expected,
        "actual": actual,
        "unit": unit,
        "note": note,
        "draft_spans": spans,
    }


# ── 조건별 규칙 ──────────────────────────────────────────────────────────

def rule_title_keyword(c, p, d):
    keywords = strs(p["keywords"])
    slots = [k for k in keywords if NAME_SLOT.search(k)]
    keywords = [k for k in keywords if k not in slots]
    if not keywords:
        return result(c, "hold", SLOT_NOTE.format(slot=slots[0]))
    pick = p.get("pick", "any")
    need = len(keywords) if pick in ("each", "both") else 1
    if d.title is None:
        return result(c, "hold", TITLE_UNKNOWN, expected=need, unit="개")
    spans, found = [], []
    for k in keywords:
        hits = keyword_hits(d, d.title, k)
        if hits:
            found.append(k)
            spans += [span("title", s, s + len(k)) for s in hits]
    if pick == "both":
        # 가이드가 "전부"인지 "하나 이상"인지 말하지 않은 4개 이상 목록: 두 해석을 같이 보여 줘요 (우리 기준)
        every, one = len(found) == len(keywords), bool(found)
        word = lambda ok: "잘 지킴" if ok else "고칠 것"
        note = (f"전부 넣는 뜻이면 {word(every)}, 하나 이상이면 {word(one)}이에요. 가이드를 확인해 주세요. "
                + f"제목에 있는 키워드 {len(found)}개" + (f": {quoted(found)}" if found else ""))
        status = "kept" if every else "missing" if not one else "hold"
        return result(c, status, note, spans, need, len(found), "개")
    if len(found) >= need:
        return result(c, "kept", f"제목에 {quoted(found)} 있어요", spans, need, len(found), "개")
    if need == 1:
        note = f"제목에 키워드 하나를 넣어 주세요. 고를 키워드: {quoted(keywords)}"
    else:
        note = f"제목에 {quoted(k for k in keywords if k not in found)}도 넣어 주세요"
    stuck = next((a for k in keywords if k not in found for a in [attached(d, d.title, k)] if a), None)
    if stuck:
        note += f". {attached_note(stuck)}"
    return result(c, "missing", note, spans, need, len(found), "개")


def body_front_note(d: Draft, spans: list[dict]) -> str:
    """본문 키워드가 글 앞부분에 한 번은 나오는지 안내. 판정(상태)은 바꾸지 않아요."""
    body = [s["start"] for s in spans if s.get("field") != "title"]
    if not body:
        return ""
    # 앞의 빈칸(편집 화면 줄)과 빈 줄은 빼고, 첫 글자부터 BODY_FRONT_CHARS자까지를 앞부분으로 봐요
    first = len(d.text) - len(d.text.lstrip())
    where = f"본문 앞 {BODY_FRONT_CHARS}자"
    if min(body) < first + BODY_FRONT_CHARS:
        return f". 글 앞부분({where})에 키워드가 나와요(안내, 우리 기준)"
    return f". 글 앞부분({where})에는 키워드가 없어요. 확인해 보세요(안내, 우리 기준)"


FREE_EMPTY = "자율 키워드를 적어 주시면 함께 셀게요"


def rule_keyword_count(c, p, d):
    need = number(p["min"])
    if p.get("free") is True and not p.get("keywords"):
        # 가이드라인 칸 형식의 자율 키워드: 블로거가 조건표에 적어야 셀 수 있어요
        return result(c, "hold", FREE_EMPTY, (), need, None, "회")
    keywords = strs(p["keywords"])
    if p.get("scope") == "title_body_tags":
        return tag_scope_count(c, p, d, need, keywords)
    texts, unknown = fields(d, p.get("scope", "body"))
    # 본문에 직접 쓴 #해시태그 안의 키워드도 본문 횟수에 세요 (2026-11-27 카티 결정). 맨 아래 태그 칸은 원고(draft_text)에
    # 없어서(서식) 또는 보기 화면 줄 빼기로(글자만) 세지 않아요. 결과에는 "본문 글 N번 + 해시태그 M번"으로 나눠 보여 줘요.
    found = {k: [(span(f, s, s + len(k)), in_hashtag(t, s)) for f, t in texts for s in find_all(t, k)] for k in keywords}
    per = {k: [s for s, _ in v] for k, v in found.items()}
    tags = {k: sum(tag for _, tag in v) for k, v in found.items()}

    def told(k: str) -> str:
        """"키워드" N회, 해시태그가 섞이면 (본문 글 N번 + 해시태그 M번)."""
        n, m = len(per[k]), tags[k]
        return f'"{k}" {n}번' + (f"(본문 {n - m}번 + 글 속 #태그 {m}번)" if m else "")

    def tag_filled(ks: list[str]) -> str:
        """해시태그를 빼면 기준에 못 미치는 키워드 안내 (판정은 지킴 그대로)."""
        short = [k for k in ks if len(per[k]) - tags[k] < need <= len(per[k])]
        if not short:
            return ""
        how = "#태그로만 채웠어요" if all(len(per[k]) == tags[k] for k in short) else "#태그까지 세서 숫자를 채웠어요"
        return f". {how}({quoted(short)}). 본문에도 넣으면 더 자연스러워요"

    if p.get("pick") == "both":
        # 가이드가 키워드마다인지 하나만인지 말하지 않았을 때: 두 해석을 같이 보여 줘요 (우리 기준)
        counts = {k: len(per[k]) for k in keywords}
        every, one = all(n >= need for n in counts.values()), any(n >= need for n in counts.values())
        actual = max(counts.values())
        spans = [s for v in per.values() for s in v]
        word = lambda good: "잘 지킴" if good else "고칠 것"
        note = (f"키워드마다 {need}번이면 {word(every)}, 하나만 {need}번이면 {word(one)}이에요. 가이드를 확인해 주세요. "
                + "키워드별: " + ", ".join(told(k) for k in keywords))
        status = "kept" if every else "missing" if not one else "hold"
        note += tag_filled([k for k in keywords if counts[k] >= need])
        if status != "kept" and unknown:
            status = "hold"
        return result(c, status, note + body_front_note(d, spans), spans, need, actual, "회")
    if p.get("pick") == "sum":
        # 미션 칩 형식 "본문 키워드 중 1개 이상을 선택하여 총 5회 이상": 고른 키워드의 합계로 세요
        actual = sum(len(v) for v in per.values())
        spans = [s for v in per.values() for s in v]
        ok = actual >= need
        used = ", ".join(told(k) for k in keywords if per[k])
        if not used:
            note = f"키워드를 합계 {need}번 넣어 주세요 {now(0, need, '번')}. 고를 키워드: {quoted(keywords)}"
        elif ok:
            note = f"키워드를 합계 {actual}번 넣었어요 (가이드 합계 {need}번 이상). {used}"
            if actual - sum(tags.values()) < need:
                note += ". #태그를 빼면 숫자가 모자라요. 본문에도 넣으면 더 자연스러워요"
        else:
            note = f"키워드를 합쳐 {need - actual}번 더 넣어 주세요 {now(actual, need, '번')}. {used}"
    elif p.get("pick", "any") == "each":
        short = [k for k in keywords if len(per[k]) < need]
        actual = min(len(v) for v in per.values())
        spans = [s for v in per.values() for s in v]
        ok = not short
        note = (f"키워드를 모두 충분히 넣었어요 (가이드 각 {need}번 이상)" + tag_filled(keywords) if ok else
                f"키워드 {len(short)}개를 더 넣어 주세요 (가이드 각 {need}번 이상). "
                + ", ".join(f'"{k}" {need - len(per[k])}번 더' for k in short) + ". 지금: " + ", ".join(told(k) for k in short))
    else:
        actual = max(len(v) for v in per.values())
        top = [k for k in keywords if len(per[k]) == actual]      # 동률이면 전부
        spans = [s for k in top for s in per[k]]
        each_word = " 각" if len(top) > 1 else ""
        ok = actual >= need
        if ok:
            note = f"{quoted(top)}{each_word} {actual}번 있어요 (가이드 {need}번 이상)"
            if len(keywords) == 1 and tags[top[0]]:
                note += f". 본문 {actual - tags[top[0]]}번 + 글 속 #태그 {tags[top[0]]}번이에요"
        elif len(keywords) == 1:
            k = keywords[0]
            note = f'"{k}"{josa(k, "eul")} {need - actual}번 더 넣어 주세요 {now(actual, need, "번")}'
        elif actual == 0:
            note = f"키워드 하나를 {need}번 넣어 주세요 {now(0, need, '번')}. 고를 키워드: {quoted(keywords)}"
        else:
            note = f"키워드 하나를 {need - actual}번 더 넣어 주세요 {now(actual, need, '번')}. 가장 많이 쓴 키워드: {quoted(top)} {actual}번"
        if len(keywords) > 1:       # 키워드별 횟수를 모두 보여 주고 숫자를 채운 것을 표시해요
            note += ". 키워드별: " + ", ".join(
                told(k) + ("(충분)" if len(per[k]) >= need else "") for k in keywords)
        if ok:
            note += tag_filled(top)
    # 2026-12-02 밤 카티 결정: 가이드 협찬 문구 안의 키워드도 횟수에 세요. 대신 몇 번이 문구 안인지 같이 보여 줘요
    ranges = getattr(d, "disclosure_ranges", [])
    inside = {k: sum(1 for s in per[k] if s.get("field") != "title" and any(a <= s["start"] < b for a, b in ranges)) for k in keywords}
    if any(inside.values()):
        said = [f'"{k}" ' if len(keywords) > 1 else "" for k in keywords]
        note += ". " + ", ".join(f"{w}협찬 문구 안 {inside[k]}번 포함" for w, k in zip(said, keywords) if inside[k])
    if not ok and unknown:
        return result(c, "hold", f"본문만으로는 모자라요. {TITLE_UNKNOWN}", spans, need, actual, "회")
    return result(c, "kept" if ok else "missing", note + body_front_note(d, spans), spans, need, actual, "회")


# 태그 칸까지 세는 키워드 (2026-11-28 카티 확정, 실제 글 검수 통과로 확인): 제목 + 본문(본문 해시태그 포함) + 맨 아래 태그 칸을
# 합쳐, 정확히 같은 낱말만 세요. 다른 업체는 rule_keyword_count의 원래 방식(포함 세기, 태그 칸 뺌) 그대로예요.
PARTICLES = ("에서", "으로", "은", "는", "이", "가", "을", "를", "도", "의", "에", "로", "와", "과")
TAG_AREA_ASK = "블로그 아래 태그 칸에 넣은 태그를 적어 주시면 함께 셀게요"
TAG_SCOPE_RULE = "제목 + 본문(#태그 포함) + 아래 태그 칸을 합쳐 같은 낱말만 셌어요 (일부 체험단 플랫폼 방식, 뒤에 붙은 조사 하나는 같은 낱말로 봐요)"


def word_hits(text: str, k: str) -> list[int]:
    """정확히 같은 낱말의 위치: 앞은 낱말 경계(글 처음, 띄어쓰기, 문장부호, #), 뒤는 낱말 경계나 조사 하나 + 경계."""
    def edge(i: int) -> bool:
        return i >= len(text) or not WORD_CHAR.match(text[i])
    out = []
    for s in find_all(text, k):
        e = s + len(k)
        if (s == 0 or not WORD_CHAR.match(text[s - 1])) and (edge(e) or any(
                text.startswith(p, e) and edge(e + len(p)) for p in PARTICLES)):
            out.append(s)
    return out


def exact_words(conds: list[dict]) -> set[str]:
    """태그 칸까지 세는 방식(제목 + 본문 + 태그 칸, 같은 낱말만)으로 세는 키워드들 (2026-12-01).
    횟수만 같은 낱말로 세고 반복 검사와 제목 키워드는 글자가 들어 있으면 세던 것을, 세 검사 모두 같은 기준으로 맞춰요."""
    out: set[str] = set()
    for c in conds:
        p = c.get("params") if isinstance(c.get("params"), dict) else {}
        if c.get("type") == "keyword_count" and c.get("countable") and p.get("scope") == "title_body_tags":
            out.update(k for k in (p.get("keywords") if isinstance(p.get("keywords"), list) else []) if isinstance(k, str) and k)
    return out


def keyword_hits(d: Draft, text: str, k: str) -> list[int]:
    """키워드 자리. 태그 칸까지 세는 방식의 키워드는 같은 낱말만, 그 밖에는 글자가 들어 있으면 세요."""
    return word_hits(text, k) if k in d.exact_words else find_all(text, k)


def attached(d: Draft, text: str | None, k: str) -> tuple[str, str] | None:
    """같은 낱말만 세는 키워드가 다른 말에 붙어 있는 첫 곳: (붙여 쓴 말, 띄어 쓴 모양). 없으면 None."""
    if k not in d.exact_words or not text:
        return None
    same = set(word_hits(text, k))
    for s in find_all(text, k):
        if s in same:
            continue
        left, right = s, s + len(k)
        while left > 0 and WORD_CHAR.match(text[left - 1]):
            left -= 1
        while right < len(text) and WORD_CHAR.match(text[right]):
            right += 1
        return text[left:right], " ".join(part for part in (text[left:s], k, text[s + len(k):right]) if part)
    return None


def attached_note(found: tuple[str, str]) -> str:
    return f"'{found[0]}'처럼 붙여 쓴 말은 일부 체험단 플랫폼 기준에서 세지 않아요. '{found[1]}'처럼 띄어 써 주세요"


def tag_scope_where(d: Draft, k: str) -> tuple[list[dict], list[dict], int]:
    """(제목 위치, 본문 위치, 태그 칸 횟수). 태그 칸은 원고 밖이라 위치 없이 횟수만이에요.
    본문 #해시태그와 태그 칸에 같은 태그가 있어도 따로 세요. 이 형식의 기준이 그래요 (검수를 통과한 실제 글의 정답과 같아요.
    2026-12-01에 한 번만 세게 바꿨다가 실제 사례 비교가 어긋나서 되돌렸어요)."""
    return ([span("title", s, s + len(k)) for s in word_hits(d.title or "", k)],
            [body_span(s, s + len(k)) for s in word_hits(d.text, k)],
            sum(len(word_hits("#" + t, k)) for t in d.tag_area))


def tag_scope_count(c, p, d, need: int, keywords: list[str]):
    where = {k: tag_scope_where(d, k) for k in keywords}
    n = {k: len(t) + len(b) + g for k, (t, b, g) in where.items()}
    told = lambda k: f'"{k}" {n[k]}회 (제목 {len(where[k][0])} + 본문 {len(where[k][1])} + 태그 칸 {where[k][2]})'
    if p.get("pick") == "each":
        short = [k for k in keywords if n[k] < need]
        ok, actual, shown = not short, min(n.values()), short or keywords
        head = "모든 키워드가 기준을 넘어요" if ok else "기준보다 적은 키워드"
    else:                                                 # any: 고른 키워드 중 하나가 기준을 넘으면 지킴
        actual = max(n.values())
        ok, shown = actual >= need, keywords
        head = f"{need}번 이상 쓴 키워드가 있어요" if ok else f"{need}번 이상 쓴 키워드가 없어요"
    spans = [s for k in keywords for part in where[k][:2] for s in part]
    note = f"{head}: " + ", ".join(told(k) for k in shown) + f". {TAG_SCOPE_RULE}"
    stuck = None if ok else next((a for k in keywords for text in (d.title, d.text) for a in [attached(d, text, k)] if a), None)
    if stuck:
        note += f". {attached_note(stuck)}"
    status = "kept" if ok else "missing"
    if not ok and d.hidden_tags:
        status, note = "hold", note + f". 접힌 태그 {d.hidden_tags}개는 세지 못했어요. 아래 태그 칸을 펼쳐 확인해 주세요"
    if not ok and not d.tag_area:         # 글쓰기 화면 복사에는 태그 칸이 따라오지 않아요 (화면이 태그 입력칸을 보여 줘요)
        status, note = "hold", note + f". {TAG_AREA_ASK}"
    if not ok and d.title is None:
        status, note = "hold", note + f". {TITLE_UNKNOWN}"
    return result(c, status, note, spans, need, actual, "회")


TEXT_ONLY = "글자만 붙여 넣어서, 블로그 화면의 제목·작성자 줄은 규칙으로 뺐어요"


def rule_length(c, p, d):
    """본문 글 블록의 글자. 공백 포함·제외를 둘 다 적고, 가이드가 정한 기준(없으면 공백 포함)으로 판정해요."""
    need = number(p["min"])
    count_spaces = p.get("count_spaces")
    with_spaces = count_spaces is not False
    actual = d.chars_with_spaces if with_spaces else d.chars
    if actual >= need:
        note = f"글자 수가 충분해요 {now(actual, need, '자')}"
    else:
        note = f"{need - actual:,}자 더 써 주세요 {now(actual, need, '자')}"
    note += ". 띄어쓰기까지 포함해서 셌어요" if with_spaces else ". 띄어쓰기는 빼고 셌어요"
    if count_spaces is None:
        note += ". 가이드에 따로 기준이 없어요"
    note += f". 띄어쓰기 포함 {d.chars_with_spaces:,}자, 띄어쓰기 빼고 {d.chars:,}자예요(줄바꿈은 세지 않아요)"
    note += ". 본문 글자만 셌어요 ([사진] 줄, 링크 카드·동영상 제목은 빼요)"
    if d.text_mode:
        note += f". {TEXT_ONLY}"
    if d.editor_lines:
        note += f". \"대표사진 삭제\" 같은 편집 화면 줄 {d.editor_lines}개는 세지 않았어요"
    if d.viewer_lines:
        note += f". 블로그 화면에서 딸려 온 줄(제목·작성자·태그 목록·링크 카드 글 등) {d.viewer_lines}개는 세지 않았어요"
    if d.caption_lines:
        note += f". 사진 설명 {d.caption_lines}줄은 셌어요"
    return result(c, "kept" if actual >= need else "missing", note, (), need, actual, "자")


GIF_HOLD = "움짤(GIF) 수를 몰라서 아직 못 봤어요. 내 글의 움짤 수를 직접 확인해 주세요"


def gif_or_video(c, need: int, gifs, video):
    """동영상 수 + 움짤 수. 아는 수만으로 넘으면 지킴, 모르는 수가 결과를 바꿀 수 있으면 판단 보류예요."""
    known = lambda v: isinstance(v, int) and not isinstance(v, bool)
    total = (gifs if known(gifs) else 0) + (video if known(video) else 0)
    parts = [f"{name} {n}개" for name, n in (("동영상", video), ("움짤", gifs)) if known(n)]
    told = f"{', '.join(parts)}를 합쳐 셌어요" if len(parts) == 2 else f"{parts[0]}를 셌어요" if parts else ""
    if total >= need:
        return result(c, "kept", f"동영상과 움짤이 {total}개예요 (가이드 {need}개 이상). {told}", (), need, total, "개")
    if len(parts) < 2:
        what = "움짤" if not known(gifs) else "동영상"
        return result(c, "hold", f"{what} 수를 몰라서 아직 못 봤어요. 내 글의 {what} 수를 직접 확인해 주세요", (), need, None, "개")
    return result(c, "missing", f"동영상이나 움짤을 {need - total}개 더 넣어 주세요 {now(total, need, '개')}. {told}",
                  (), need, total, "개")


def count_rule(key: str, name: str, unit: str):
    def rule(c, p, d):
        need = number(p["min"])
        if key == "photo_count" and p.get("gif") is True:     # 움짤 개수 조건 (사진 수에는 GIF를 1장으로 넣어요, 2026-11-29)
            gifs = d.req.get("gif_count")                     # 화면이 서식에서 센 움짤 수 (2026-12-01). 모르면 직접 볼 것
            if p.get("include_video") is True:                # "동영상 또는 움짤 1개 이상": 둘을 합쳐 세요 (#124)
                return gif_or_video(c, need, None if d.text_mode else gifs, d.req.get("video_count"))
            if not isinstance(gifs, int) or isinstance(gifs, bool) or d.text_mode:
                return result(c, "hold", GIF_HOLD, (), need, None, "개")
            if gifs >= need:
                return result(c, "kept", f"움짤(GIF) {gifs}개예요 (가이드 {need}개 이상). 자동으로 센 수예요", (), need, gifs, "개")
            return result(c, "missing", f"움짤(GIF)을 {need - gifs}개 더 넣어 주세요 {now(gifs, need, '개')}. 자동으로 센 수예요",
                          (), need, gifs, "개")
        actual = d.req.get(key)
        seen = d.editor_photos if key == "photo_count" else 0       # 편집 화면 줄로 센 사진 수 (확실하지 않은 값)
        if actual is None and not seen:
            return result(c, "hold", f"{name} 수를 몰라서 아직 못 봤어요. {name} 수를 알려 주시면 볼게요", (), need, None, unit)
        source = f"적어 주신 {name} 수예요" if d.by_user else f"자동으로 센 {name} 수예요"
        if actual is None:          # 받은 숫자가 없을 때만 편집 화면 줄 수를 써요
            actual, source = seen, f"\"대표사진\" 줄로 센 {name} 수예요. 다르면 {name} 수를 직접 넣어 주세요"
        elif seen and seen != actual:
            source += f". 내 글의 \"대표사진\" 줄은 {seen}개라서 서로 달라요"
        if key == "photo_count" and p.get("include_video") is True:
            # 가이드라인 칸 형식 "동영상을 포함하여 사진은 최소 15장": 동영상도 장수에 넣어요
            video = d.req.get("video_count")
            if video is None:
                return result(c, "hold", "동영상도 함께 세는데 동영상 수를 몰라요. 동영상 수를 알려 주시면 볼게요",
                              (), need, None, unit)
            actual += video
            source += f". 동영상 {video}개를 함께 셌어요"
        top = p.get("max")
        top = top if isinstance(top, int) and not isinstance(top, bool) and top >= need else None
        if top is not None and actual > top:
            return result(c, "missing", f"{name}이 {actual - top}{unit} 많아요 {now(actual, top, unit, '이하')}. {source}",
                          (), need, actual, unit)
        limit = f", {top}{unit} 이하" if top is not None else ""
        if actual >= need:
            head = f"{name} {actual}{unit}{ieyo(unit)}" if p.get("needs_review") else \
                f"{name} {actual}{unit}{ieyo(unit)} (가이드 {need}{unit} 이상{limit})"
            return result(c, "kept", f"{head}. {source}", (), need, actual, unit)
        return result(c, "missing", f"{name}을 {need - actual}{unit} 더 넣어 주세요 (지금 {actual}{unit} · 가이드 {need}{unit} 이상{limit}). "
                      f"{source}", (), need, actual, unit)
    return rule


def rule_map(c, p, d):
    has_map = d.req.get("has_map")
    position = p.get("position")
    if has_map is None:
        return result(c, "hold", "지도를 넣었는지 몰라요. 지도가 있는지 알려 주시면 볼게요")
    if not has_map:
        note = "지도를 넣지 않았다고 알려 주셨어요" if d.by_user else "붙여 넣은 글에서 지도를 못 찾았어요(자동으로 찾은 결과)"
        return result(c, "missing", f"지도를 넣어 주세요. {note}")
    if position is None:
        return result(c, "kept", "지도가 있어요")
    if position != "bottom":
        return result(c, "hold", "이 위치는 아직 자동으로 못 봐요. 글을 보고 직접 확인해 주세요")
    starts = d.map_starts
    if not starts:
        return result(c, "hold", "지도는 있어요. \"하단\"에 있는지는 글을 보고 직접 확인해 주세요")
    last = max(starts)
    spans = [body_span(last, last + len("[지도]"))]
    rule = "지도 뒤에 글 문단이 없으면 하단으로 봐요 (해시태그 줄, 주소 줄, 사진 줄은 글로 안 봐요)"
    if d.text_after(last):
        if p.get("strict") is False:      # 가이드라인 칸 형식: 위치가 달라도 검수를 통과한 글이 있어서 확인해 주세요로 (2026-11-28)
            return result(c, "hold", f"지도 뒤에 글이 더 있어요. \"하단\"이 맞는지 가이드를 확인해 주세요. {rule}", spans)
        return result(c, "missing", f"지도를 글 맨 아래로 옮겨 주세요. 지금은 지도 뒤에 글이 더 있어요. {rule}", spans)
    return result(c, "kept", f"지도가 글 맨 아래에 있어요. {rule}", spans)


def rule_link(c, p, d):
    need = number(p.get("min", 1))
    url = p.get("url")
    if url:
        hits = [l for l in d.links if l["url"] and norm_url(l["url"]) == norm_url(url)]
        spans = [l["span"] for l in hits if l["span"]]
        if hits:
            return result(c, "kept", "가이드가 정한 주소의 링크가 있어요", spans, 1, 1, "개")
        actual, note = 0, "가이드가 정한 주소의 링크를 넣어 주세요. 지금은 그 주소가 없어요"
    else:
        actual = len(d.links)
        spans = [l["span"] for l in d.links if l["span"]]
        if actual >= need:
            return result(c, "kept", f"링크 {actual}개가 있어요 (가이드 {need}개 이상). 같은 주소는 1개로 셌어요",
                          spans, need, actual, "개")
        note = f"링크를 {need - actual}개 더 넣어 주세요 {now(actual, need, '개')}. 같은 주소는 1개로 셌어요"
    if d.text_mode:
        return result(c, "hold", "글만 붙여 넣어서 링크 카드는 못 셌어요. 본문에 적힌 주소만 셌어요",
                      (), need if not url else 1, actual, "개")
    return result(c, "missing", note, (), need if not url else 1, actual, "개")


def rule_hashtag(c, p, d):
    least = p.get("min")             # "해시태그 5개 이상": 태그 목록 없이 개수만 정하기도 해요 (#83)
    tags = [t if t.startswith("#") else "#" + t for t in strs(p.get("tags") or [], allow_empty=least is not None)]
    need = (len(tags) if p.get("pick", "each") == "each" else 1) if tags else 0
    have = {(h if h.startswith("#") else "#" + h).lower() for h in d.req.get("hashtags") or []}
    found = [t for t in tags if t.lower() in have]
    spans = []
    for t in found:
        for s in find_all(d.text, t):
            after = d.text[s + len(t):s + len(t) + 1]
            if not WORD_CHAR.match(after) and after != "_":
                spans.append(body_span(s, s + len(t)))
    if len(found) >= need and least is not None:
        return tag_total(c, number(least), d, spans, f"{', '.join(found)} 태그가 있어요. " if found else "")
    if len(found) >= need:
        return result(c, "kept", f"{', '.join(found)} 태그가 있어요", spans, need, len(found), "개")
    if need == 1:
        note = f"태그 하나를 넣어 주세요. 고를 태그: {', '.join(tags)}. 본문과 적어 주신 태그에서 찾았어요"
    else:
        note = f"{', '.join(t for t in tags if t not in found)} 태그를 넣어 주세요. 본문과 적어 주신 태그에서 찾았어요"
    return result(c, "missing", note, spans, need, len(found), "개")


def tag_total(c, least: int, d, spans, head: str):
    """글의 태그 수 (본문 #태그 + 아래 태그 칸, 같은 태그는 하나). 태그 칸을 모르면 모자랄 때 판단 보류예요."""
    total = len({h.lstrip("#").lower() for h in d.req.get("hashtags") or [] if isinstance(h, str)}
                | {t.replace(" ", "").lower() for t in d.tag_area})
    if total >= least:
        return result(c, "kept", f"{head}태그 {total}개예요 (가이드 {least}개 이상)", spans, least, total, "개")
    note = f"{head}태그를 {least - total}개 더 넣어 주세요 {now(total, least, '개')}"
    if d.hidden_tags:
        return result(c, "hold", f"{note}. 접힌 태그 {d.hidden_tags}개는 세지 못했어요. 아래 태그 칸을 펼쳐 확인해 주세요",
                      spans, least, total, "개")
    if not d.tag_area:               # 글쓰기 화면 복사에는 태그 칸이 따라오지 않아요
        return result(c, "hold", f"{note}. {TAG_AREA_ASK}", spans, least, total, "개")
    return result(c, "missing", note, spans, least, total, "개")


def rule_exact_phrase(c, p, d):
    allowed = p.get("allowed")
    forbidden = strs(p.get("forbidden") or [], allow_empty=True)
    texts, unknown = fields(d, p.get("scope", "title_and_body"))
    bad_found = [x for x in forbidden if any(find_all(t, x) for _, t in texts)]
    bad = [span(f, s, s + len(x)) for x in forbidden for f, t in texts for s in find_all(t, x)]
    if bad:
        return result(c, "missing", f"표기를 바꿔 주세요. {quoted(bad_found)}{josa(bad_found[0], 'ro') if len(bad_found) == 1 else ''} "
                      f"쓴 곳이 {len(bad)}곳 있어요" + (f'. 가이드 표기는 "{allowed}"예요' if allowed else ""), bad)
    slot = ANY_SLOT.search(allowed) if isinstance(allowed, str) else None
    if slot:                         # "[출판사명]"은 글자 그대로 쓸 표기가 아니에요 (2026-12-10)
        return result(c, "hold", SLOT_NOTE.format(slot=slot.group()))
    if unknown:
        return result(c, "hold", TITLE_UNKNOWN)
    good = [span(f, s, s + len(allowed)) for f, t in texts for s in find_all(t, allowed)] if allowed else []
    if good:
        return result(c, "kept", f'"{allowed}"(으)로 썼어요', good)
    return result(c, "kept", "쓰면 안 되는 표기가 없어요")


def embedded_word(text: str, start: int, length: int) -> str | None:
    """금지어가 다른 단어 안에 들어 있으면 그 단어를, 아니면 None."""
    left = start
    while left > 0 and WORD_CHAR.match(text[left - 1]):
        left -= 1
    right = start + length
    while right < len(text) and WORD_CHAR.match(text[right]):
        right += 1
    tail = text[start + length:right]
    if left == start and (not tail or tail.startswith(phrases.PARTICLES)):
        return None
    return text[left:right]


def rule_banned_terms(c, p, d):
    terms = strs(p["terms"])
    texts, unknown = fields(d, p.get("scope", "title_and_body"))
    # 다른 낱말 안에 든 것("최고급" 안의 "최고")은 뜻이 다를 수 있어서 고칠 것으로 세지 않아요 (2026-12-01). 따로 쓴 곳만 세요
    spans, counts, inside, inside_spans = [], {}, [], []
    for term in terms:
        for f, t in texts:
            for s in find_all(t, term):
                word = embedded_word(t, s, len(term))
                if word:
                    inside.append(word)
                    inside_spans.append(span(f, s, s + len(term)))
                else:
                    spans.append(span(f, s, s + len(term)))
                    counts[term] = counts.get(term, 0) + 1
    words = quoted(dict.fromkeys(inside))
    if spans:
        note = f"쓰면 안 되는 말을 빼 주세요: " + ", ".join(f'"{t}" {n}곳' for t, n in counts.items())
        if inside:
            note += f". 다른 낱말 안에 든 {len(inside)}곳({words})은 세지 않았어요. 뜻이 같은지 직접 확인해 주세요"
        return result(c, "missing", note, spans, 0, len(spans), "곳")
    if inside:
        return result(c, "hold", f"쓰면 안 되는 말이 다른 낱말 안에만 있어요: {words}. 뜻이 같은지 글을 보고 직접 확인해 주세요",
                      inside_spans, 0, 0, "곳")
    if unknown:
        return result(c, "hold", f"본문에는 쓰면 안 되는 말이 없어요. {TITLE_UNKNOWN}", (), 0, 0, "곳")
    return result(c, "kept", "쓰면 안 되는 말이 없어요", (), 0, 0, "곳")


def rule_required_phrase(c, p, d):
    phrase = p["phrase"]
    if not isinstance(phrase, str) or not phrase.strip():
        raise ValueError("phrase")
    slot = NAME_SLOT.search(phrase)
    if slot:
        return result(c, "hold", SLOT_NOTE.format(slot=slot.group()))
    texts, unknown = fields(d, p.get("scope", "body"))
    spans = [span(f, s, s + len(phrase)) for f, t in texts for s in find_all(t, phrase)]
    if not spans:
        if unknown:
            return result(c, "hold", f"본문에는 꼭 넣을 문구가 없어요. {TITLE_UNKNOWN}")
        return result(c, "missing", f'"{phrase}" 문구를 넣어 주세요')
    if wants_bottom(c):                    # 협찬 문구를 글 맨 아래에 넣으라는 가이드
        return bottom_result(c, d, spans, "문구가")
    if p.get("after"):
        return result(c, "hold", f'문구는 있어요. "{p["after"]}" 아래에 있는지 직접 확인해 주세요', spans)
    return result(c, "kept", "꼭 넣을 문구가 있어요", spans)


def disclosure_hits(d: Draft, guide_phrases: list[str], use_terms: bool) -> list[dict]:
    """대가성 표시로 보이는 곳. 가이드 문구는 그 문구 자리, 표현 목록은 그 표현이 든 문장(제목은 전체)."""
    hits = []
    for phrase in guide_phrases:
        if d.title is not None:
            hits += [span("title", s, e) for s, e in phrase_spans(d.title, phrase)]
        hits += [body_span(s, e) for s, e in phrase_spans(d.text, phrase)]
    if use_terms:
        for term in phrases.DISCLOSURE_TERMS:
            if d.title is not None and term in d.title:
                hits.append(span("title", 0, len(d.title)))
            hits += [body_span(*d.sentence_at(s)) for s in find_all(d.text, term)]
    return ordered(hits)


def loose(term: str) -> re.Pattern:
    """띄어쓰기가 달라도 찾는 모양 ("체험 후기" = "체험후기")."""
    return re.compile(r"\s*".join(re.escape(ch) for ch in term if not ch.isspace()))


def unclear_only(text: str) -> str | None:
    """text에 대가성 표현 없이 명확하지 않은 표현('체험단', '체험 후기')만 있으면 그 표현. 아니면 None."""
    if any(term in text for term in phrases.DISCLOSURE_TERMS):
        return None
    return next((term for term in phrases.UNCLEAR_TERMS if loose(term).search(text)), None)


# 가이드가 협찬 문구의 자리를 글 맨 아래로 정했는지는 가이드 문장의 낱말로 읽어요 (2026-12-01, 낱말 목록은 우리 기준).
# 조건 형식의 자리 칸에는 "맨 위"만 있어요. 형식은 바꾸지 않아요
# "마지막으로, 아래 문구를 …"의 "마지막으로"는 자리가 아니라 차례를 말하는 것이라 빼요
BOTTOM_WORDS = re.compile(r"맨\s*(아래|밑|끝)|최?하단|마지막(?!으로)|말미|끝\s*부분|(글|본문|포스팅|원고)\s*끝")
TOP_WORDS = re.compile(r"맨\s*(위|앞)|최?상단|첫\s*(부분|문단|줄|머리)|서두|도입")
GUIDE_BOTTOM = "가이드는 맨 아래, 공정위 지침은 제목이나 첫 부분이에요. 첫 부분에도 한 줄 더 넣으면 둘 다 지킬 수 있어요"


def wants_bottom(c: dict) -> bool:
    """가이드가 협찬 문구를 글 맨 아래에 넣으라고 한 항목인지: 협찬 문구 항목이나 협찬 표현이 든 꼭 넣을 문구 항목의 가이드 문장에
    "맨 아래" 같은 말이 있고 "맨 위" 같은 말은 없을 때."""
    p = c.get("params") if isinstance(c.get("params"), dict) else {}
    kind = c.get("type")
    if not c.get("countable") or kind not in ("disclosure", "required_phrase") or p.get("position") == "top":
        return False
    if kind == "required_phrase":
        phrase = re.sub(r"\s+", "", p.get("phrase") if isinstance(p.get("phrase"), str) else "")
        if not any(re.sub(r"\s+", "", term) in phrase for term in phrases.DISCLOSURE_TERMS):
            return False
    quotes = [c.get("guide_quote") or {}, *(c.get("extra_quotes") or [])]
    said = " ".join(str(x) for x in [*(q.get("text") for q in quotes if isinstance(q, dict)), p.get("after")] if isinstance(x, str))
    return bool(BOTTOM_WORDS.search(said)) and not TOP_WORDS.search(said)


def is_bottom(d: Draft, s: dict) -> bool:
    """그 자리가 글 맨 아래인지: 그 줄 뒤에 빈 줄, 사진 같은 자리 줄, #태그 줄 말고는 글이 없을 때 (지도 "하단"과 같은 생각이에요)."""
    if s.get("field") == "title":
        return False
    after = d.text[s["end"]:].split("\n")[1:]
    return all(not line.strip() or line.strip() in MARKS or all(w.startswith("#") for w in line.split()) for line in after)


def bottom_result(c, d, hits: list[dict], what: str):
    """가이드가 맨 아래라고 한 문구가 글에 있을 때의 가이드 항목 결과. 맨 아래에 있으면 잘 지킨 것, 다른 곳에만 있으면 직접 볼 것."""
    low = [s for s in hits if is_bottom(d, s)]
    if low:
        return result(c, "kept", f"{what} 글 맨 아래에 있어요", low[-1:])
    return result(c, "hold", f"{what} 있어요. 가이드는 글 맨 아래에 넣으라고 했어요. 직접 확인해 주세요", hits[:1])


def is_top(d: Draft, s: dict) -> bool:
    return s.get("field") == "title" or d.in_first_para(s["start"])


def where_top(s: dict) -> str:
    return "제목에 있어요" if s.get("field") == "title" else "본문 첫 문단에 있어요"


BANNER_TOP_NOTE = "협찬 표시가 있어요(맨 위 배너). 글 맨 위에 체험단 배너가 있어요"
BANNER_RULE = "\"맨 위\" = 첫 사진 블록이나 첫 3블록 안(우리 기준)"
# p1 "잘 지킨 것"에 붙이는 안내 한 줄 (판정은 바꾸지 않아요. 글자 모양과 배너 그림은 보지 않아서 확인만 권해요)
# 근거: 공정위 심사지침 Ⅴ.6.다.(1)(가) "글자 크기를 본문보다 크게 하거나 글자색을 본문과 달리하는 등",
#       2024 개정 "표시문구가 생략되지 않도록 제목의 길이를 적절하게 조절한다" (몇 자인지는 공식 숫자가 없어서 말하지 않아요),
#       공정위 2022·2023년 점검 자료: 글자가 흐리거나 문구가 불명확한 배너는 부적절
TOP_BODY_HINT = "글자 크기나 색으로 본문과 구분되는지 확인해 주세요"
TOP_TITLE_HINT = "제목이 길면 잘려서 문구가 안 보일 수 있어요. 제목 길이를 확인해 주세요"
BANNER_HINT_NOTE = "협찬 표시가 있어요(맨 위 배너). 배너 글자가 또렷하게 보이는지 확인해 주세요. 그림 속 글자는 자동으로 확인하기 어려워요"
BANNER_UNSEEN = "협찬 문구를 못 찾았어요. 배너 그림을 넣었다면 괜찮아요"
# 글 맨 위 협찬 배지 (#41): 붙여넣기 서식에도 글자 복사에도 들어오지 않아요. 확장이 읽는 편집 화면에 있는지도 확인하지 않았어요.
# 배지만으로 협찬 표시가 되는지는 근거 문서에 없어서, 결과는 그대로 두고 못 본다는 것만 알려요 (체크 칸은 두지 않아요. 2026-12-05 규칙)
BADGE_UNSEEN = "글 맨 위 협찬 배지는 자동으로 보지 못해요"


def banner_guess_note(d: Draft) -> str:
    """글 맨 위에 네이버 밖 주소의 사진이 있을 때의 안내. 체험단 배너일 수 있어서 고칠 것으로 하지 않고 직접 보게 해요 (사이트 이름만 써요)."""
    return (f"글 맨 위에 네이버 밖 주소({d.banner_guess})의 사진이 있어요. 체험단 배너라면 협찬 표시로 볼 수 있어요. "
            f"배너가 맞는지, 글자가 또렷한지 직접 확인해 주세요. {BANNER_RULE}")


def banner_unseen(d: Draft, phrase) -> str:
    """글만 붙여 넣어서 배너 그림을 못 볼 때 붙이는 안내 (가이드가 문구를 정했으면 배너로 대신할 수 없어요)."""
    return ". 맨 위에 체험단 배너 그림을 넣었다면 괜찮아요" if d.banner_top is None and not phrase else ""


# 가이드가 맨 위 배너와 협찬 문구를 각각 따로 요구하는지 볼 때 쓰는 말 (우리 기준)
DISCLOSURE_WORDS = re.compile(r"(?:문구|문장|멘트|글귀)(?!\s*[(\[（]?\s*배너)")       # 글자로 적는 것을 말해요 ("문구(배너)"는 배너예요)
DISCLOSURE_ASKED = re.compile(r"주세요|주셔야|주십시오|해야|하셔야|바랍니다|부탁|필수|반드시|꼭|넣어|삽입|기재|적어|명시")
BOTH_ASKED = re.compile(r"둘\s*다|각각|추가로|(?:배너|문구|문장)[와과]\s*함께|(?:배너|문구|문장)[를을은는]?\s*도(?![가-힣])")


def banner_asked_apart(c, d) -> bool:
    """가이드가 배너와 협찬 문구를 각각 따로 요구하는지 (2026-12-04 카티 결정).
    그럴 때만 배너가 문구를 대신하지 않아요: 배너가 있어도 글에 문구가 없으면 고칠 것이에요.
    둘 다 넣으라는 말("문구도", "각각", "둘 다")이 있거나, 배너와 다른 줄에서 문구를 글자로 적어 달라고 문장으로 요구했을 때예요.
    줄 이름뿐인 가이드("협찬 표기" / "협찬 문구(배너)")는 배너가 곧 협찬 표시라서 전처럼 배너만 있어도 돼요. 애매하면 이쪽이에요."""
    q = c.get("guide_quote") or {}
    words, asks = q.get("text") or "", getattr(d, "banner_asks", ())
    if not asks:
        return False
    if BOTH_ASKED.search(words) or any(BOTH_ASKED.search(text) for _, _, text in asks):
        return True
    apart = any(not (s < q.get("end", 0) and q.get("start", 0) < e) for s, e, _ in asks)
    return apart and bool(DISCLOSURE_WORDS.search(words) and DISCLOSURE_ASKED.search(words))


# 가이드가 문구를 정하지 않고 "협찬받은 글이라는 걸 밝혀 주세요"처럼 블로거 말로 밝히라고 한 항목 (2026-12-04 밤 카티 결정).
# 협찬 표현 목록(우리 기준)에서 못 찾아도 "업체 후원으로 다녀왔어요"처럼 다른 말로 밝혔을 수 있어서, 빠짐 대신 직접 볼 것으로 둬요.
# ponytail: 가이드 문장의 낱말로만 알아봐요 (우리 기준). "공정위 문구를 넣어 주세요"처럼 문구를 넣으라는 항목은 그대로 빠짐이에요
OWN_WORDS = re.compile(r"밝히|밝혀|알려|알리|(?:라는|다는|이라는)\s*(?:걸|것|사실|내용|문장)")
OWN_WORDS_NOTE = "협찬 표현 목록에서 못 찾았어요 (우리 기준). 다른 말로 밝혔다면 직접 확인해 주세요"
# 다른 말로 밝혔을 수 있는 낱말이 글에 있을 때만 직접 볼 것이에요. 이런 말도 없으면 빠짐(고칠 것)이에요 (우리 기준)
MAYBE_SAID = re.compile(r"광고|유료|대가|무상|후원|스폰서|무료로\s*(?:받|제공|이용|체험)|무료\s*체험|(?<![A-Za-z])(?:AD|PPL)(?![A-Za-z])|sponsored", re.I)


def own_words(c: dict) -> bool:
    quotes = [c.get("guide_quote") or {}, *(c.get("extra_quotes") or [])]
    return any(isinstance(q, dict) and isinstance(q.get("text"), str) and OWN_WORDS.search(q["text"]) for q in quotes)


def rule_disclosure(c, p, d):
    phrase = p.get("phrase")
    alone = not phrase and not banner_asked_apart(c, d)       # 문구를 정하지 않았고 배너와 문구를 각각 요구하지도 않았을 때만 배너가 문구를 대신해요
    position = p.get("position")
    if position not in (None, "top"):
        return result(c, "hold", "이 위치는 아직 자동으로 못 봐요. 글을 보고 직접 확인해 주세요")
    hits = disclosure_hits(d, [phrase] if phrase else [], use_terms=not phrase)
    by_list = "" if phrase else " (협찬 표현 목록은 우리 기준)"
    # 가이드가 정한 문구가 '체험단'뿐이어도 가이드대로 쓴 글이라 잘 지킨 것이에요. 공정위가 어떻게 보는지만 한 줄 알려요
    vague = unclear_only(phrase) if phrase else None
    said = f". 가이드 문구대로 썼어요. 다만 공정위는 '{vague}'만으로는 분명하지 않다고 봐요" if vague else ""
    top = [s for s in hits if is_top(d, s)]
    slot = ANY_SLOT.search(phrase) if phrase and not hits else None
    if slot and slot_left("\n".join(x for x in (d.title, d.text) if x), phrase):
        # 가이드 문구를 이름 자리째 옮겼어요. 고칠 것이 아니라 직접 확인으로 둬요: 초안 고치기에서 AI가 이름을 지어내지 않게 (2026-12-10)
        return result(c, "hold", f"협찬 문구의 {slot.group()}에 실제 이름을 넣어 주세요")
    if hits and wants_bottom(c):           # 가이드가 글 맨 아래라고 했어요. 가이드 항목은 가이드대로 봐요
        return bottom_result(c, d, hits, "협찬 문구가")
    if position is None and hits:
        return result(c, "kept", f"협찬 문구가 있어요{by_list}{said}", hits[:1])
    if top:
        return result(c, "kept", f"{where_top(top[0])}{by_list}{said}", top[:1])
    if d.banner_top and alone:             # 가이드가 문구를 정하지 않았으면 맨 위 체험단 배너도 대가성 표시예요
        return result(c, "kept", BANNER_TOP_NOTE)
    if d.banner_guess and alone:           # 목록에 없는 배너일 수 있어요
        return result(c, "hold", banner_guess_note(d), hits[:1])
    if hits:
        return result(c, "missing", f"협찬 문구를 글 맨 앞으로 옮겨 주세요. 지금은 뒤쪽에 있어요{by_list}" + banner_unseen(d, not alone), hits)
    if alone and d.banner_top is None:
        return result(c, "hold", BANNER_UNSEEN + (f". {TITLE_UNKNOWN}" if d.title is None else ""))
    if d.title is None:
        return result(c, "hold", f"본문에서 협찬 문구를 못 찾았어요{by_list}. {TITLE_UNKNOWN}")
    if not phrase and own_words(c) and MAYBE_SAID.search(" ".join(x for x in (d.title, d.text) if x)):
        return result(c, "hold", OWN_WORDS_NOTE)
    note = "가이드가 정한 협찬 문구를 넣어 주세요" if phrase else f"협찬 문구를 넣어 주세요{by_list}"
    if alone:
        note += f". {BADGE_UNSEEN}"
    if phrase and any(is_top(d, s) for s in disclosure_hits(d, [], use_terms=True)):
        note += ". 첫 부분에 협찬 표현은 있지만 가이드 문구와 같지 않아요"
    return result(c, "missing", note)


RULES = {
    "title_keyword": rule_title_keyword,
    "keyword_count": rule_keyword_count,
    "length": rule_length,
    "photo_count": count_rule("photo_count", "사진", "장"),
    "video_count": count_rule("video_count", "동영상", "개"),
    "map": rule_map,
    "link": rule_link,
    "hashtag": rule_hashtag,
    "exact_phrase": rule_exact_phrase,
    "banned_terms": rule_banned_terms,
    "required_phrase": rule_required_phrase,
    "disclosure": rule_disclosure,
}

# 셀 수 없는 조건은 12/1 범위에서 AI로 판단하지 않아요. 판단 보류로 두고 직접 확인하라고 알려요.
CHECK_YOURSELF = "직접 확인해 주세요"
HOLD_NOTES = {
    "photo_count": f"사진에 무엇이 찍혔는지는 알 수 없어요. 글을 보고 {CHECK_YOURSELF}",
    "outside_draft": f"글 밖에서 확인할 것이에요. {CHECK_YOURSELF}",
}
HOLD_DEFAULT = f"자동으로 세기 어려워요. 글을 보고 {CHECK_YOURSELF}"
# 사진을 봐야 아는 조건 (judgment의 about: "photo". 사진의 분위기·느낌, 장수 없는 장면. 2026-12-01)
HOLD_ABOUT_PHOTO = f"사진을 봐야 알 수 있어요. 사진을 보고 {CHECK_YOURSELF}"
# 막은 낱말 없이 내용을 막은 가이드 줄 (2026-12-11). 조건 뽑기(packages/extractor의 content_ban)가 붙인 이름으로 알아봐요.
# 낱말 없이 종류만 있는 쓰면 안 되는 말(category)도 같은 말이에요
BAN_CONTENT_LABEL = "쓰면 안 되는 내용"
BAN_CONTENT_NOTE = "가이드가 쓰지 말라고 한 내용이 글에 없는지 확인해 주세요"
NO_CONS_NOTE = "부정적인 내용이 글에 없는지 확인해 주세요"
HOLD_NOTES["banned_terms"] = BAN_CONTENT_NOTE
# AI가 낸 조건을 코드가 확인하지 못해 "직접 봐 주세요" 안내로 남긴 조건 (params.unverified)은 아래 unverified()가 봐요


def rule_hold(c, p, d):
    """셀 수 없는 조건(outside_draft, judgment, 낱말 없는 banned_terms): 판단 보류."""
    if c.get("type") == "judgment" and p.get("about") == "photo":
        return result(c, "hold", HOLD_ABOUT_PHOTO)
    if c.get("type") == "judgment":
        said = [s for s in (c.get("label"), p.get("question")) if isinstance(s, str)]
        if any(phrases.NO_CONS.search(s) for s in said):      # "부정적인 내용 쓰지 않기" (AI가 붙인 같은 뜻의 이름·물음도)
            return result(c, "hold", NO_CONS_NOTE)
        if c.get("label") == BAN_CONTENT_LABEL:
            return result(c, "hold", BAN_CONTENT_NOTE)
    return result(c, "hold", HOLD_NOTES.get(c.get("type"), HOLD_DEFAULT))


RULES["outside_draft"] = RULES["judgment"] = rule_hold


def rule_banner(c, d):
    """스폰서(체험단) 배너를 글 맨 위에 넣으라는 가이드 항목 (params.banner: "top". 2026-12-01).
    원칙 점검 p1과 같은 배너 판정을 써요: 화면이 서식에서 찾은 맨 위 배너(주소로 알아봐요). 못 찾았다고 고칠 것으로 하지는 않아요."""
    if d.banner_top:
        return result(c, "kept", f"글 맨 위에 체험단 배너가 있어요. 배너 글자가 또렷하게 보이는지 확인해 주세요. {BANNER_RULE}")
    if d.banner_top is None:
        return result(c, "hold", "배너는 사진이라 글만 붙여 넣으면 못 봐요. 글 맨 위에 넣었는지 직접 확인해 주세요")
    if d.banner_guess:
        return result(c, "hold", banner_guess_note(d))
    return result(c, "hold", "글 맨 위에서 체험단 배너를 못 찾았어요. 넣었는지 직접 확인해 주세요. "
                  f"주소로 알아보는 배너만 찾아요(우리 기준). {BANNER_RULE}")

# 기준 숫자(min)가 꼭 있어야 판정할 수 있는 조건. 없으면 1 같은 값을 지어내지 않고 판단 보류예요
# (감자님 packages/checker/counter.py의 "기준 횟수가 없어서 판단하지 않아요" 규칙)
NEEDS_MIN = {"keyword_count": "회", "length": "자", "photo_count": "장", "video_count": "개"}
NO_MIN = "가이드에서 숫자를 못 찾았어요. 가이드 숫자를 넣어 주세요"
UNIT_WORD = {"장": "몇 장", "개": "몇 개", "회": "몇 번", "자": "몇 자"}


# 확인하지 못해 남긴 안내 조건의 이름 끝 "(본문 키워드)" 같은 종류 → 무엇을 볼지 한 줄 (2026-12-08 카티 결정:
# "자동으로 확인하기 어려운 부분"만으로는 무엇을 보라는지 몰랐어요). 이름은 조건 뽑기(packages/extractor)가 붙여요.
# 우리가 확인하지 않았다는 것이 보이게 "확인해 주세요"로 끝내요. "없어요"처럼 확인을 마친 말은 쓰지 않아요 (2026-12-11 카티 결정)
CHECK_WHAT = {"제목 키워드": "제목에 가이드 키워드가 들어갔는지 확인해 주세요",
              "본문 키워드": "본문에 가이드 키워드가 정한 횟수만큼 들어갔는지 확인해 주세요",
              "글자 수": "글자 수가 가이드 기준을 넘었는지 확인해 주세요",
              "사진 수": "사진이 가이드가 정한 장수만큼 있는지 확인해 주세요",
              "동영상": "가이드가 정한 동영상을 넣었는지 확인해 주세요",
              "링크": "가이드가 정한 링크를 넣었는지 확인해 주세요",
              "해시태그": "가이드가 정한 해시태그를 넣었는지 확인해 주세요",
              "이름 표기": "이름을 가이드가 정한 대로 썼는지 확인해 주세요",
              "쓰면 안 되는 말": "가이드에 쓰지 말라는 표현이 있지만 자동으로 찾지 못했어요. 글에 그런 표현이 없는지 확인해 주세요",
              BAN_CONTENT_LABEL: BAN_CONTENT_NOTE,
              "사진 주의": "가이드가 사진에서 피하라고 한 것이 없는지 확인해 주세요",
              "꼭 넣을 문구": "가이드가 꼭 넣으라고 한 문구가 글에 있는지 확인해 주세요",
              "협찬 문구": "가이드가 정한 협찬 문구를 넣었는지 확인해 주세요",
              "글 내용": "가이드에서 글 내용을 정한 부분을 다시 읽고 확인해 주세요",
              "글 밖 조건": "가이드에서 글 밖 조건을 정한 부분을 다시 읽고 확인해 주세요"}
QUOTE_HEAD = 15          # 종류를 모를 때 보여 줄 가이드 줄 앞부분 글자 수 (우리 기준)


def unverified(cond: dict) -> dict:
    """확인하지 못해 남긴 안내 조건: 설명을 무엇을 볼지 한 줄로 바꿔요. 이름은 조건 뽑기가 붙인 그대로 둬요 (packages/extractor의 약속)."""
    m = re.search(r"\(([^()]+)\)\s*$", cond.get("label") or "")
    kind = m.group(1).split(":")[0].strip() if m else ""          # "쓰면 안 되는 말: 최고, 1등"처럼 막은 낱말이 붙기도 해요 (2026-12-10)
    quote = " ".join(((cond.get("guide_quote") or {}).get("text") or "").split())
    if kind in CHECK_WHAT:
        return result(cond, "hold", CHECK_WHAT[kind])
    if quote:
        head = quote if len(quote) <= QUOTE_HEAD else quote[:QUOTE_HEAD] + "…"
        return result(cond, "hold", f'가이드의 "{head}" 부분을 다시 읽고 내 글을 확인해 주세요')
    return result(cond, "hold", "자동으로 확인하지 못한 가이드 항목이 있어요. 가이드를 다시 읽고 확인해 주세요")


def judge(cond: dict, d: Draft) -> dict:
    kind = cond.get("type")
    params = cond.get("params") or {}
    if params.get("unverified"):
        # 기기에 남은 옛 안내에 막은 낱말이 붙어 있으면("(쓰면 안 되는 말: 최고, 1등)") 그 낱말을 글에서 직접 찾아요 (2026-12-11 카티 결정)
        m = re.search(r"\(쓰면 안 되는 말:\s*([^()]+)\)\s*$", cond.get("label") or "")
        words = [w.strip() for w in m.group(1).split(",") if w.strip()] if m else []
        if words:
            return rule_banned_terms(cond, {"terms": words, "scope": "title_and_body"}, d)
        return unverified(cond)
    if kind == "judgment" and params.get("banner") == "top":
        return rule_banner(cond, d)
    if not cond.get("countable"):
        return rule_hold(cond, params, d)
    rule = RULES.get(kind)
    if rule is None:
        return result(cond, "hold", "아직 자동으로 못 보는 항목이에요. 글을 보고 직접 확인해 주세요")
    if kind in NEEDS_MIN and params.get("min") is None:
        return result(cond, "hold", NO_MIN, unit=NEEDS_MIN[kind])
    try:
        out = rule(cond, params, d)
        if params.get("needs_review") is True:      # 첫 문장 바로 뒤에 넣어요 (화면 카드에 같이 보이게)
            first, _, rest = out["note"].partition(". ")
            review = f"가이드에서 {UNIT_WORD.get(out.get('unit'), '숫자가 몇')}인지 못 찾았어요. 가이드를 확인해 주세요"
            out["note"] = f"{first}. {review}" + (f". {rest}" if rest else "")
        return out
    except (KeyError, TypeError, ValueError):
        return result(cond, "hold", "가이드 항목 값이 이상해요. 가이드 항목 목록에서 값을 확인해 주세요")


# ── 원칙 점검 (네이버·공정위) ────────────────────────────────────────────

def principle(rule_id: str, label: str, status: str, note: str, spans=()) -> dict:
    spans, note = capped(spans, note)
    return {
        "rule_id": rule_id,
        "label": label,
        "status": status,
        "basis": BASIS[rule_id],
        "note": note,
        "draft_spans": spans,
    }


def countable(conds: list[dict], kind: str) -> list[dict]:
    return [c for c in conds if c.get("type") == kind and c.get("countable") and isinstance(c.get("params"), dict)]


def guide_disclosures(conds) -> list[str]:
    """가이드가 정한 협찬 문구들."""
    return [c["params"]["phrase"] for c in countable(conds, "disclosure")
            if isinstance(c["params"].get("phrase"), str) and c["params"]["phrase"].strip()]


def p1(conds, d):
    label = "협찬 표시가 제목이나 글 앞에 있음"
    rule = "\"첫 부분\" = 본문 첫 문단(우리 기준)"
    hits = disclosure_hits(d, guide_disclosures(conds), use_terms=True)
    top = [s for s in hits if is_top(d, s)]
    if top:
        hint = TOP_TITLE_HINT if top[0].get("field") == "title" else TOP_BODY_HINT
        return principle("p1", label, "kept", f"{where_top(top[0])}. {hint}. {rule}", top[:1])
    if d.banner_top:
        return principle("p1", label, "kept", f"{BANNER_HINT_NOTE}. {BANNER_RULE}")
    if d.banner_guess:                  # 목록에 없는 체험단 배너일 수 있어요. 협찬 표시가 없다고 하지 않아요
        return principle("p1", label, "hold", banner_guess_note(d), hits[:1])
    if hits and any(wants_bottom(c) for c in conds):
        # 가이드와 공정위 지침이 부딪쳐요 (2026-12-01): 가이드대로 맨 아래에 쓴 글을 고칠 것으로 하지 않고, 둘 다 지키는 길을 알려요
        return principle("p1", label, "hold", f"{GUIDE_BOTTOM}. {rule}", hits)
    if hits:
        return principle("p1", label, "missing",
                         f"협찬 표시를 글 앞으로 옮겨 주세요. 지금은 뒤쪽에 있어요. {PATTERN_NOTE}. {rule}" + banner_unseen(d, None), hits)
    if d.banner_top is None:            # 글만 붙여 넣어서 배너 그림을 볼 수 없어요. 없다고 하지 않아요
        return principle("p1", label, "hold", BANNER_UNSEEN + (f". {TITLE_UNKNOWN}" if d.title is None else ""))
    if d.title is None:
        return principle("p1", label, "hold", f"본문에서 협찬 표시를 못 찾았어요. {TITLE_UNKNOWN}")
    return principle("p1", label, "missing",
                     f"협찬 표시를 넣어 주세요. {PATTERN_NOTE}. 협찬 표현 목록은 우리 기준이에요. {BADGE_UNSEEN}")


def unclear_top(conds, d) -> tuple[list[dict], str | None]:
    """협찬 표시 자리(제목, 본문 첫 문단)에 '체험단'·'체험 후기'만 적은 곳과 그 표현.
    분명한 협찬 표시(가이드가 정한 문구, 대가성 표현, 맨 위 배너)가 글 어디에도 없을 때만 봐요. 본문 중간의 "체험 후기"는 건드리지 않아요."""
    if d.banner_top or disclosure_hits(d, guide_disclosures(conds), use_terms=True):
        return [], None
    spans, word = [], None
    for term in phrases.UNCLEAR_TERMS:
        pattern = loose(term)
        found = [span("title", m.start(), m.end()) for m in pattern.finditer(d.title)] if d.title is not None else []
        found += [body_span(m.start(), m.end()) for m in pattern.finditer(d.text) if d.in_first_para(m.start())]
        if found:
            spans, word = spans + found, word or term
    return ordered(spans), word


def p2(conds, d):
    label = "애매한 협찬 표현 없음"
    spans = []
    for term in phrases.VAGUE_TERMS:
        pattern = loose(term)
        if d.title is not None:
            spans += [span("title", m.start(), m.end()) for m in pattern.finditer(d.title)]
        spans += [body_span(m.start(), m.end()) for m in pattern.finditer(d.text)]
    notes = [f"\"받을 수 있음\" 같은 애매한 표현을 고쳐 주세요. {FTC_NOTE}. 표현 목록은 우리 기준이에요"] if spans else []
    unclear, word = unclear_top(conds, d)
    if unclear:
        notes.append(f"\"{word}\"만으로는 협찬인지 알기 어려워요. \"제공받아 썼어요\"처럼 분명하게 적어 주세요. "
                     f"공정위가 명확하지 않다고 밝힌 표현이에요" + banner_unseen(d, None))
    if spans or unclear:
        # 글만 붙여 넣어 배너 그림을 못 볼 때는 고치라고 하지 않아요. 맨 위 배너가 협찬 표시일 수 있어요
        status = "missing" if spans or d.banner_top is not None else "hold"
        return principle("p2", label, status, ". ".join(notes), spans + unclear)
    return principle("p2", label, "kept", "\"수수료를 지급받을 수 있음\" 같은 애매한 표현이 없어요")


def repeat_free_ranges(conds, d) -> list[tuple[int, int]]:
    """p3이 반복으로 세지 않는 본문 자리. 이 안의 키워드는 블로거가 고른 반복이 아니에요.
    - 가이드가 정한 문구(협찬 문구, 꼭 넣을 문구)가 있는 자리
    - 가이드가 협찬 문구를 정하지 않았거나 정한 문구가 글에 그대로는 없으면, 협찬 표시로 인정한 문장 하나만:
      본문 첫 문단에서 협찬 표현이 든 첫 문장 (협찬 표시가 제목에 있어도 이 문장은 빼요. 첫 문단 밖은 건드리지 않아요).
      제목에도 첫 문단에도 없을 때는, 가이드가 자리를 정하지 않은 협찬 항목이 "잘 지킨 것"으로 보여 주는 그 문장"""
    asked = countable(conds, "disclosure")
    said = [c["params"].get("phrase") for c in asked + countable(conds, "required_phrase")]
    out = [(s, s + len(p)) for p in said if isinstance(p, str) and p.strip() for s in find_all(d.text, p)]
    given = [c["params"]["phrase"] for c in asked if isinstance(c["params"].get("phrase"), str) and c["params"]["phrase"].strip()]
    # 가이드가 문구를 정했어도 글에는 조금 다르게 쓸 수 있어요. 그 문구를 글에서 못 찾았으면 아래처럼 협찬 문장을 알아봐서 빼요 (2026-12-01)
    if not any(find_all(d.text, p) for p in given):
        hits = disclosure_hits(d, [], use_terms=True)
        top = [s for s in hits if is_top(d, s)]
        anywhere = any(c["params"].get("position") is None for c in asked)     # 가이드가 자리를 정하지 않은 협찬 항목
        first = [s for s in top if s.get("field") != "title"]
        seen = first[0] if first else hits[0] if anywhere and hits and not top else None
        if seen:
            out.append((seen["start"], seen["end"]))
    return out


def title_repeats(conds, d) -> list[tuple[str, list[int]]]:
    """제목 안에서 TITLE_REPEAT_MIN번 이상 나오는 가이드 키워드와 그 자리 (우리 기준).
    가이드의 제목 키워드와 본문 키워드를 함께 봐요. 제목을 모르면 보지 않아요.
    긴 키워드부터 세고, 그 안에 든 짧은 키워드는 따로 세지 않아요 ("부산대 카페" 안의 "카페").
    가이드가 제목에 그대로 쓰라고 정한 표기·문구(제품명 등) 안에 든 키워드도 세지 않아요: 정한 말끼리 낱말을 나눈 것은 반복이 아니에요
    (2026-12-02 밤 카티 결정. 키워드 "수분크림" + 제품명 "이슬결 수분크림". 협찬 문구 안 키워드를 반복으로 안 세는 것과 같아요)."""
    if d.title is None:
        return []
    words: list[str] = []
    for kind in ("title_keyword", "keyword_count"):
        for c in countable(conds, kind):
            try:
                words += strs(c["params"]["keywords"])
            except (KeyError, TypeError, ValueError):
                continue
    taken, out = [], []
    for n in sorted({n for n in title_names(conds) if n not in words}, key=len, reverse=True):
        taken += [(s, s + len(n)) for s in find_all(d.title, n)]
    for k in sorted(dict.fromkeys(words), key=len, reverse=True):
        hits = [s for s in keyword_hits(d, d.title, k) if not any(a <= s and s + len(k) <= b for a, b in taken)]
        taken += [(s, s + len(k)) for s in hits]
        if len(hits) >= TITLE_REPEAT_MIN:
            out.append((k, hits))
    return out


def title_names(conds) -> list[str]:
    """제목에 그대로 쓰라고 정한 표기(exact_phrase의 allowed)와 꼭 넣을 문구(required_phrase): 제목이 범위에 들 때만."""
    out = [c["params"].get("allowed") for c in countable(conds, "exact_phrase") if c["params"].get("scope", "title_and_body") != "body"]
    out += [c["params"].get("phrase") for c in countable(conds, "required_phrase") if c["params"].get("scope", "body") != "body"]
    return [n for n in out if isinstance(n, str) and n.strip()]


def p3(conds, d):
    """같은 키워드 반복. 넘어도 고칠 것이 아니라 직접 볼 것이에요 (횟수 기준이 우리 기준이라서. 2026-12-02 카티 결정)."""
    label = "같은 키워드 반복 없음"
    # 제목 안의 되풀이: 고치라고 하지 않고 "직접 볼 것"으로만 알려요 (횟수 기준이 우리 기준이라서).
    # 가이드가 제목을 정했으면 알리지 않아요 (2026-12-10: 가이드가 먼저. 블로거가 고칠 수 없는 제목이에요)
    in_title = [] if d.title_locked else title_repeats(conds, d)
    title_spans = [span("title", s, s + len(k)) for k, hits in in_title for s in hits]
    title_note = ""
    if in_title:
        said = ". ".join(f'제목에 "{k}"{josa(k, "ga")} {len(hits)}번 나와요' for k, hits in in_title)
        title_note = f"{said}(우리 기준). {TITLE_REPEAT_NOTE}"
    limits: dict[str, int] = {}
    for c in countable(conds, "keyword_count"):
        try:
            need = number(c["params"]["min"])
            for k in strs(c["params"]["keywords"]):
                limits[k] = max(limits.get(k, 0), need)
        except (KeyError, TypeError, ValueError):
            continue
    if not limits:
        if title_note:
            return principle("p3", label, "hold", title_note, title_spans)
        return None          # 가이드에 키워드 횟수가 없으면 볼 것이 없어서 결과에 넣지 않아요 (2026-12-08 카티 결정: 해당 없는 항목은 빼요)

    spans, notes, most = [], [], None
    free = repeat_free_ranges(conds, d)
    for k, need in limits.items():
        # 해시태그 안의 키워드는 반복으로 치지 않아요 (가이드가 태그에 넣으라고 한 것일 수 있어요).
        # 가이드가 정한 문구와 협찬 표시 문장 안의 키워드도 치지 않아요 (가이드가 시킨 대로 쓴 것이에요)
        # 같은 낱말만 세는 키워드(태그 칸까지 세는 방식)는 반복도 같은 낱말만 봐요. 횟수에 안 들어간 붙여 쓴 말을 반복으로 세지 않아요
        hits = [s for s in keyword_hits(d, d.text, k) if not in_hashtag(d.text, s) and not any(a <= s < b for a, b in free)]
        if most is None or len(hits) > most[1]:
            most = (k, len(hits), need)
        if len(hits) > need * KEYWORD_REPEAT_FACTOR:
            spans += [body_span(s, s + len(k)) for s in hits]
            notes.append(f'"{k}"{josa(k, "eul")} {len(hits)}번 썼어요. 가이드 숫자({need}번)의 {KEYWORD_REPEAT_FACTOR}배를 넘어요')
        # 키워드가 든 문장 번호를 찾고, 번호가 이어진 문장들의 키워드 위치를 모아요.
        # (문장마다 전부 훑지 않아요. 큰 원고와 많은 키워드로 서버를 붙잡는 것을 막아요.)
        where: dict[int, list[int]] = {}
        for s in hits:
            i = bisect.bisect_right(d.sentence_starts, s) - 1
            if i >= 0 and s < d.sentences[i][1]:
                where.setdefault(i, []).append(s)
        twice = [body_span(s, s + len(k)) for i in sorted(where) if i + 1 in where or i - 1 in where for s in where[i]]
        if twice:
            spans += twice
            notes.append(f'이어진 두 문장에 "{k}"{josa(k, "ga")} 반복돼요')
    if notes:
        note = f"{'. '.join(notes)}. 줄일지 직접 확인해 주세요. {KEYWORD_NOTE}. {OURS_COUNT}" + (f". {title_note}" if title_note else "")
        return principle("p3", label, "hold", note, title_spans + spans)
    if title_note:
        return principle("p3", label, "hold", title_note, title_spans)
    k, n, need = most
    return principle("p3", label, "kept",
                     f'"{k}" {n}번이에요. 가이드 숫자({need}번)의 {KEYWORD_REPEAT_FACTOR}배를 넘으면 알려요(우리 기준)')


# 네이버 안의 주소 (지도·플레이스·블로그·스마트스토어 등). 근거 문장이 "외부로 이동하는" 링크라서 바깥 링크로 세지 않아요 (2026-12-01 카티 결정)
NAVER_LINK = re.compile(r"^(?:https?:)?(?://)?(?:[^/?#@]*@)?(?:[a-z0-9-]+\.)*(?:naver\.com|naver\.me|naver\.net|pstatic\.net)(?:[:/?#]|$)", re.I)


def p4(conds, d):
    """가이드에 없는 바깥 링크가 많은지. 넘어도 고칠 것이 아니라 직접 볼 것이에요 (숫자가 우리 기준이고, 검수를 통과한 실제 글도 넘었어요. 2026-12-01)."""
    label = "바깥 링크가 많지 않음"
    inside = [l for l in d.links if NAVER_LINK.match(l["url"].strip())]
    outside = [l for l in d.links if l not in inside]
    required = 0                                      # 가이드가 넣으라고 한 링크 가운데 바깥 것 (주소 없이 개수만 정한 것은 바깥으로 쳐요)
    for c in countable(conds, "link"):
        try:
            url = c["params"].get("url")
            required += (0 if NAVER_LINK.match(url.strip()) else 1) if isinstance(url, str) and url.strip() else number(c["params"].get("min", 1))
        except ValueError:
            continue
    extra = max(0, len(outside) - required)
    taken = len(outside) - extra                      # 가이드가 넣으라고 한 링크로 보고 뺀 수
    left = [f"가이드가 넣으라고 한 링크 {taken}개는 뺐" if taken else "", f"네이버 안 링크 {len(inside)}개는 세지 않았" if inside else ""]
    left = [part for part in left if part]
    said = f"바깥 링크가 {extra}개예요" + (f" ({'고, '.join(left)}어요)" if left else "")
    rule = f"가이드에 없는 링크가 {EXTRA_LINK_LIMIT}개를 넘으면 알려요(우리 기준)"
    if extra > EXTRA_LINK_LIMIT:
        return principle("p4", label, "hold",
                         f"{said}. 줄일지 직접 확인해 주세요. {LINK_NOTE}. 가이드에 없는 링크가 {EXTRA_LINK_LIMIT}개를 넘으면 알려요. {OURS_NUMBER}",
                         [l["span"] for l in outside if l["span"]])
    return principle("p4", label, "kept", f"{said}. {rule}")


def p5(d):
    """사진에 비해 글이 충분한지. 모자라도 고칠 것이 아니라 직접 볼 것이에요 (글자 수 기준이 우리 기준이라서. 2026-12-02 카티 결정)."""
    label = "사진에 비해 글이 충분함"
    photos = d.req.get("photo_count")
    rule = f"{CHARS_PER_PHOTO}자보다 적으면 알려요(우리 기준)"
    if photos is None:
        return principle("p5", label, "hold", "사진 수를 몰라서 아직 못 봤어요. 사진 수를 알려 주시면 볼게요")
    if photos == 0:
        return principle("p5", label, "kept", f"사진이 없어요. 사진 1장당 글자 수가 {rule}")
    per = d.chars / photos
    if per < CHARS_PER_PHOTO:
        return principle("p5", label, "hold", f"사진 1장당 글이 약 {round(per)}자예요. 글을 더 쓸지 직접 확인해 주세요. {TEXT_NOTE}. "
                         f"사진 1장당 {CHARS_PER_PHOTO}자보다 적으면 알려요. {OURS_NUMBER}")
    return principle("p5", label, "kept", f"사진 1장당 글이 약 {round(per)}자예요. {rule}")


def p6():
    """기자단 가이드일 때만 나와요. 셀 수 없는 판단이라 AI 후보 문장이 붙기 전까지 판단 보류예요."""
    return principle("p6", "기자단의 체험 표현", "hold",
                     f"기자단 가이드예요. 직접 체험한 것처럼 읽히는 표현이 있는지 글을 보고 {CHECK_YOURSELF}")


# "AI 활용" 표시 줄 (p7). 가이드가 생성형 AI를 막으면 문제가 될 수 있다고 알리고, 아니면 "참고"로만 보여요.
AI_MARK_NOTE = "본문에 \"AI 활용\" 표시 줄이 있어요. 이 표시가 네이버가 붙이는 것인지는 확인이 필요해요"
AI_OFTEN = "체험단 가이드는 생성형 AI 사용을 막는 경우가 많아요"


def ai_ban(conditions: dict) -> dict | None:
    """가이드가 생성형 AI로 글 쓰는 것을 막으면 조건 목록의 ai_ban 칸({banned, quotes}), 아니면 None.
    엔진은 판단하지 않아요 (2026-12-03). 판단은 가이드를 읽는 코드(packages/extractor/extract.py의 ai_ban) 한 곳에서 하고, 여기는 그 칸만 읽어요.
    칸이 없는 조건 목록(옛 저장 캠페인)은 서버가 같이 받은 가이드 글로 다시 판단해서 채워요 (apps/api/server.py의 judged_ban)."""
    ban = conditions.get("ai_ban") if isinstance(conditions, dict) else None
    return ban if isinstance(ban, dict) and ban.get("banned") is True else None


def p7(d, conditions: dict):
    """본문에 "AI 활용" 표시 줄이 있을 때의 항목. 상태는 늘 판단 보류예요."""
    spans = [body_span(s, e) for s, e in d.ai_marks]
    if ai_ban(conditions):
        return principle("p7", "\"AI 활용\" 표시", "hold",
                         f"{AI_MARK_NOTE}. 가이드가 생성형 AI 사용을 금지해서 문제가 될 수 있어요", spans)
    if not isinstance(conditions.get("ai_ban"), dict):      # 금지인지 판단하기 전의 조건 목록: 없다고 말하지 않아요
        return principle("p7", "참고: \"AI 활용\" 표시", "hold", f"참고: {AI_MARK_NOTE}. {AI_OFTEN}. 가이드를 확인해 주세요", spans)
    return principle("p7", "참고: \"AI 활용\" 표시", "hold",
                     f"참고: {AI_MARK_NOTE}. 가이드에는 생성형 AI 금지 문장이 없어요. {AI_OFTEN}", spans)


# ── p8: 가이드 문장을 그대로 옮긴 곳 (2026-12-01. 점검 요청에 가이드 글이 있을 때만) ──────────────────
COPY_NOTE = "네이버는 업체가 전달한 원고를 올리지 말라고 안내해요"


def squeezed(text: str) -> tuple[str, list[int]]:
    """띄어쓰기와 줄바꿈을 뺀 글과, 그 글자마다의 원래 자리."""
    at = [i for i, ch in enumerate(text) if not ch.isspace()]
    return "".join(text[i] for i in at), at


def guide_wants(conds: list[dict]) -> list[str]:
    """가이드가 글에 그대로 넣으라고 한 글자들: 꼭 넣을 문구, 협찬 문구, 정해 준 표기, 링크 주소, 키워드, 태그. 옮겨 써야 하는 것이라 세지 않아요."""
    out = []
    for c in conds:
        p = c.get("params") if isinstance(c.get("params"), dict) else {}
        out += [p.get(key) for key in ("phrase", "allowed", "url")]
        out += [v for key in ("keywords", "tags") for v in (p.get(key) if isinstance(p.get(key), list) else [])]
    return [s for s in out if isinstance(s, str) and s.strip()]


def copied_spans(guide: str, d, conds: list[dict]) -> list[tuple[int, int]]:
    """가이드와 내 글에 띄어쓰기를 빼고 COPY_CHARS자 넘게 똑같이 나오는 구절의 자리 (내 글 기준, 앞에서부터).

    가이드의 (COPY_CHARS + 1)자 조각을 모두 모아 두고, 내 글을 한 글자씩 밀며 같은 조각이 있는지 봐요. 이어지는 조각은 한 곳으로 묶어요.
    가이드가 넣으라고 한 글자(guide_wants)와 주소(URL)는 옮겨 써야 하는 것이라, 찾은 구절에서 그 글자 수를 빼고도 COPY_CHARS자를 넘을 때만 세요
    (꼭 넣을 문구만 옮긴 곳은 세지 않고, 키워드가 든 문장을 통째로 옮긴 곳은 세요).
    """
    n = COPY_CHARS + 1
    source = squeezed(nfc(guide)[0])[0]
    flat, at = squeezed(d.text)
    if len(source) < n or len(flat) < n:
        return []
    wanted = bytearray(len(flat))                    # 가이드가 넣으라고 한 글자와 주소의 자리
    for literal in {squeezed(nfc(s)[0])[0] for s in guide_wants(conds)}:
        start = flat.find(literal) if literal else -1
        while start >= 0:
            wanted[start:start + len(literal)] = b"\x01" * len(literal)
            start = flat.find(literal, start + 1)
    for m in URL.finditer(d.text):
        a, b = bisect.bisect_left(at, m.start()), bisect.bisect_left(at, m.end())
        wanted[a:b] = b"\x01" * (b - a)
    pieces = {source[i:i + n] for i in range(len(source) - n + 1)}
    runs: list[list[int]] = []
    for i in range(len(flat) - n + 1):
        if flat[i:i + n] in pieces:
            if runs and i < runs[-1][1]:             # 조각이 겹쳐 이어질 때만 한 곳이에요 (맞닿기만 한 것은 따로 세요)
                runs[-1][1] = i + n
            else:
                runs.append([i, i + n])
    return [(at[a], at[b - 1] + 1) for a, b in runs if (b - a) - sum(wanted[a:b]) > COPY_CHARS]


# ── p11: 사고 나서 돌려받는 캠페인의 "직접 샀다"는 말 (2026-12-03 카티 결정 20·21·22) ──────────────────
def payback_quotes(conds: list[dict]) -> list[dict]:
    """사고 나서 돌려받는 캠페인이면 그렇게 본 가이드 문장들 (조건의 인용에서 찾아요). 아니면 빈 목록.
    점검은 가이드 원문을 못 봐요. 가이드를 읽는 코드(packages/extractor/extract.py의 add_payback)가 그 줄을 "원고 밖" 항목으로 실어 줘요.
    낱말 규칙은 packages/checker/phrases.py 한 곳에 있어요 (payback)."""
    quotes = [q for c in conds for q in (c.get("guide_quote"), *(c.get("extra_quotes") or [])) if isinstance(q, dict)]
    return [q for q in quotes if phrases.payback(q.get("text"))]


def p11(conds, d):
    """돌려받는 캠페인의 글에 직접 샀다는 말이 있으면 "직접 볼 것"으로 알려요. 늘 판단 보류예요 (막지 않아요: 사실일 수 있어요).
    돌려받는 캠페인이 아니거나 그런 말이 없으면 결과에 넣지 않아요.
    공식 근거로 말하는 것은 "돌려받는 글도 협찬 표시가 필요해요"까지예요 (2026-12-04 카티 결정). 직접 샀다는 말을 짚는 것은 우리 기준이에요."""
    if not payback_quotes(conds):
        return None
    spans = [span("title", m.start(), m.end()) for m in phrases.BOUGHT.finditer(d.title or "")] \
        + [body_span(m.start(), m.end()) for m in phrases.BOUGHT.finditer(d.text)]
    if not spans:
        return None
    return principle("p11", "직접 샀다는 말", "hold",
                     f"가이드에 사고 나서 돌려받는다는 안내가 있어요. 공정위는 돌려받는 글도 협찬 표시를 하라고 안내해요. "
                     f"글에 직접 샀다는 말이 {len(spans)}곳 있어요. "
                     "협찬 표시와 함께 읽어도 괜찮은지 직접 봐 주세요. 우리 기준이에요", spans)


EXAMPLE_TAG = "[예시]"          # AI 초안의 예시 문장 표시 (packages/draft/draft.py의 EXAMPLE_MARK)


def p9(d):
    """AI 초안의 [예시] 표시가 남아 있는지 (2026-12-02 카티 결정). 남았으면 고칠 것이에요: 블로거가 자기 경험으로 바꿔 쓸 자리라서요.
    초안 점검과 점검 결과 모두 이 규칙을 써요. 남은 게 없으면 결과에 넣지 않아요."""
    spans = [span("title", s, s + len(EXAMPLE_TAG)) for s in find_all(d.title or "", EXAMPLE_TAG)] \
        + [body_span(s, s + len(EXAMPLE_TAG)) for s in find_all(d.text, EXAMPLE_TAG)]
    if not spans:
        return None
    return principle("p9", "예시 문장이 남아 있음", "missing", f"예시 문장이 {len(spans)}곳 남아 있어요. 내 경험으로 바꿔 주세요", spans)


LIST_MIN = 3                  # p10: 제목에 가이드 낱말(키워드·이름·태그)이 이만큼 이상이고 (우리 기준)
LIST_REST = 4                 # 그 밖의 글자(기호·띄어쓰기 빼고)가 이 수 이하면 "키워드 나열 같음" (우리 기준)
LIST_NOTE = "네이버는 키워드를 늘어놓기만 한 글은 걸러질 수 있다고 안내해요"


def guide_words(conds: list[dict]) -> list[str]:
    """가이드가 정한 낱말: 키워드, 이름 표기, 꼭 넣을 문구, 태그. 긴 것부터."""
    out = []
    for c in conds:
        p = c.get("params") if isinstance(c.get("params"), dict) else {}
        if c.get("type") in ("title_keyword", "keyword_count"):
            out += strs(p.get("keywords") or [], allow_empty=True)
        elif c.get("type") == "exact_phrase" and isinstance(p.get("allowed"), str):
            out.append(p["allowed"])
        elif c.get("type") == "required_phrase" and isinstance(p.get("phrase"), str):
            out.append(p["phrase"])
        elif c.get("type") == "hashtag":
            out += [t.lstrip("#") for t in strs(p.get("tags") or [], allow_empty=True)]
    return sorted({w.strip() for w in out if w.strip()}, key=len, reverse=True)


def p10(conds, d):
    """제목이 키워드 나열 같은지 (2026-12-02 밤). 걸릴 때만 "직접 볼 것"으로 나와요. 몇 개부터인지는 우리 기준이에요."""
    if not d.title or d.title_locked:          # 가이드가 정한 제목은 알리지 않아요 (2026-12-10)
        return None
    rest, found = d.title, 0
    for w in guide_words(conds) + sorted(d.tag_area, key=len, reverse=True):
        if w and w in rest:
            found += 1
            rest = rest.replace(w, " ")
    if found < LIST_MIN or len(re.sub(r"[^0-9A-Za-z가-힣]", "", rest)) > LIST_REST:
        return None
    # 가이드가 제목에 키워드를 모두 넣으라고 했으면 빼라고 하지 않고, 모두 넣되 문장으로 이으라고 해요 (가이드가 먼저. 2026-12-02 밤 카티 결정)
    every = any(c["params"].get("pick") in ("each", "both") for c in countable(conds, "title_keyword"))
    return principle("p10", "제목이 키워드 나열 같음", "hold",
                     f"제목이 키워드를 늘어놓기만 한 것 같아요. 읽히는 한 문장인지 직접 확인해 주세요. "
                     + ("키워드는 모두 넣되 문장으로 이어 주세요. " if every else "") + f"{LIST_NOTE}. "
                     f"가이드 낱말 {LIST_MIN}개 이상에 다른 말이 {LIST_REST}자 이하면 알려요. {OURS_NUMBER}", [span("title", 0, len(d.title))])


def p8(conds, d, guide: str):
    """가이드 문장을 그대로 옮긴 곳. 고치라고 하지 않고 "직접 볼 것"으로만 알려요 (글자 수 기준이 우리 기준이라서)."""
    label = "가이드 문장을 그대로 옮긴 곳"
    rule = f"띄어쓰기를 빼고 {COPY_CHARS}자 넘게 같으면 알려요(우리 기준)"
    found = copied_spans(guide, d, conds)
    if not found:
        return principle("p8", label, "kept", f"가이드와 똑같은 긴 구절이 없어요. {rule}")
    return principle("p8", label, "hold",
                     f"가이드와 똑같은 구절이 {len(found)}곳 있어요. 내 말로 바꿔 쓸지 직접 확인해 주세요. {COPY_NOTE}. "
                     f"띄어쓰기를 빼고 {COPY_CHARS}자 넘게 같으면 알려요. {OURS_NUMBER}. 가이드가 넣으라고 한 문구와 키워드는 뺐어요",
                     [body_span(s, e) for s, e in found])


# ── 조언: 검색에 잘 뜨게 · 더 많이 눌리게 (2026-12-02 밤 카티 결정) ─────────────────
# 업계에서 많이 권하는 방법이에요. 효과가 확인된 건 아니에요. 판정이 아니라서 tips에 group·grade를 붙여 담고, 요약 개수에 넣지 않아요.
# 내 글에서 짚을 자리가 있을 때만 카드로 내요. 일반 조언 한 줄은 화면이 묶음 아래에 따로 보여 줘요.
HEAD_MAX = 30                 # 소제목: 이 글자 수 이하의 한 줄, 문장 끝이 없고 앞이나 뒤가 빈 줄·사진 (우리 기준)
HEAD_END = re.compile(r"[.!?…~]$|[요다죠음함임됨듯까네]$")
HEADS_FROM = 600              # 띄어쓰기 빼고 이 글자 수 이상인데 소제목이 없으면 알려요 (우리 기준)
LONG_PARA = 200               # 띄어쓰기 빼고 이 글자 수를 넘는 문단은 "긴 문단" (우리 기준)
COVER_AFTER = 400             # 첫 사진이 글 이 글자 수(띄어쓰기 빼고) 뒤에 나오면 알려요 (우리 기준)
GREETING = re.compile(r"안녕|반가|이웃님|여러분")
# 인사·들어가는 말 (우리 기준): 협찬 문구 다음 세 문장이 모두 이런 말이면 "첫 두세 줄에 결론" 카드를 내요
INTRO = re.compile(r"안녕|반가|이웃님|여러분|오늘은|포스팅|소개해|소개할|가져왔|리뷰해 ?볼|다녀왔|알려 ?드릴")
INTRO_LINES = 3
FIRST_LINE_FRAME = "결론부터 말하면, ○○이 가장 좋았어요."      # 제안 첫 줄 (빈칸 틀. 블로거가 채워요)
# 가이드가 그 자리를 정했는지 보는 낱말 (애매하면 카드를 숨겨요. 가이드가 먼저)
GUIDE_TITLE = re.compile(r"제목")
# 키워드·태그 항목은 "제목에 키워드를 넣어 주세요"처럼 늘 제목을 말해요. 그건 제목 모양을 정한 게 아니라서, 모양을 말할 때만 숨겨요 (2026-12-02 밤)
# "아래 제목을 그대로"는 제목을 정한 것, "제목:" 뒤에 넣을 낱말 종류만 적은 줄("브랜드 이름, 키워드 하나 골라서")은 아니에요 (2026-12-10)
TITLE_SHAPE = re.compile(r"제목.{0,20}(형식|양식|틀|말머리|시작|끝나|끝맺|\[|\+|순서)|제목[은을를이]?\s*(?:아래\s*|위\s*)?그대로"
                         r"|제목\s*[:：](?![^\n]*(?:이름|키워드|골라|고를|고른|선택|포함|자유))")
# 꼭 넣을 문구·표기도 "제목에 이 말을 넣어 주세요"일 뿐이라 같이 봐요 (2026-12-10 코디네이터 판단: 제목 조언이 다시 나와요)
WORD_ITEMS = ("title_keyword", "keyword_count", "hashtag", "required_phrase", "exact_phrase")
GUIDE_OPENING = re.compile(r"첫\s*(문단|줄|문장|부분)|도입|서두|시작\s*(부분|문단)|인사")
GUIDE_COVER = re.compile(r"대표\s*(사진|이미지)|썸네일|첫\s*(번째\s*)?(사진|이미지)")
NUM_UNIT = re.compile(r"\d[\d,.]*\s?(?:원|분|시간|일|주|개월|년|개|가지|곳|번|장|명|층|kg|g|ml|mL|%|cm|평)")
KEYWORD_VIEW_MAX = 10


def head_lines(d: Draft) -> list[tuple[int, int]]:
    """소제목으로 보이는 줄의 자리 (우리 기준). 줄바꿈이 빠진 붙여넣기면 찾지 않아요."""
    if d.flat:
        return []
    out, pos = [], 0
    lines = d.text.split("\n")
    for i, line in enumerate(lines):
        key = line.strip()
        tail = re.sub(r"[^0-9A-Za-z가-힣.!?…~]+$", "", key)
        before = lines[i - 1].strip() if i else ""
        after = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if (tail and len(key) <= HEAD_MAX and key not in MARKS and not key.startswith("#") and not URL.search(key)
                and not HEAD_END.search(tail) and EXAMPLE_TAG not in key and i + 1 < len(lines)
                and (not before or not after or before in MARKS or after in MARKS)):
            start = pos + line.index(key)
            out.append((start, start + len(key)))
        pos += len(line) + 1
    return out


def paragraphs(d: Draft) -> list[tuple[int, int]]:
    """빈 줄이나 사진 자리로 나뉜 글 문단의 자리."""
    out, pos, start, end = [], 0, None, None
    for line in d.text.split("\n") + [""]:
        key = line.strip()
        if not key or key in MARKS:
            if start is not None:
                out.append((start, end))
            start = None
        else:
            start = pos if start is None else start
            end = pos + len(line.rstrip())
        pos += len(line) + 1
    return out


def line_end(text: str, at: int) -> int:
    """그 자리가 든 줄의 끝 (제안 첫 줄을 인사 줄 다음에 넣을 자리)."""
    end = text.find("\n", at)
    return len(text) if end < 0 else end


def guide_says(conds: list[dict], pattern: re.Pattern) -> bool:
    """가이드 항목(이름·가이드 문장)이 그 자리를 말하는지. 말하면 그 자리의 조언은 숨겨요 (2026-12-02 밤 카티 결정: 가이드가 먼저)."""
    for c in conds:
        quotes = [c.get("guide_quote") or {}] + list(c.get("extra_quotes") or [])
        if pattern.search(" ".join([c.get("label") or ""] + [q.get("text") or "" for q in quotes if isinstance(q, dict)])):
            return True
    return False


# ── 제목 추천 (2026-12-02 밤 카티 결정): AI 없이 제목 틀만. 말투 카드의 제목 습관 짜임, 없으면 업종 기본 틀(조사 K)에
# 가이드 키워드와 정한 이름을 코드가 채워요. 나머지는 ○○로 비워 두고 블로거가 채워요 ──
# 분야 대괄호에 쓸 말과 기본 틀의 보통 길이(띄어쓰기 포함, 실제 글 제목을 센 숫자에서 정한 우리 기준). packages/draft/draft.py도 이것을 써요
FIELDS = (("카페", r"카페|커피|라떼|디저트", (45, 55)), ("맛집", r"맛집|식당|메뉴|음식|고기|요리", (45, 55)),
          ("뷰티", r"크림|화장품|세럼|토너|스킨|뷰티|피부|립|선크림", (40, 50)), ("교육", r"학원|강의|수업|과외|공부|교육", (50, 70)))
REGION = re.compile(r"(?<![가-힣])[가-힣]{2,5}(?:동|구|역|시|군|읍|면|리)(?![가-힣])")      # 앞이 두 글자 이상 ("자리"는 지역이 아니에요)
TITLE_FRAMES = {"카페": ("대괄호", "키워드", "이름", "구체", "좋은 점", "글 종류"), "맛집": ("대괄호", "키워드", "이름", "구체", "좋은 점", "글 종류"),
                "뷰티": ("대괄호", "키워드", "누구", "어떻게", "좋은 점", "이름", "글 종류"),
                "교육": ("대괄호", "키워드", "누구", "어떻게", "결과", "이름", "글 종류")}
OTHER_FRAME = ("대괄호", "키워드", "구체", "좋은 점", "이름", "글 종류")
FRAME_BLANKS = {"누구": "○○ 찾는 분께", "어떻게": "○○ 해 본", "좋은 점": "○○ 좋았던", "결과": "○○ 달라진", "숫자": "○주", "구체": "○○", "괄호": "(○○)"}
TAIL_DENIAL = re.compile(r"내\s*돈\s*내\s*산|구[매입]\s*(후기|리뷰|기)")      # 대가를 받지 않았다는 끝맺음은 협찬 글 제목에 쓰지 않아요


def fields_in(conds: list[dict]) -> list[tuple[str, tuple[int, int]]]:
    """가이드 항목의 이름과 값에서 찾은 업종 (FIELDS 차례)."""
    text = json.dumps([[c.get("label"), c.get("params")] for c in conds], ensure_ascii=False)
    return [(name, size) for name, rx, size in FIELDS if re.search(rx, text)]


def title_frame(conds: list[dict], habit: dict | None) -> str:
    """제목 틀 한 줄. 가이드 제목 키워드(하나 고르기면 하나, 모두면 모두)와 정한 이름은 글자 그대로, 같은 낱말은 두 번 넣지 않아요."""
    habit = habit if isinstance(habit, dict) else {}
    fields = [n for n, _ in fields_in(conds)]
    order = [k for k in habit.get("order") or [] if isinstance(k, str)] or list(TITLE_FRAMES.get(fields[0] if fields else "", OTHER_FRAME))
    if habit.get("order") and (habit.get("bracket") or 0) >= 0.5 and "대괄호" not in order:
        order.insert(0, "대괄호")
    keys = []
    for c in countable(conds, "title_keyword"):
        words = strs(c["params"].get("keywords") or [], allow_empty=True)
        keys += words if c["params"].get("pick") in ("each", "both") else words[:1]
    if not keys:
        keys = [w for c in countable(conds, "keyword_count") for w in strs(c["params"].get("keywords") or [], allow_empty=True)][:1]
    keys = list(dict.fromkeys(keys))
    names = [a for c in countable(conds, "exact_phrase") for a in [c["params"].get("allowed")] if isinstance(a, str) and a.strip()][:1]
    names = [n for n in names if not any(n in k for k in keys)]
    fixed = " ".join(keys + names)
    regions = [m.group() for t in keys + names for m in REGION.finditer(t)]
    kinds = habit.get("bracket_kinds") or []
    out = []
    for piece in order:
        if piece == "대괄호":
            word = next((w for w in ([regions[0]] if "지역" in kinds and regions else []) + fields + ["체험", "리뷰"] if w not in fixed), None)
            if word:
                out.append(f"[{word}]")
                fixed += " " + word
        elif piece == "지역":
            if regions and regions[0] not in " ".join(out) and not any(regions[0] in k for k in keys):
                out.append(regions[0])
        elif piece == "키워드":
            out.append(" ".join(keys) if keys else "○○")
        elif piece == "이름":
            out.append(names[0] if names else "○○")
        elif piece == "글 종류":
            out.append(next((t for t in habit.get("tails") or [] if isinstance(t, str) and not TAIL_DENIAL.search(t)), "후기"))
        elif piece in FRAME_BLANKS:
            out.append(FRAME_BLANKS[piece])
    return " ".join(dict.fromkeys(out)) if out else "○○"


# ── 가이드가 제목을 정했나 (2026-12-10): 초안·독자 엔진·점검이 모두 title_lock 하나로 봐요. 같은 가이드면 늘 같은 답이에요 ──
GUIDE_BLANK = re.compile(r"[○◯△□]{2,}|ㅇㅇ|(?<![A-Za-z])(?:OO|XX)(?![A-Za-z])|" + NAME_SLOT.pattern)      # 가이드의 빈자리 (블로거가 채울 몫)
TITLE_GIVEN = r"제목\s*(?:은|는|을|를|이)?\s*(?:아래\s*|위\s*)?그대로"      # "아래 제목을 그대로 써 주세요", "제목은 아래 그대로"
# "제목:" 뒤에 넣을 낱말 종류(키워드, 이름, 상품명, 택 N개, +, 포함, 자유)만 적은 줄은 정한 제목이 아니에요
TITLE_KINDS = r"키워드|이름|(?:상품|제품|매장|업체|상호|브랜드|가게|업장)명|택\s*\d|선택|골라|고르|고를|고른|포함|자유|\+"
# "제목:" 뒤가 글자 수·숫자 기준뿐인 줄("30자 이내", "25~35자")도 정한 제목이 아니에요
TITLE_SIZE = r"(?=[^\n]*\d)[\d\s~\-–,./()자글이내상하외정도미만초과사까지]+$"
# ponytail: 가이드 줄의 낱말로만 봐요 (우리 기준). 돌려 말한 가이드는 놓쳐요. 놓치면 낱말을 늘려요
TITLE_LOCK = re.compile(r"제목\s*(?:은|는|:|：)?\s*(?:형식|양식|틀|예시|고정|그대로)|" + TITLE_GIVEN
                        + r"|제목\s*[:：]\s*(?![^\n]*(?:" + TITLE_KINDS + r"))(?!" + TITLE_SIZE + r")\S")


def title_lock(conditions: dict | list | None, guide_text: str | None = None) -> dict:
    """가이드가 제목을 정했는지: {"locked": bool, "title": 글자 그대로 쓰라고 한 제목 또는 None}.
    제목 전체를 정한 것만 잡아요 (2026-12-10 코디네이터 판단): 그대로 쓰라고 한 제목 키워드 항목,
    가이드 글 줄과 항목에 딸린 가이드 문장의 "제목 형식·양식·틀·고정·그대로"와 "제목:" 뒤에 정한 제목.
    가이드 글이 없으면 항목과 그 가이드 문장만 봐요 (초안 점검처럼 가이드 글 대신 항목 문장을 받아도 같은 답이에요).
    꼭 넣을 문구·표기는 범위가 제목이어도 잠그지 않아요: 그 말이 들어가야 한다는 뜻일 뿐이에요 (쪼개지 않는 규칙은 따로 있어요).
    제목 글자는 항목에서만 줘요: 가이드 글의 "제목:" 줄은 잠그기만 해요 ("제목: 30자 이내"가 제목이 되지 않게)."""
    conds = (conditions.get("conditions") if isinstance(conditions, dict) else conditions) or []
    title = None
    for c in conds:
        words = [w for w in (c.get("params") or {}).get("keywords") or [] if isinstance(w, str) and w.strip() and not GUIDE_BLANK.search(w)]
        if (c.get("type") == "title_keyword" and c.get("countable") is not False and len(words) == 1
                and re.search(TITLE_GIVEN, (c.get("guide_quote") or {}).get("text") or "")):
            title = words[0].strip()
            break
    # "아래 제목을 그대로 써 주세요" 줄 바로 다음 줄이 제목 하나뿐인 제목 키워드 항목이면 그 제목이에요 (2026-12-11 카티 결정: 글자 그대로 써요)
    for c in ([] if title or not guide_text else conds):
        words = [w for w in (c.get("params") or {}).get("keywords") or [] if isinstance(w, str) and w.strip() and not GUIDE_BLANK.search(w)]
        q = c.get("guide_quote") or {}
        s, e = q.get("start"), q.get("end")
        if (c.get("type") == "title_keyword" and c.get("countable") is not False and len(words) == 1 and isinstance(s, int) and isinstance(e, int)
                and guide_text[s:e] == q.get("text") and " ".join(words[0].split()) == " ".join(
                    guide_text[guide_text.rfind("\n", 0, s) + 1:(guide_text.find("\n", e) + 1 or len(guide_text) + 1) - 1].split()).strip("-•·* ")
                and re.search(TITLE_GIVEN, guide_text[:guide_text.rfind("\n", 0, s) + 1].rstrip().rsplit("\n", 1)[-1])):
            title = words[0].strip()
            break
    quotes = [q.get("text") for c in conds for q in [c.get("guide_quote") or {}, *(c.get("extra_quotes") or [])] if isinstance(q, dict)]
    text = "\n".join([guide_text or "", *(q for q in quotes if isinstance(q, str))])
    lines = any(TITLE_LOCK.search(ln) for ln in text.splitlines())
    return {"locked": bool(title or lines), "title": title}


def advice(conds: list[dict], d: Draft) -> list[dict]:
    """조언 카드 (내 글에 맞춘 것만). 판정을 바꾸지 않아요. 가이드와 부딪히면 그 카드는 내지 않아요 (가이드가 먼저).
    suggest가 있으면 화면이 "이렇게 바꿔 볼 수도 있어요"로 보여 주고, 블로거가 누를 때만 바꿔 넣어요."""
    out = []
    title_rule = (d.title_locked or guide_says([c for c in conds if c["type"] not in WORD_ITEMS], GUIDE_TITLE)
                  or guide_says([c for c in conds if c["type"] in WORD_ITEMS], TITLE_SHAPE))

    def add(kind, group, grade, label, note, spans=(), suggest=None):
        spans, note = capped(list(spans), note)
        out.append({"tip_id": f"a{len(out) + 1}", "kind": kind, "group": group, "grade": grade, "label": label, "note": note,
                    "templates": [], "draft_spans": spans, **({"suggest": suggest} if suggest else {})})

    # 검색에 잘 뜨게 ① 키워드는 제목 앞쪽에 (업계 글 여러 곳)
    words = [w for c in countable(conds, "title_keyword") for w in strs(c["params"].get("keywords") or [], allow_empty=True)]
    words += [w for c in countable(conds, "keyword_count") if c["params"].get("scope") in ("title", "title_and_body", "title_body_tags")
              for w in strs(c["params"].get("keywords") or [], allow_empty=True)]
    if d.title and words and not title_rule:
        lead = re.match(r"\s*(?:[\[【][^\]】]*[\]】]\s*)?", d.title).end()        # 맨 앞 대괄호는 습관이라 건너뛰어요
        hits = sorted((s, w) for w in dict.fromkeys(words) for s in keyword_hits(d, d.title, w))
        if hits and hits[0][0] > lead:
            at, w = hits[0]
            moved = " ".join((d.title[:lead] + w + " " + d.title[lead:at] + " " + d.title[at + len(w):]).split())
            add("title_front", "search", "C", "키워드는 제목 앞쪽에",
                f"제목에서 키워드가 {at + 1}번째 글자부터 나와요. 앞쪽으로 옮기는 걸 권해요. \"{w}\"{josa(w, 'eul')} 맨 앞에 두는 블로거가 많아요",
                [span("title", at, at + len(w))], {"field": "title", "text": moved})
    # 더 많이 눌리게 ⓪ 제목 추천 (2026-12-02 밤 카티 결정): 가이드가 제목 모양을 정했으면 숨겨요 (가이드가 먼저).
    # AI 없이 틀만이에요. 화면의 "추천 제목 받기"를 누를 때만 AI가 제목 하나를 줘요 (/api/title)
    if not title_rule:
        habit = d.req.get("title_habit") if isinstance(d.req.get("title_habit"), dict) else None
        add("title_pick", "click", "C", "제목 추천",
            ("내 제목 습관 짜임에 키워드와 이름을 넣었어요" if habit and habit.get("order") else "업종에서 흔히 쓰는 짜임에 키워드와 이름을 넣었어요")
            + ". ○○는 내 글에 맞게 채워 주세요", (), {"field": "title", "text": title_frame(conds, habit)})
    # 검색에 잘 뜨게 ② 소제목·문단 나누기 (네이버 서치어드바이저 안내 + 업계 글)
    heads = head_lines(d)
    if not d.flat and d.chars >= HEADS_FROM and not heads:
        add("heads", "search", "A", "소제목으로 나누기",
            f"소제목이 없어요. 글이 {d.chars:,}자라 소제목 2~3개로 나누는 걸 권해요. 네이버는 소제목과 문단 나누기를 쓰라고 안내해요. "
            f"{HEADS_FROM}자라는 숫자는 우리 기준이에요")
    long_ones = [(a, b) for a, b in paragraphs(d) if len(re.sub(r"\s", "", d.text[a:b])) > LONG_PARA] if not d.flat else []
    if long_ones:
        add("paragraphs", "search", "A", "짧은 문단",
            f"긴 문단이 {len(long_ones)}곳이에요. 2~3문장씩 나누는 걸 권해요. 띄어쓰기 빼고 {LONG_PARA}자가 넘으면 알려요. 이 숫자는 우리 기준이에요",
            [body_span(a, b) for a, b in long_ones])
    # 더 많이 눌리게 ① 첫 두세 줄에 결론 (업계 글 여러 곳)
    shown = disclosure_hits(d, guide_disclosures(conds), True)
    after = max((s["end"] for s in shown if s.get("field") != "title" and s["start"] < BODY_FRONT_CHARS), default=0)
    # 협찬 문구 → 인사 다음 두세 줄 안에 결론이 있으면 괜찮아요 (2026-12-02 밤: 우리 초안 차례와 같게). 세 문장이 모두 인사·들어가는 말일 때만 알려요
    opening = [(a, b) for a, b in d.sentences if a >= after and d.text[a:b].strip() not in MARKS][:INTRO_LINES]
    if len(opening) == INTRO_LINES and all(INTRO.search(d.text[a:b]) for a, b in opening) and not guide_says(conds, GUIDE_OPENING):
        add("first_lines", "click", "C", "첫 두세 줄에 결론",
            f"협찬 문구 다음 {INTRO_LINES}문장이 모두 인사예요. 인사 바로 다음에 결론이나 가장 좋았던 점을 쓰는 걸 권해요",
            [body_span(opening[0][0], opening[-1][1])], {"field": "body", "at": line_end(d.text, opening[0][1]), "text": FIRST_LINE_FRAME})
    # 더 많이 눌리게 ② 대표 사진 (업계 글)
    photo = next((m.start() for m in re.finditer(r"(?m)^\s*\[사진\]\s*$", d.text)), None)
    banner_rule = any(c["params"].get("banner") == "top" for c in conds)
    if guide_says(conds, GUIDE_COVER):
        pass                                          # 가이드가 대표 사진·첫 사진을 정했으면 말하지 않아요
    elif d.banner_top:
        # 배너를 내리면 협찬 표시가 첫 부분에서 빠져요(공정위 기준). 배너는 그대로 두라고 먼저 말해요 (2026-12-02 밤 카티 결정)
        if not banner_rule:
            add("cover_photo", "click", "C", "대표 사진 고르기",
                "협찬 배너는 그대로 두고, 대표 사진을 따로 지정해 보세요. 안 고르면 맨 위 그림이 대표가 된다고 해요")
    elif photo is not None and len(re.sub(r"\s", "", d.text[:photo])) > COVER_AFTER:
        add("cover_photo", "click", "C", "대표 사진 고르기",
            f"첫 사진이 글 {len(re.sub(chr(92) + 's', '', d.text[:photo])):,}자 뒤에 나와요. 가장 눈에 띄는 한 장을 대표 사진으로 고르는 걸 권해요")
    # 더 많이 눌리게 ③ 제목에 구체적인 숫자 (업계 글 여러 곳). 본문에 실제로 있는 숫자만 보여 줘요
    # [예시] 문장(블로거가 바꿔 쓸 자리)의 숫자는 고르지 않아요. 블로거가 쓴 문장과 메모에서 온 문장(표시가 없는 문장)만 (2026-12-02 밤)
    own = " ".join(d.text[a:b] for a, b in d.sentences if EXAMPLE_TAG not in d.text[a:b])
    nums = list(dict.fromkeys(m.group().replace(" ", "") for m in NUM_UNIT.finditer(own)))[:3]
    if d.title and not re.search(r"\d", d.title) and nums and not title_rule:
        add("title_number", "click", "C", "제목에 구체적인 숫자",
            f"본문에 {', '.join(chr(39) + n + chr(39) for n in nums)}이 있어요. 제목에 구체적인 숫자를 쓰는 블로거가 많아요")
    return out


def keyword_view(conds: list[dict], d: Draft) -> dict | None:
    """키워드 보기: 가이드 키워드와 블로거가 적은 키워드가 제목·본문·소제목·태그에 몇 번 있는지. 바깥 데이터 없이 세기만 해요."""
    guide = list(dict.fromkeys(w for c in conds if c.get("type") in ("title_keyword", "keyword_count") and isinstance(c.get("params"), dict)
                               for w in strs(c["params"].get("keywords") or [], allow_empty=True) if w.strip()))
    mine = [w.strip()[:40] for w in d.req.get("my_keywords") or [] if isinstance(w, str) and w.strip()]
    mine = [w for w in dict.fromkeys(mine) if w not in guide]
    heads = head_lines(d)
    tags = {t.replace(" ", "") for t in d.tag_area} | {h.lstrip("#") for h in d.req.get("hashtags") or [] if isinstance(h, str)}
    rows = []
    for word, source in [(w, "guide") for w in guide] + [(w, "mine") for w in mine]:
        hits = keyword_hits(d, d.text, word)
        in_heads = sum(any(a <= s < b for a, b in heads) for s in hits)
        rows.append({"word": word, "source": source, "title": len(keyword_hits(d, d.title, word)) if d.title else 0,
                     "body": len(hits) - in_heads, "heads": in_heads, "tags": sum(word.replace(" ", "") in t for t in tags)})
    head_text = " ".join(d.text[a:b] for a, b in heads)
    names = [c["params"]["allowed"] for c in countable(conds, "exact_phrase") if isinstance(c["params"].get("allowed"), str)]
    unused = [w for w in dict.fromkeys(guide + names) if w not in head_text and w.replace(" ", "") not in tags and not w.startswith(("http", "#"))]
    rows, unused = rows[:KEYWORD_VIEW_MAX], unused[:KEYWORD_VIEW_MAX]
    return {"rows": rows, "unused": unused} if rows or unused else None


# ── 도움이 될 팁 ─────────────────────────────────────────────────────────
# 판정이 아니에요. results·principles·summary에 넣지 않고 tips에만 담아서, 팁이 있어도 "고칠 곳" 수는 그대로예요.
# 가이드가 생성형 AI 이용을 막는 경우가 많아서 문장을 써 주지 않아요. 위치와, 빈칸(○○)이 있는 짧은 고정 틀만 알려요.
# 키워드 조건이 "빠짐"으로 판정됐을 때만 만들어요 (판단 보류면 모자란지 알 수 없어서 만들지 않아요).
TIP_KEYWORDS = 3          # pick이 each인 조건 하나에서 자리 추천 팁을 만드는 키워드 수 (우리 기준)
TIP_PLACES = 2            # 자리 추천 팁 하나가 짚는 문단 수
TIP_MIN_CHARS = 10        # 이보다 짧은 문단(공백 제외)은 짚지 않아요 (우리 기준)
TIP_MAX = 10              # 한 번에 돌려주는 팁 수의 상한 (우리 기준). 큰 입력으로 서버를 붙잡는 것도 막아요
TIP_SELF = "문장은 직접 써 주세요. 아래 짧은 틀은 참고용이고 ○○은 직접 채워요"


def squash(text: str) -> tuple[str, list[int]]:
    """띄어쓰기(공백·탭)를 뺀 글과, 그 글자마다의 원래 위치. 줄바꿈은 남겨서 줄을 넘어 찾지 않아요."""
    at = [i for i, ch in enumerate(text) if ch not in " \t\u00a0"]
    return "".join(text[i] for i in at), at


def loose_hits(squashed: tuple[str, list[int]], keyword: str) -> list[tuple[int, int]]:
    """띄어쓰기만 다른 형태까지 찾은 키워드 자리 (start, end). "부산맛집" → "부산 맛집"도 찾아요.
    정규식을 쓰지 않고 글자 찾기(find)로만 해요. 긴 키워드와 큰 원고로 서버를 붙잡는 것을 막아요."""
    text, at = squashed
    needle = "".join(keyword.split())
    return [(at[i], at[i + len(needle) - 1] + 1) for i in find_all(text, needle)]


def josa(word: str, kind: str) -> str:
    """받침을 보고 고른 조사. kind: "ro"(로/으로), "eul"(을/를), "ga"(이/가). 한글로 끝나지 않으면 둘 다 적어요."""
    last = word[-1]
    if not "가" <= last <= "힣":
        return {"ro": "(으)로", "eul": "을(를)", "ga": "이(가)"}[kind]
    final = (ord(last) - 0xAC00) % 28
    if kind == "ro":
        return "로" if final in (0, 8) else "으로"        # 받침이 없거나 ㄹ
    if kind == "ga":
        return "이" if final else "가"
    return "을" if final else "를"


def region_of(keyword: str) -> str | None:
    """키워드 앞머리의 지역 이름 ("부산맛집" → "부산", "솔밭동 카페" → "솔밭동"). 아니면 None (우리 기준)."""
    k = "".join(keyword.split())
    for name in sorted(phrases.REGIONS, key=len, reverse=True):
        if k.startswith(name) and len(k) > len(name):
            return name
    for kind in phrases.PLACE_KINDS:
        head = k[:-len(kind)] if k.endswith(kind) else ""
        if len(head) >= 2 and head.endswith(phrases.REGION_ENDS):
            return head
    return None


def short_keywords(c: dict, r: dict, d: Draft) -> tuple[list[tuple[str, int]], list[tuple[str, str]]]:
    """빠짐으로 판정된 키워드 조건에서 기준에 못 미친 (키워드, 모자란 횟수)와 찾아본 글. 아니면 빈 목록.
    세는 법은 판정 규칙(rule_keyword_count, rule_title_keyword)과 같아요."""
    if r["status"] != "missing" or not c.get("countable") or c.get("type") not in ("keyword_count", "title_keyword"):
        return [], []
    p = c["params"]
    keywords = list(dict.fromkeys(p["keywords"]))
    if c["type"] == "title_keyword":
        return [(k, 1) for k in keywords if not keyword_hits(d, d.title, k)], [("title", d.title)]
    if p.get("scope") == "title_body_tags":       # 태그 칸까지 세는 방식: 판정과 같이 제목 + 본문 + 태그 칸, 같은 낱말만
        texts = ([("title", d.title)] if d.title is not None else []) + [("body", d.text)]
        counts = {k: (lambda t, b, g: len(t) + len(b) + g)(*tag_scope_where(d, k)) for k in keywords}
    else:
        texts, _ = fields(d, p.get("scope", "body"))
        counts = {k: sum(len(find_all(t, k)) for _, t in texts) for k in keywords}
    if p.get("pick") == "sum":          # 합계 기준: 어느 키워드를 넣어도 돼요. 많이 쓴 것부터
        lack = p["min"] - sum(counts.values())
        return [(k, lack) for k in sorted(keywords, key=lambda k: -counts[k])], texts
    return [(k, p["min"] - n) for k, n in counts.items() if n < p["min"]], texts


def tip_places(d: Draft, keyword: str, starts: list[int]) -> list[dict]:
    """키워드가 어울리는 문단 1~2곳 (우리 기준: 지역 이름, "다녀왔"·"추천" 같은 낱말, 첫·끝 문단).
    starts는 본문에서 이 키워드(띄어쓰기만 다른 형태 포함)가 있는 자리예요.
    ponytail: 낱말 목록으로 고르는 단순한 방법이에요. 가게 이름은 조건 목록에 없어서 보지 않아요.
    - 키워드가 이미 있는 문단, 대가성 문구 줄, 해시태그·주소만 있는 줄, [사진] 줄은 빼요.
    - 키워드가 든 문장 바로 옆 문장도 빼요. 거기에 넣으면 p3 "이어진 두 문장에 같은 키워드"에 걸려요."""
    region = region_of(keyword)
    has = set()                         # 키워드가 든 문장 번호. 해시태그 안의 키워드는 p3처럼 반복으로 치지 않아요
    for s in starts:
        i = bisect.bisect_right(d.sentence_starts, s) - 1
        if i >= 0 and s < d.sentences[i][1] and not in_hashtag(d.text, s):
            has.add(i)
    paras, pos = [], 0
    for line in d.text.split("\n"):
        start, pos = pos, pos + len(line) + 1
        words = line.split()
        if (words and line.strip() not in MARKS and not all(w.startswith("#") or URL.fullmatch(w) for w in words)
                and not any(term in line for term in (*phrases.DISCLOSURE_TERMS, *phrases.UNCLEAR_TERMS))):
            paras.append((start, start + len(line)))
    found = []
    for n, (start, end) in enumerate(paras):
        lo, hi = bisect.bisect_left(d.sentence_starts, start), bisect.bisect_left(d.sentence_starts, end)
        safe = [i for i in range(lo, hi) if not has & {i - 1, i, i + 1}]
        at = bisect.bisect_left(starts, start)
        if (at < len(starts) and starts[at] < end) or not safe:      # 이 문단에 키워드가 이미 있어요
            continue
        s, e = d.sentences[safe[0]][0], d.sentences[safe[-1]][1]
        while e < end and d.text[e] in ".!?":
            e += 1
        text = d.text[s:e]
        if len("".join(text.split())) < TIP_MIN_CHARS:
            continue
        score = ((n in (0, len(paras) - 1)) + (3 if region and region in text else 0)
                 + sum(weight for weight, cues in phrases.PLACE_CUES if any(cue in text for cue in cues)))
        if score:
            found.append((-score, s, e, safe[0], safe[-1]))
    picked = []
    for _, s, e, a, b in sorted(found):
        if all(a > last + 1 or b < first - 1 for _, _, first, last in picked):      # 고른 두 곳도 서로 이어지지 않게
            picked.append((s, e, a, b))
        if len(picked) == TIP_PLACES:
            break
    return [body_span(s, e) for s, e, _, _ in sorted(picked)]


def tips(conds: list[dict], results: list[dict], d: Draft) -> list[dict]:
    """도움이 될 팁: 띄어쓰기 안내(keyword_spacing)와 넣을 자리 추천(keyword_place). 판정(results)을 읽기만 해요.
    팁은 TIP_MAX개까지만 만들어요. 넘으면 거기서 멈춰요 (조건과 키워드가 아주 많아도 일이 한없이 늘지 않아요)."""
    out, seen = [], set()
    squashed: dict[str, tuple[str, list[int]]] = {}      # 띄어쓰기를 뺀 제목·본문. 처음 쓸 때 한 번만 만들어요
    wanted: dict[str, list[tuple[int, int]]] = {}        # 가이드가 넣으라고 한 글자(태그, 문구, 표기, 링크 주소)와 주소의 자리

    def add(kind, c, keyword, label, note, spans, frames=()):
        key = (kind, keyword, tuple((s.get("field"), s["start"]) for s in spans))
        if key in seen:               # 같은 키워드를 두 조건이 말할 때 같은 팁을 두 번 내지 않아요
            return
        seen.add(key)
        spans, note = capped(spans, note)
        out.append({"tip_id": f"t{len(out) + 1}", "kind": kind, "condition_id": c["id"], "label": f'{label}: "{keyword}"',
                    "note": note, "templates": list(frames), "draft_spans": spans})

    for c, r in zip(conds, results):
        short, texts = short_keywords(c, r, d)
        if not short:
            continue
        in_body = c["type"] == "keyword_count" and c["params"].get("scope", "body") != "title"
        # 자리 추천: each는 모자란 키워드마다(앞에서부터 몇 개), 나머지는 기준에 가장 가까운 키워드 하나만
        place = short[:TIP_KEYWORDS] if c["params"].get("pick") == "each" else sorted(short, key=lambda x: x[1])[:1]
        for k, lack in short:
            if len(out) >= TIP_MAX:
                return out
            hits = {}
            for f, t in texts:
                if f not in squashed:
                    squashed[f] = squash(t)
                    # 필수 해시태그나 꼭 넣을 문구, 링크 주소는 띄어 쓸 수 없어요. 그 안은 짚지 않아요 (2026-12-01)
                    wanted[f] = [(m.start(), m.end()) for m in URL.finditer(t)] + [
                        (s, s + len(lit)) for lit in set(guide_wants(conds)) for s in find_all(t, lit)]
                hits[f] = loose_hits(squashed[f], k)
            spaced = [(f, s, e) for f, t in texts for s, e in hits[f]
                      if t[s:e] != k and (s == 0 or not WORD_CHAR.match(t[s - 1]))
                      and not any(a <= s and e <= b for a, b in wanted[f])]
            if spaced:
                how = ("가이드와 똑같이 써야" if any(ch.isspace() for ch in k) else "붙여 써야")
                what = ("표기와 띄어쓰기가 다른 곳" if any(ch.isspace() for ch in k) else "사이를 띄어 쓴 곳")
                add("keyword_spacing", c, k, "띄어쓰기 안내",
                    f'키워드 "{k}" {what}이 {len(spaced)}곳 있어요. {how} 키워드로 세져요',
                    [span(f, s, e) for f, s, e in spaced[:MAX_SPANS + 1]])       # 위치는 상한까지만 만들어요 (개수는 전부 센 값)
            if not in_body or (k, lack) not in place or len(spaced) >= lack:      # 띄어 쓴 곳만 고쳐도 채워지면 자리 추천은 안 해요
                continue
            frames = phrases.TIP_FRAMES_REGION if region_of(k) else phrases.TIP_FRAMES_GENERAL
            frames = [f.format(k=k, ro=josa(k, "ro"), eul=josa(k, "eul")) for f in frames]
            spans = tip_places(d, k, [s for s, _ in hits["body"]])
            if spans:
                note = (f'"{k}"{josa(k, "eul")} {lack}번 더 넣을 때 표시한 문단에 넣으면 자연스러워요. 지역 이름이나 "다녀왔", "추천", "메뉴" 같은 말이 '
                        f"있는 문단과 첫·끝 문단에서 골랐어요(우리 기준). 같은 키워드가 든 문장 바로 옆은 뺐어요. {TIP_SELF}")
            else:
                note = (f'"{k}"{josa(k, "eul")} {lack}번 더 넣을 때 지역·가게 소개, 방문 이유, 마무리 문단에 넣으면 자연스러워요'
                        f"(우리 기준). 이 글에서는 어울리는 문단을 따로 짚지 못했어요. {TIP_SELF}")
            add("keyword_place", c, k, "넣을 자리 추천", note, spans, frames)
    return out[:TIP_MAX]


# ── 구조가 빠진 붙여넣기 (2026-12-01) ─────────────────────────────────────────
FLAT_NOTICE = "줄바꿈과 사진 정보가 빠진 채로 붙여 넣어졌어요. 글쓰기 화면에서 다시 복사하거나 확장으로 점검해 주세요."
FLAT_WHY = "줄바꿈이 빠진 채 붙여 넣어져서"


def flat_holds(conds: list[dict], results: list[dict], principles: list[dict], d: Draft) -> None:
    """줄바꿈이 빠지면 첫 문단, 사진 자리, 글자 수를 믿을 수 없어요. 그것에 기대는 판정만 직접 볼 것으로 바꿔요 (그 자리에서 고쳐요).
    - 글자 수: 줄 가운데의 자리 글자는 뺀 값을 보여 주고 직접 볼 것
    - 사진·동영상 수: 블로거가 직접 적은 수가 아니면 직접 볼 것
    - 협찬 문구의 자리(가이드 항목의 "맨 위"와 "맨 아래", 원칙 점검 p1): 본문에서 찾은 문구가 글 앞인지 알 수 없어서 직접 볼 것. 문구가 아예 없으면 그대로예요
    - 사진 대비 글(p5): 직접 볼 것"""
    typed = lambda key: d.by_user and d.req.get(key) is not None
    in_body = lambda item: any(s.get("field") != "title" for s in item["draft_spans"])
    for c, r in zip(conds, results):
        kind, p = c.get("type"), c.get("params") if isinstance(c.get("params"), dict) else {}
        if not c.get("countable") or r["status"] == "hold":
            continue
        if kind == "length":
            r["status"] = "hold"
            r["note"] = (f"{FLAT_WHY} 글자 수가 정확하지 않을 수 있어요. 직접 확인해 주세요 {now(r['actual'], r['expected'], '자')}. "
                         "\"[사진]\" 같은 자리 글자는 뺐어요")
        elif kind in ("photo_count", "video_count") and not typed(kind):
            name = "사진" if kind == "photo_count" else "동영상"
            r.update(status="hold", actual=None, note=f"{FLAT_WHY} {name} 수를 못 봤어요. {name} 수를 직접 확인해 주세요")
        elif kind == "disclosure" and p.get("position") == "top" and in_body(r):
            r.update(status="hold", note=f"협찬 문구는 있어요. {FLAT_WHY} 글 앞에 있는지는 못 봤어요. 직접 확인해 주세요")
        elif wants_bottom(c) and in_body(r):          # 줄바꿈이 없으면 어디든 "맨 아래"로 보여요
            r.update(status="hold", note=f"문구는 있어요. {FLAT_WHY} 글 맨 아래에 있는지는 못 봤어요. 직접 확인해 주세요")
    for item in principles:
        if item["rule_id"] == "p1" and item["status"] != "hold" and in_body(item):
            item.update(status="hold", note=f"협찬 표시는 있어요. {FLAT_WHY} 글 앞에 있는지는 못 봤어요. 직접 확인해 주세요")
        elif item["rule_id"] == "p5" and item["status"] != "hold" and not typed("photo_count"):
            item.update(status="hold", note=f"{FLAT_WHY} 사진 수를 못 봤어요. 직접 확인해 주세요")


# ── 전체 ─────────────────────────────────────────────────────────────────

def check(conditions: dict, request: dict, title_guide: str | None = None) -> dict:
    """조건 목록(conditions 0.4)과 점검 요청(check-request 0.4)을 받아 점검 결과(check-result 0.4)를 돌려줘요.
    title_guide: 제목을 정했는지 볼 가이드 글 (없으면 요청의 guide_text). 초안 점검은 p8에 항목 문장만 싣고, 제목은 가이드 글 전체로 봐요."""
    d = Draft(request)
    conds = conditions.get("conditions") or []
    d.title_locked = title_lock(conds, request.get("guide_text") if title_guide is None else title_guide)["locked"]
    d.exact_words = exact_words(conds)
    # 가이드가 맨 위 배너를 요구한 줄들 (rule_disclosure가 배너와 문구를 각각 요구했는지 볼 때 써요)
    d.banner_asks = [(q.get("start", 0), q.get("end", 0), q.get("text") or "") for c in conds if (c.get("params") or {}).get("banner") == "top"
                     for q in [c.get("guide_quote") or {}]]
    # 본문에서 가이드가 정한 협찬 문구가 있는 자리 (키워드 횟수 결과에 "협찬 문구 안 N번 포함"을 붙일 때 써요)
    d.disclosure_ranges = [r for c in countable(conds, "disclosure") for ph in [c["params"].get("phrase")]
                           if isinstance(ph, str) and ph.strip() for r in phrase_spans(d.text, ph)]
    results = [judge(c, d) for c in conds]
    principles = [p for p in (p1(conds, d), p2(conds, d), p3(conds, d), p4(conds, d), p5(d)) if p]      # 해당 없는 원칙(None)은 빼요
    if conditions.get("campaign_type") == "기자단":
        principles.append(p6())
    if d.ai_marks:
        principles.append(p7(d, conditions))
    guide = request.get("guide_text")
    if isinstance(guide, str) and guide.strip():      # 가이드 글을 같이 보냈을 때만 (없으면 결과가 지금과 같아요)
        principles.append(p8(conds, d, guide))
    listed = p10(conds, d)
    if listed:                                        # 제목이 키워드 나열 같을 때만 (없으면 결과가 지금과 같아요)
        principles.append(listed)
    left_over = p9(d)
    if left_over:                                     # [예시] 표시가 남았을 때만 (없으면 결과가 지금과 같아요)
        principles.append(left_over)
    bought = p11(conds, d)
    if bought:                                        # 돌려받는 캠페인의 글에 직접 샀다는 말이 있을 때만 (없으면 결과가 지금과 같아요)
        principles.append(bought)
    if d.flat:
        flat_holds(conds, results, principles, d)
    # 링크 위치처럼 여러 항목이 같은 위치 객체를 나눠 쓰기도 해요. 객체마다 한 번만 바꿔요.
    extra = tips(conds, results, d) + advice(conds, d)    # 판정이 끝난 뒤에 읽기만 해요. 요약(summary)에는 들어가지 않아요
    view = keyword_view(conds, d)
    done: set[int] = set()
    for item in results + principles + extra:
        for s in item["draft_spans"]:
            if id(s) not in done:
                done.add(id(s))
                d.to_orig(s)
    out = {"version": VERSION, "summary": summarize(conds, results), "results": results, "principles": principles,
           "tips": extra}
    if view:                      # 셀 키워드가 있을 때만 (2026-12-02 밤)
        out["keyword_view"] = view
    if d.flat:                    # 안내가 있을 때만 칸을 넣어요 (없으면 결과가 지금과 같아요)
        out["notices"] = [{"kind": "flat_paste", "note": FLAT_NOTICE}]
    return out


def summarize(conds: list[dict], results: list[dict]) -> dict:
    """원고 밖 조건(outside_draft)은 결과 목록에는 있지만 요약 개수에서는 빼요."""
    return {s: sum(r["status"] == s for c, r in zip(conds, results) if c.get("type") != "outside_draft")
            for s in ("kept", "missing", "hold")}
