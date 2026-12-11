"""가이드 원문 → 조건 목록 (contracts conditions 0.4).

LLM은 조건을 뽑기만 해요. 아래는 전부 코드가 해요.
- 인용 문구(quote)가 가이드 원문에 실제로 있는지 확인하고, 없으면 그 조건을 버려요.
- 위치(start, end)는 코드가 원문에서 다시 찾아 계산해요 (코드 포인트).
- 키워드·금지어·필수 문구 같은 글자가 원문에 있는지 확인하고, 없으면 그 조건을 버려요.
- 기준 숫자가 인용 문구에 안 보이면 조건은 남기고 needs_review 표시를 달아요.
- 셀 수 있는 조건인지(countable), 가이드 형식(platform)도 코드가 정해요.

이 파일은 가이드 글을 화면이나 로그에 찍지 않아요. 파일에 남기는 것은 cache_dir를 줬을 때뿐이에요
(개발용 packages/extractor/cache/, 저장소에 올라가지 않음). 서버에서는 cache_dir 없이 불러요.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
from pathlib import Path

from packages.checker import phrases

from . import client
from .prompt import OUTPUT_SCHEMA, SYSTEM_PROMPT, TYPES

VERSION = "0.4"
ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = Path(__file__).resolve().parent / "cache"
PRIVATE_CACHE_DIR = CACHE_DIR / "private"     # 실제 가이드(private 샘플)의 AI 결과는 여기에 따로 둬요
DEFAULT_MODEL = "claude-haiku-5-5"      # 개발 중 기본. .env의 PROMPATCH_MODEL로 바꿔요
MODEL_ENV = "PROMPATCH_MODEL"
PROMPT_VERSION = hashlib.sha256(
    (SYSTEM_PROMPT + json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, sort_keys=True)).encode("utf-8")
).hexdigest()[:12]

REVIEWPLACE_HEADS = ("제목키워드", "본문키워드", "캠페인 안내", "리뷰어 미션")
NOT_COUNTABLE = ("outside_draft", "judgment")


last_usage: dict | None = None      # 마지막 AI 호출의 토큰 수 (숫자만)


class ExtractError(Exception):
    """API를 부르지 못했거나 응답을 쓸 수 없을 때. 메시지에 가이드 글을 넣지 않아요. code는 ai.client의 이유 코드예요."""

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


# 조건을 버린 이유 코드. 기록(서버 로그, 측정 결과)에는 이 코드와 조건 종류, 개수만 남겨요. 가이드 글은 남기지 않아요.
QUOTE_NOT_FOUND = "QUOTE_NOT_FOUND"            # 인용 문구가 가이드 원문에 없음
VALUE_NOT_IN_GUIDE = "VALUE_NOT_IN_GUIDE"      # 키워드·금지어·문구·태그·주소가 가이드 원문에 없음
SCHEMA_INVALID = "SCHEMA_INVALID"              # 조건 모양이 아니거나, 모르는 종류거나, 꼭 있어야 하는 값이 비었음
LIMIT_EXCEEDED = "LIMIT_EXCEEDED"              # 개수·길이·숫자가 상한을 넘음
MISSION_KEYWORD_LINE = "MISSION_KEYWORD_LINE"  # 리뷰어 미션의 "키워드" 줄 (위의 키워드 조건과 같은 조건)
DUP_EXACT_PHRASE = "DUP_EXACT_PHRASE"          # 표기 조건과 같은 문장에서 나온, 조건이 붙은 필수 문구
DUPLICATE = "DUPLICATE"                        # 똑같은 조건이 두 번 나옴
FIXED_FIELD = "FIXED_FIELD"                    # 코드가 이미 읽은 칸(〔코드가 읽은 칸〕)을 인용함
SAME_LINE_COUNTABLE = "SAME_LINE_COUNTABLE"    # 셀 수 있는 조건이 이미 나온 가이드 줄에서 AI가 덧붙인 셀 수 없는 조건
SHORT_QUOTE = "SHORT_QUOTE"                    # R7: 인용이 띄어쓰기 빼고 8글자 이하이고 요청 말이 없는 셀 수 없는 조건 (칸 이름만 잡음)
SAME_PARAMS = "SAME_PARAMS"                    # R9: 종류와 기준이 똑같은 셀 수 있는 조건의 두 번째부터
SAME_QUOTE_JUDGMENT = "SAME_QUOTE_JUDGMENT"    # R3: 같은 가이드 문장에서 이름과 물음까지 같은 셀 수 없는 조건의 두 번째부터
DROP_CODES = (QUOTE_NOT_FOUND, VALUE_NOT_IN_GUIDE, SCHEMA_INVALID, LIMIT_EXCEEDED, MISSION_KEYWORD_LINE,
              DUP_EXACT_PHRASE, DUPLICATE, FIXED_FIELD, SAME_LINE_COUNTABLE, SHORT_QUOTE, SAME_PARAMS, SAME_QUOTE_JUDGMENT)
# 셀 수 있는 조건과 같은 가이드 줄에서 나온 AI의 셀 수 없는 조건(judgment)은 버려요 (2026-11-28, 저장된 응답 48개로 잼: docs/metrics.md)
DROP_SAME_LINE_JUDGMENT = True


class Drop(Exception):
    """이 조건은 버려요. 이유 코드와, 사람이 읽을 이유를 담아요."""

    def __init__(self, code: str, reason: str):
        super().__init__(reason)
        self.code = code


# ── 설정 ─────────────────────────────────────────────────────────────────

def load_env(path: Path = ROOT / ".env") -> None:
    """.env의 KEY=VALUE를 환경 변수로 읽어요. 이미 있는 값은 건드리지 않고, 아무것도 출력하지 않아요."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def model_name() -> str:
    return os.environ.get(MODEL_ENV, "").strip() or DEFAULT_MODEL


# ── LLM 부르기 ───────────────────────────────────────────────────────────

def as_data(guide: str) -> str:
    """가이드 속의 <guide>, </guide>가 우리 태그를 닫고 나오지 못하게 한 칸 띄워요 (프롬프트 주입 막기).

    AI에게 보내는 사본에만 해요. 인용 확인과 위치 계산은 원래 가이드로 해요.
    """
    return re.sub(r"<(/?)\s*(guide)", r"<\1 \2", guide, flags=re.IGNORECASE)


# 코드가 이미 읽은 고정 칸은 AI에 보내는 사본에서 이 표시로 바꿔요. AI가 같은 조건을 또 뽑지 않아서 출력이 짧아지고(빨라지고),
# 원고 밖 칸(추가 안내사항, 리뷰 시 주의사항)을 조건으로 잘못 뽑는 일도 줄어요 (2026-11-27 실제 AI 시험 뒤)
FIXED_MARK = "〔코드가 읽은 칸〕"
EFFORT = "medium"                  # 생각은 끈 채로 쓰는 effort. 실제 가이드로 잰 값: low와 같은 정확도, 가장 긴 것 8.8초 (docs/metrics.md)
FIXED_NOTE = f"\n\n{FIXED_MARK}으로 바꾼 곳은 코드가 이미 읽었어요. 그 자리의 조건은 뽑지 말고, quote로도 쓰지 마세요."


def masked(guide: str, form: str | None = None) -> str:
    """AI에 보내는 사본: 코드가 읽은 칸을 FIXED_MARK 한 줄로 바꿔요. 인용 확인과 위치 계산은 원래 가이드로 해요.
    가이드라인 칸 형식의 "리뷰 시 주의사항"과 NOTICE는 업체 양식의 고정 문장이라 통째로 가려요 (2026-11-27). NOTICE의 스폰서 배너
    문장(4번)은 코드가 따로 읽어 조건으로 만들어요(fixed_sentences). 미션 칩 형식의 "추가 안내사항"도 같은 방식이에요."""
    ranges = []
    for cond, (bs, be) in read_fixed(guide, form):
        if be <= bs:
            continue                                  # 가이드 안의 모순 표시처럼 칸이 없는 것
        ranges.append((bs, be))
    out, pos = [], 0
    for bs, be in sorted(ranges):
        if bs < pos:
            bs = pos
        if be <= bs:
            continue
        out += [guide[pos:bs], FIXED_MARK]
        pos = be
    return "".join(out) + guide[pos:]


def build_request(guide: str, form: str | None = None) -> dict:
    """Messages API에 보낼 값. 가이드는 <guide> 태그 안에 자료로만 넣어요.

    속도: 생각(thinking)을 끄고 effort를 낮춰요. 출력은 정해진 JSON 형식(구조화 출력)이라 설명을 쓰지 않아요.
    claude-haiku-5-5는 temperature 같은 값을 기본값 말고는 받지 않아요(400). 그래서 흔들림은 형식 고정, 생각 끄기,
    코드가 읽은 칸 가리기로 줄여요.
    """
    text = masked(guide, form)
    note = FIXED_NOTE if FIXED_MARK in text else ""
    return {
        "model": model_name(),
        "max_tokens": 8000,
        "system": client.cached_system(SYSTEM_PROMPT),      # 지침은 캐시해요 (가이드는 캐시 뒤 messages에)
        "messages": [{"role": "user", "content": f"<guide>\n{as_data(text)}\n</guide>{note}"}],
        "thinking": {"type": "disabled"},
        "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
    }


def call_llm(guide: str, form: str | None = None) -> dict:
    """AI API를 한 번 불러 LLM이 뽑은 조건(가공 전)을 받아요. 부르는 일은 ai.client가 해요 (시간 제한, 재시도, 캐싱)."""
    global last_usage
    try:
        data, usage = client.call(build_request(guide, form))
    except client.AIError as e:
        raise ExtractError(str(e), e.code) from e
    # ponytail: 마지막 호출의 토큰 수만 기억해요 (숫자뿐). 동시에 여러 요청이 오면 섞일 수 있어요. 비용을 정확히 재려면 호출마다 돌려주게 바꿔요.
    last_usage = usage
    return data


# ── 코드로 확인하고 형식 맞추기 ──────────────────────────────────────────

# 따옴표는 종류가 달라도 같은 글자로 봐요 (“ ” ‘ ’ ' " 등)
QUOTE_MARKS = str.maketrans({c: '"' for c in "“”„‟＂«»‘’‚‛＇'`´"})


@functools.lru_cache(maxsize=8)
def _flat(text: str) -> tuple[str, tuple[int, ...]]:
    """띄어쓰기·줄바꿈을 빼고 따옴표 종류를 하나로 맞춘 글자와, 그 글자들의 원래 위치.
    한 가이드의 인용을 여러 번 찾을 때 가이드 전체를 매번 다시 만들지 않게 결과를 기억해 둬요 (값은 바꾸지 않는 tuple)."""
    keep = [(i, ch) for i, ch in enumerate(text) if not ch.isspace()]
    return "".join(ch for _, ch in keep).translate(QUOTE_MARKS), tuple(i for i, _ in keep)


def find_quote(guide: str, quote: str) -> tuple[int, int] | None:
    """인용 문구의 원문 위치.

    띄어쓰기·줄바꿈, 따옴표 종류, 줄 맨 앞의 번호나 "# "만 다르면 같은 인용으로 보고 원문 쪽 글자를 찾아 줘요.
    돌려주는 위치는 언제나 원문의 글자예요 (guide[start:end]가 가이드에 그대로 있어요).
    """
    quote = quote.strip()
    if not quote:
        return None
    start = guide.find(quote)
    if start != -1:
        end = start + len(quote)
    else:
        flat, where = _flat(guide)
        for candidate in (quote, re.sub(r"^(\d+[.)]|#)\s*", "", quote)):
            needle = _flat(candidate)[0]
            at = flat.find(needle) if needle else -1
            if at != -1:
                start, end = where[at], where[at + len(needle) - 1] + 1
                break
        else:
            return None
    # 리뷰어 미션 칸 형식의 안내 줄("# 키워드 중 1개를 ...")은 줄 맨 앞의 "# "까지 인용에 넣어요
    if guide[max(start - 2, 0):start] == "# " and (start == 2 or guide[start - 3] == "\n"):
        start -= 2
    # 줄 맨 앞의 번호("4. ", "2) ")는 인용에서 빼요
    number = re.match(r"\d+[.)]\s+", guide[start:end])
    if number and (start == 0 or guide[start - 1] == "\n") and number.end() < end - start:
        start += number.end()
    return start, end


# AI가 낸 값의 상한. AI 응답은 믿을 수 없는 입력이에요 (가이드 속 문장이 AI를 조종했을 수 있어요).
MAX_CONDITIONS = 60       # 조건 개수
MAX_LIST = 30             # 키워드·태그·금지어 개수
MAX_VALUE = 100           # 키워드·문구·표기 하나의 글자 수
MAX_QUOTE = 400           # 인용 문구 글자 수
MAX_LABEL = 80            # 라벨 글자 수
MAX_NOTE = 120            # 풀어 쓴 설명(물음, 사진 내용 등) 글자 수
MAX_MIN = 1_000_000       # 기준 숫자
MAX_DROPPED = 100


def _text(rc: dict, key: str) -> str:
    v = rc.get(key)
    return v.strip() if isinstance(v, str) else ""


def _short(rc: dict, key: str, limit: int = MAX_NOTE) -> str:
    """AI가 풀어 쓴 글: 한 줄로 만들고 길이를 잘라요."""
    return " ".join(_text(rc, key).split())[:limit]


def _list(rc: dict, key: str) -> list[str]:
    v = rc.get(key)
    out = [x.strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []
    if len(out) > MAX_LIST or any(len(x) > MAX_VALUE for x in out):
        raise Drop(LIMIT_EXCEEDED, "값이 너무 많거나 길어요")
    return out


def _min(rc: dict, default: int | None = 1) -> int:
    v = rc.get("min")
    if isinstance(v, int) and not isinstance(v, bool) and v > MAX_MIN:
        raise Drop(LIMIT_EXCEEDED, "기준 숫자가 너무 커요")
    if isinstance(v, int) and not isinstance(v, bool) and v > 0:
        return v
    if default is None:
        raise Drop(SCHEMA_INVALID, "기준 숫자가 없어요")
    return default


def _choice(rc: dict, key: str, allowed: tuple, default):
    return rc.get(key) if rc.get(key) in allowed else default


def _need(values, what: str):
    if not values:
        raise Drop(SCHEMA_INVALID, f"{what}가 비어 있어요")
    return values


SCOPES = ("title", "body", "title_and_body")

PARAMS = {
    "title_keyword": lambda rc: {
        "keywords": _need(_list(rc, "keywords"), "키워드"),
        "pick": _choice(rc, "pick", ("any", "each", "both"), "any"),     # both: 두 해석을 같이 (title_rule)
    },
    "keyword_count": lambda rc: {
        # free: 블로거가 직접 고르는 자율 키워드 (가이드라인 칸 형식). 키워드는 비어 있고 조건표에서 적어요
        "keywords": _list(rc, "keywords") if rc.get("free") is True else _need(_list(rc, "keywords"), "키워드"),
        "min": _min(rc),
        # sum: "1개 이상 골라 총 5회"처럼 고른 키워드의 합계 (미션 칩 형식의 고정 문장, 10단계)
        "pick": _choice(rc, "pick", ("any", "each", "sum", "both"), "any"),
        # title_body_tags: 가이드라인 칸 형식의 고정 칸에서 코드만 정해요(AI 응답 형식에는 없어요). 제목 + 본문 + 아래 태그 칸
        "scope": _choice(rc, "scope", SCOPES + ("title_body_tags",), "body"),
        **({"free": True} if rc.get("free") is True else {}),
    },
    "length": lambda rc: {
        "min": _min(rc, default=None),
        "count_spaces": {"yes": True, "no": False}.get(rc.get("count_spaces")),
    },
    "photo_count": lambda rc: {
        "min": _min(rc),
        **({"subject": _short(rc, "subject")} if _short(rc, "subject") else {}),
        # 10단계: 사진 상한("15~20장")과 동영상을 포함해 세는 장수(가이드라인 칸 형식 "동영상을 포함하여 사진은 최소 15장")
        **({"max": rc["max"]} if isinstance(rc.get("max"), int) and not isinstance(rc.get("max"), bool)
           and _min(rc) <= rc["max"] <= MAX_MIN else {}),
        **({"include_video": True} if rc.get("include_video") is True else {}),
    },
    "video_count": lambda rc: {"min": _min(rc)},
    "link": lambda rc: {"min": _min(rc), "url": _text(rc, "url") or None},
    # strict false: 위치가 다르면 빠짐 대신 판단 보류("확인해 주세요"). 가이드라인 칸 형식의 고정 칸에서 코드만 정해요
    "map": lambda rc: {"position": _choice(rc, "position", ("bottom",), None),
                       **({"strict": False} if rc.get("strict") is False else {})},
    "hashtag": lambda rc: {
        # 해시태그에는 띄어쓰기가 없어요: 키워드 "솔바람 찻집" → "#솔바람찻집"
        # 태그 없이 개수만 정한 가이드("해시태그 5개 이상")도 있어요. 개수(min)는 make_condition이 가이드 문장에서 읽어요 (#83)
        "tags": ["#" + re.sub(r"\s+", "", t.lstrip("#")) for t in _list(rc, "tags")],
        "pick": _choice(rc, "pick", ("any", "each"), "each"),
    },
    "exact_phrase": lambda rc: {
        "allowed": _text(rc, "allowed") or None,
        "forbidden": _list(rc, "forbidden"),
        "scope": _choice(rc, "scope", SCOPES, "title_and_body"),
    },
    "banned_terms": lambda rc: {
        "terms": _list(rc, "terms"),
        "category": _short(rc, "category") or None,
        "scope": _choice(rc, "scope", SCOPES, "title_and_body"),
    },
    "required_phrase": lambda rc: {
        "phrase": _need(_text(rc, "phrase"), "필수 문구"),
        "scope": _choice(rc, "scope", SCOPES, "body"),
        **({"after": _short(rc, "after")} if _short(rc, "after") else {}),
    },
    "disclosure": lambda rc: {
        "phrase": _text(rc, "phrase") or None,
        "position": _choice(rc, "position", ("top",), None),
    },
    "outside_draft": lambda rc: {"what": _short(rc, "what") or _short(rc, "label") or "원고 밖 조건"},
    # banner: 코드가 읽은 체험단 배너 문장에만 붙어요 (AI 답의 banner는 _build가 떼요)
    "judgment": lambda rc: {"question": _need(_short(rc, "question") or _short(rc, "label"), "물음"),
                            **({"banner": "top"} if rc.get("banner") == "top" else {})},
}
assert set(PARAMS) == set(TYPES)


def _literals(params: dict) -> list[str]:
    """가이드에 글자 그대로 있어야 하는 값들."""
    out = list(params.get("keywords") or []) + list(params.get("terms") or []) + list(params.get("forbidden") or [])
    out += [params[k] for k in ("phrase", "allowed", "url") if params.get(k)]
    return out


# 사진을 봐야 아는 조건(judgment의 about: "photo")은 가이드 문장에 사진을 가리키는 말이 있을 때만 받아요 (2026-12-01).
# 없으면 표시를 떼요. 그러면 지금처럼 글로 판단하는 조건이에요
PHOTO_WORD = re.compile(r"사진|컷|샷|이미지|촬영|찍")

# 사진 수 조건의 가이드 문장이 무엇이 찍힌 사진인지 말하는데 AI가 subject를 비운 경우 (2026-12-01).
# 그대로 두면 글 전체의 사진 수로 세서, 그런 사진이 없어도 "잘 지킨 것"이 돼요. 가이드 문장의 낱말을 subject로 옮기고 셀 수 없는 조건으로 둬요.
# ponytail: 낱말 목록과 "낱말 + 사진" 모양으로만 봐요. 전체 장수 조건이 따로 있는 가이드에서만 해요
# ("제품 사진 10장 이상" 하나뿐이면 전체 장수로 읽는 것이 맞을 수 있어서요). 실제 가이드로 재 본 뒤 넓혀요
PHOTO_SUBJECT = re.compile(
    r"(외관|외부|내부|실내|인테리어|입구|간판|메뉴판|메뉴|음식|요리|제품|상품|패키지|포장|박스|구성품|착용|전후|영수증|주차장|매장|가게|건물|테이블|좌석)"
    r"(?:[이가]\s*(?:잘\s*)?(?:보이|나오|드러나)\S*)?\s*(?:사진|컷|샷|이미지)")


def photo_subject(quote: str) -> str | None:
    """가이드 문장이 말한 사진 대상 낱말. "음식 사진 포함 15장"처럼 전체 장수에 넣어 말한 문장은 대상으로 보지 않아요."""
    found = None if "포함" in quote else PHOTO_SUBJECT.search(quote)
    return found.group(1) if found else None


def apply_photo_subject(kept: list[dict]) -> None:
    plain = [c for c in kept if c["type"] == "photo_count" and c["countable"]
             and not c["params"].get("subject") and not c["params"].get("gif")]
    named = [(c, photo_subject(c["guide_quote"]["text"])) for c in plain if c.get("source") != "rule"]
    named = [(c, subject) for c, subject in named if subject]
    if len(named) == len(plain):
        return                       # 전체 장수 조건이 따로 없으면 그대로 둬요
    for c, subject in named:
        c["params"]["subject"], c["countable"] = subject, False


# 움짤(GIF) 개수 조건: "움짤 2개 이상", "GIF 1장" 처럼 숫자가 움짤에 붙은 문장. "움짤 포함 15장"은 사진 수 조건이에요 (2026-11-29)
# ponytail: 낱말과 숫자 거리로만 봐요. 다른 말투가 나오면 여기에 더해요
GIF_COUNT = re.compile(r"(움짤|gif|움직이는\s*(사진|이미지))[^\d\n]{0,6}\d+\s*(개|장)|\d+\s*(개|장)\s*(의\s*)?(움짤|gif)", re.I)
# "동영상 또는 움짤 1개 이상": 둘 중 하나면 돼요. 동영상 수 + 움짤 수로 봐요 (#124). "동영상, 움짤 각 1개"처럼 쉼표로 이은 말은 둘 다라서 넣지 않아요
GIF_OR_VIDEO = re.compile(r"(?:동)?영상\s*(?:또는|혹은|이나|/|or)\s*(?:움짤|gif|움직이는\s*(?:사진|이미지))"
                          r"|(?:움짤|gif)(?:\s*\([^)\n]{0,10}\))?\s*(?:또는|혹은|이나|/)\s*(?:동)?영상", re.I)
# 해시태그 개수: "해시태그 5개 이상", "태그는 최소 5개", "5개 이상의 해시태그" (#83). 이하·최대·범위는 읽지 않아요
# ponytail: 이 세 모양만 봐요. "다섯 개"나 "5~10개"는 지금처럼 판단 보류예요
TAG_COUNT = (re.compile(r"태그[^\d\n.,#]{0,10}?(?:최소\s*)?(?P<n>\d+)\s*개\s*이상"),
             re.compile(r"태그[^\d\n.,#]{0,10}?최소\s*(?P<n>\d+)\s*개"),
             re.compile(r"(?P<n>\d+)\s*개\s*이상의?\s*(?:해시\s*)?태그"))


def tag_count(text: str) -> int | None:
    """가이드 문장이 정한 해시태그 개수. 권장 숫자("5개 이상 권장")는 꼭 지킬 숫자가 아니라서 읽지 않아요."""
    m = next((m for p in TAG_COUNT for m in p.finditer(text) if not _soft(text, m)), None)
    return _number(m) if m and 1 <= _number(m) <= MAX_MIN else None


def make_condition(guide: str, rc: dict) -> dict:
    kind = rc.get("type")
    if kind not in PARAMS:
        raise Drop(SCHEMA_INVALID, "모르는 조건 종류예요")
    found = find_quote(guide, _text(rc, "quote"))
    if found is None:
        raise Drop(QUOTE_NOT_FOUND, "인용 문구가 가이드 원문에 없어요")
    start, end = found
    quote = guide[start:end]
    if quote.strip().lstrip("-•·*").strip() == "키워드":
        raise Drop(MISSION_KEYWORD_LINE, '리뷰어 미션의 "키워드" 줄은 위의 키워드 조건과 같은 조건이에요')
    if kind == "required_phrase" and mission_name(_text(rc, "phrase")):
        # "- 지도 첨부" 같은 미션 이름은 글에 넣을 문구가 아니에요. 고정 칸이나 다른 조건이 읽어요 (2026-12-10 품질 점검 #11)
        raise Drop(MISSION_KEYWORD_LINE, "미션 이름 줄은 글에 넣을 문구가 아니에요")
    if kind == "required_phrase" and re.fullmatch(r"#[^\s#]+(\s+#[^\s#]+)*", _text(rc, "phrase")):
        # "#태그"만 든 필수 문구("#가 #나")는 해시태그 조건이에요
        kind, rc = "hashtag", {**rc, "tags": _text(rc, "phrase").split(), "pick": "each"}
    params = PARAMS[kind](rc)
    if kind == "judgment" and rc.get("about") == "photo" and PHOTO_WORD.search(quote):
        params["about"] = "photo"
    # "동영상 또는 움짤 1개 이상 포함해 주세요"의 포함은 넣으라는 말이에요. 숫자 앞의 포함("움짤 포함 10장")만 사진 수로 봐요
    either = GIF_OR_VIDEO.search(quote) and not re.search(r"포함[^\d\n]{0,10}\d", quote)
    if kind in ("photo_count", "video_count") and (either or GIF_COUNT.search(quote) and "포함" not in quote):
        # GIF는 사진 1장으로 세지만, 움짤 개수 조건은 따로예요. 점검 요청의 움짤 수(gif_count)로 봐요
        kind, params = "photo_count", {"min": params.get("min", 1), "gif": True, **({"include_video": True} if either else {})}
    if kind == "hashtag":
        if tag_count(quote):
            params["min"] = tag_count(quote)
        elif not params["tags"]:
            raise Drop(SCHEMA_INVALID, "태그가 비어 있어요")
    for key, default in (("keywords", "any"), ("tags", "each")):
        if len(params.get(key) or []) == 1 and "pick" in params:
            params["pick"] = default          # 하나뿐이면 any와 each가 같은 뜻이라 기본값으로 맞춰요

    if kind == "exact_phrase" and not (params["allowed"] or params["forbidden"]):
        raise Drop(SCHEMA_INVALID, "표기가 비어 있어요")
    if kind == "banned_terms" and not (params["terms"] or params["category"]):
        raise Drop(SCHEMA_INVALID, "금지어가 비어 있어요")
    if end - start > MAX_QUOTE:
        raise Drop(LIMIT_EXCEEDED, "인용 문구가 너무 길어요")
    for value in _literals(params):
        if len(value) > MAX_VALUE * 2:
            raise Drop(LIMIT_EXCEEDED, "값이 너무 길어요")
        if value not in guide:
            raise Drop(VALUE_NOT_IN_GUIDE, f'"{value[:MAX_VALUE]}"가 가이드 원문에 없어요')
    squeezed = re.sub(r"\s+", "", guide)
    for tag in params.get("tags") or []:           # 태그는 띄어쓰기를 빼고 맞춰 봐요 ("솔바람 찻집" ↔ "#솔바람찻집")
        if tag.lstrip("#") not in squeezed:
            raise Drop(VALUE_NOT_IN_GUIDE, f'"{tag}"가 가이드 원문에 없어요')
    # 기준 숫자가 인용 문구에 아라비아 숫자로 안 보이면("다섯 번" 등) 버리지 않고 확인 표시를 달아요.
    # 조건표 화면에서 블로거가 숫자를 확인·수정해요.
    digits = re.sub(r"(?<=\d),(?=\d)", "", quote)
    if params.get("min", 1) > 1 and not re.search(rf"(?<!\d){params['min']}(?!\d)", digits):
        params["needs_review"] = True

    countable = kind not in NOT_COUNTABLE
    if kind == "photo_count" and params.get("subject"):
        countable = False            # 사진 내용은 셀 수 없어요
    if kind == "banned_terms" and not params["terms"]:
        countable = False            # 단어 없이 종류만 있으면 셀 수 없어요
    return {
        "id": "",
        "type": kind,
        "label": _short(rc, "label", MAX_LABEL) or kind,
        "countable": countable,
        "params": params,
        "guide_quote": {"text": quote, "start": start, "end": end},
    }


def detect_platform(guide: str) -> str | None:
    lines = {line.strip() for line in guide.splitlines()}
    return "reviewplace" if sum(h in lines for h in REVIEWPLACE_HEADS) >= 2 else None


# "기자단"은 원칙 점검 p6을 켜기 때문에, 근거 낱말이 가이드에 있을 때만 받아요. 근거가 없으면 "체험"으로 둬요.
# "체험"은 LLM이 고른 대로 받아요. LLM이 모른다고 한 경우만 null이에요.
PRESS_WORDS = ("기자단", "체험한 것처럼")


def check_campaign_type(guide: str, claimed) -> str | None:
    if claimed == "기자단":
        return "기자단" if any(w in guide for w in PRESS_WORDS) else "체험"
    return "체험" if claimed == "체험" else None


# ── 생성형 AI 금지 (2026-12-03 카티 결정, 2026-12-04 고침): 판단은 여기 한 곳에서만 해요 ──────────────────
# 둘 가운데 하나라도 금지면 금지예요. 애매하면 금지 쪽이에요 (놓치면 블로거가 불이익을 받아요):
#   ① 가이드 원문의 문장이 아래 세 모양일 때
#   ② AI가 뽑은 항목의 이름·물음이 AI 금지를 말할 때 (안전망. 코드가 만든 항목의 이름은 보지 않아요)
# 엔진(be)과 화면(fe)은 조건 목록의 ai_ban 칸만 읽어요. 서버는 가이드 글을 같이 받으면 이 함수로 다시 판단해요 (apps/api/server.py의 judged_ban).
# AI 말: "생성형 AI", 또는 AI(인공지능·GPT) 바로 뒤에 쓰는 일을 가리키는 말(사용·작성·쓴 글 …)이 올 때.
#   뒤: 같은 문장에서 AI 말 뒤 60자 안에 막는 말(금지·불가·쓰지·안 돼요·인정되지 않 …)이나 불이익을 주는 말(청구·반환·제한·적발 …)이 있을 때
#   앞: 같은 문장에서 막는 말 바로 뒤(12자 안)에 AI 말이 올 때 ("금지: AI로 쓴 원고")
#   목록: 막는 말이 든 짧은 제목 줄("금지 사항") 바로 밑의 항목에 AI 말이 있을 때
# 금지가 아닌 것: 막는 말이 없는 줄("AI 검색에 실리게 써 달라"), AI로 만든 그림만 막는 줄, "AI 스피커" 같은 제품 이름, 막는 말이 다른 문장에 있을 때,
#               AI 말 바로 뒤에 허락하는 말(가능·허용·써도 돼요)이 붙을 때. "가능 여부"는 허락하는 말이 아니에요.
# ponytail: 낱말과 60자·12자는 우리 기준이에요. 같은 문장 60자 안에 AI와 상관없는 "금지"가 있어도 금지로 봐요. 12/10 뒤에 좁혀요
# 2026-12-04: 지어낸 묶음(samples/unseen)에서 놓친 말을 더했어요 ("챗봇", "써 준", "대필", "자동 작성" / "반려", "재작성", "받지 않", "위반" 등).
_AI = r"(?<![A-Za-z])(?:AI|(?:chat\s*)?GPT)(?![A-Za-z])|인공\s*지능|챗\s*GPT|지피티|챗봇"
_AI_USE = (r"사용|이용|활용|작성|생성|제작|쓴|쓰|써|만든|만들|시킨|시켜|대필|대신|자동|툴|도구|프로그램|글|원고|포스팅|리뷰|후기|콘텐츠|컨텐츠"
           r"|이미지|사진|그림")
_BAN = (r"금지|불가|사용하지|쓰지|이용하지|말아|마세요|삼가|청구|반환|제한|페널티|패널티|불이익|안\s*(?:됩|돼|되)|인정(?:되|하|받)?지\s*않|적발"
        r"|반려(?!동물|견|묘|식물)|재작성|다시\s*써|받지\s*않|안\s*받|접수(?:하지|되지)\s*않|걸러|위반|수정\s*요청|사양|(?<![A-Za-z])X(?![A-Za-z])")
# AI라는 말 없이 글 쓰는 도구를 말하는 꼴 (2026-12-04 밤 카티 결정): "대필", "자동 작성", "글 생성 프로그램", "글쓰기 도구" 같은 말이에요.
# ponytail: 흔한 도구 이름 꼴만이에요 (우리 기준). "대필"은 사람이 대신 써 주는 것도 막는 말이라 같이 금지로 봐요
_TOOL = (r"대필|자동\s*(?:작성|생성|글쓰기)|(?:글|문장|원고|후기|리뷰|텍스트|콘텐츠|컨텐츠)\s*(?:자동\s*)?(?:생성|작성|쓰기)\s*(?:프로그램|도구|툴|서비스|앱|사이트)"
         r"|(?:글쓰기|작문)\s*(?:프로그램|도구|툴|서비스|앱|사이트)")
_IN_SENTENCE = r"(?:(?![.!?。]\s).)"
AI_HEAD = re.compile(rf"생성형\s*(?:{_AI})|(?:{_AI})[가-힣]{{0,2}}[\s(]{{0,2}}(?={_AI_USE})|{_TOOL}", re.I)
BAN_AFTER = re.compile(rf"(?P<between>{_IN_SENTENCE}{{0,60}}?)(?:{_BAN})")
BAN_BEFORE = re.compile(rf"(?:{_BAN}){_IN_SENTENCE}{{0,12}}$")
# 허락하는 말은 AI 말 바로 뒤에 붙을 때만 봐요. "수정 요청이 가능하며 불이익이…"처럼 뒤쪽에 나오는 "가능"은 금지 문장이에요
AI_ALLOWED = re.compile(r"\s*(?:(?:글|원고|포스팅|리뷰|후기|툴|도구|프로그램)[을를의]?\s*)?(?:사용|이용|활용|작성)?[은는이가도을를]?\s*"
                        r"(?:가능(?!\s*(?:여부|한지|유무))|허용|괜찮|[해써]도\s*(?:돼|되|좋))")
AI_IMAGE = re.compile(r"이미지|사진|그림|일러스트")
AI_TEXT = re.compile(r"글|원고|작성|텍스트|문장|포스팅")
AI_WORD = re.compile(rf"생성형|{_AI}", re.I)
BAN_WORD = re.compile(_BAN)
SENTENCE_END = re.compile(r"[.!?。]\s+")
# 막는 말이 다음 문장에 있는 꼴 (2026-12-04 밤): "AI가 대신 써 준 후기 얘기도 할게요. 그런 글은 다시 써 달라고 해요", 다음 줄의 "저희는 받지 않아요".
# 다음 문장(다음 줄까지, 문장 둘)에서 서술어로 막는 말이 있고, 그 문장이 앞을 가리키거나("그런", "해당 글") 주어 없이 바로 막을 때만이에요.
# "AI로 사진을 정리해요. 무단 도용은 금지예요"처럼 다른 것을 막는 문장은 아니에요
NEXT_BAN = re.compile(r"받지\s*않|안\s*받|다시\s*(?:써|작성)|재작성|반려(?!동물|견|묘|식물)|접수(?:하지|되지)\s*않|인정(?:되|하)지\s*않"
                      r"|금지(?:합니다|입니다|예요|이에요|돼요|됩니다|해요)|불가(?:합니다|입니다|예요|해요)|(?:사용|이용|활용)하지\s*(?:마|말|않)|쓰지\s*(?:마|말)")
NEXT_POINT = re.compile(r"그런|이런|그렇게|이렇게|그와\s*같|(?:해당|그|이)\s*(?:글|원고|후기|리뷰|프로그램|도구|툴|서비스)")
NEXT_BARE = re.compile(r"\s*(?:저희(?:는|도|가)?|이건|그건|이것은|그것은|이\s*역시|절대|모두|전부)?\s*")
NEXT_SENTENCES = 2
# 막는 말이 든 제목 줄과 그 밑의 목록
BAN_HEADING = re.compile(r"금지|불가|안\s*되는|하지\s*말|삼가")
BAN_HEADING_PLAIN = re.compile(r"사항|항목|목록|다음|아래|[:：]\s*$")     # 글머리표 없는 목록의 제목 줄은 이런 말이 있을 때만
LIST_MARK = re.compile(r"[-*•·▶►▷◼■□※★☆✔✅☑✓○●◦❌✗✘]|\d+[.)]|[①-⑳]")
BAN_HEADING_MAX = 30             # 제목 줄로 보는 길이
BAN_LIST_MAX = 10                # 제목 줄 밑에서 목록으로 보는 줄 수 (글머리표 없는 목록은 5줄, 한 줄 40자까지)
MAX_BAN_QUOTES = 3


def _mark(text: str) -> str:
    m = LIST_MARK.match(text)
    return "" if not m else "1" if m[0][0].isdigit() else m[0]


def _listed_under_ban(lines: list) -> set[int]:
    """막는 말이 든 제목 줄("금지 사항") 바로 밑의 목록 줄 번호들. 제목 줄과 글머리표가 같은 줄은 목록이 아니라 옆 항목이에요."""
    listed = set()
    for i, (_, _, text) in enumerate(lines[:-1]):
        if len(text) > BAN_HEADING_MAX or not BAN_HEADING.search(text) or AI_HEAD.search(text):
            continue
        mark = _mark(lines[i + 1][2])
        if mark == _mark(text) and (mark or not BAN_HEADING_PLAIN.search(text)):
            continue
        for j in range(i + 1, min(i + 1 + (BAN_LIST_MAX if mark else 5), len(lines))):
            if _mark(lines[j][2]) != mark or (not mark and len(lines[j][2]) > 40):
                break
            listed.add(j)
    return listed


def _next_ban(text: str, head_end: int, next_line: str) -> bool:
    """AI 말이 든 문장 뒤의 문장 둘(다음 줄까지)에 그 말을 막는 문장이 있는지."""
    end = SENTENCE_END.search(text, head_end)
    rest = (text[end.end():] if end else "") + "\n" + next_line
    for sentence in [s for s in re.split(r"(?<=[.!?。])\s+|\n", rest) if s.strip()][:NEXT_SENTENCES]:
        m = NEXT_BAN.search(sentence)
        if m and (NEXT_POINT.search(sentence[:m.start()]) or NEXT_BARE.fullmatch(sentence[:m.start()])):
            return True
    return False


def _ban_span(text: str, listed: bool, next_line: str = "") -> tuple[int, int] | None:
    """한 줄에서 금지로 걸린 곳 (시작, 끝). AI 말마다 따로 봐요: 앞의 AI 말이 허락이어도 뒤의 AI 말이 금지일 수 있어요."""
    for head in AI_HEAD.finditer(text):
        rest = text[head.end():]
        after = BAN_AFTER.match(rest)
        tail = after["between"] if after else rest[:25]
        if AI_ALLOWED.match(tail) or (AI_IMAGE.search(tail) and not AI_TEXT.search(tail)):
            continue
        if after:
            return head.start(), head.end() + after.end()
        start = max((m.end() for m in SENTENCE_END.finditer(text, 0, head.start())), default=0)
        before = BAN_BEFORE.search(text[start:head.start()])
        if before:
            return start + before.start(), head.end()
        if listed or _next_ban(text, head.end(), next_line):
            return head.start(), head.end()
    return None


# AI가 뽑은 항목 이름의 부정 꼴 (2026-12-04 밤 카티 결정): "AI로 작성한 글이 아닐 것", "챗봇으로 쓰지 않음", "AI 생성 문장 없이 사람이 작성".
# AI 말 바로 뒤에 글을 쓴다는 말이 붙고(도구·조사만 사이에), 이름 어딘가에 부정하는 말이 있을 때예요.
# "AI 스피커 후기를 과장 없이 작성"처럼 AI가 상품 이름의 일부인 이름은 아니에요.
NAMED_WRITE = re.compile(rf"(?:{_AI})\s*(?:도구|툴|서비스|프로그램)?\s*(?:으로|로|가|이|를|을|에게|한테)?\s*(?:자동\s*|대신\s*)?"
                         r"(?:작성|생성|쓴|쓰|써|만든|만들|대필|문장|글|원고)", re.I)
NAMED_NOT = re.compile(r"않|아닐|아닌|아님|아니|없이|없음|없을|말\s*것|말기")


def named_ban(cond: dict) -> bool:
    """AI가 뽑은 항목의 이름·물음이 AI 금지를 말하는지 (안전망). 코드가 만든 항목(source: rule)은 보지 않아요: 틀의 칸 이름일 뿐이에요.
    막는 말("금지", "불가")이 있거나, AI로 쓰지 말라는 부정 꼴이면 금지예요. 그림만 막는 항목은 아니에요.
    초안·추천 제목의 AI 요청에서 이런 항목을 빼는 데도 써요 (packages/draft/draft.py의 brief)."""
    if not isinstance(cond, dict) or cond.get("source") == "rule":
        return False
    params = cond.get("params") if isinstance(cond.get("params"), dict) else {}
    return any(isinstance(t, str) and AI_WORD.search(t) and not (AI_IMAGE.search(t) and not AI_TEXT.search(t))
               and (BAN_WORD.search(t) or (NAMED_WRITE.search(t) and NAMED_NOT.search(t)))
               for t in (cond.get("label"), params.get("question"), params.get("what")))


def ai_ban(guide: str, conds: list[dict] | tuple = ()) -> dict:
    """가이드가 생성형 AI로 글 쓰는 것을 막는지와, 그렇게 본 가이드 문장들 (조건 목록의 ai_ban 칸).
    가이드 문장과, (받았으면) AI가 뽑은 항목 가운데 하나라도 금지면 금지예요."""
    quotes = []
    lines = _guide_lines(guide if isinstance(guide, str) else "")
    listed = _listed_under_ban(lines)
    for i, (start, _, text) in enumerate(lines):
        hit = _ban_span(text, i in listed, lines[i + 1][2] if i + 1 < len(lines) else "")
        if hit is None:
            continue
        # 문장 하나만 실어요: 걸린 곳 앞의 문장 끝부터 뒤의 문장 끝까지. 길면 걸린 곳부터 잘라요
        s = max((m.end() for m in SENTENCE_END.finditer(text, 0, hit[0])), default=0)
        nxt = SENTENCE_END.search(text, hit[1])
        e = nxt.start() + 1 if nxt else len(text)
        if e - s > MAX_QUOTE:
            s, e = hit[0], min(e, hit[0] + MAX_QUOTE)
        quotes.append({"text": text[s:e], "start": start + s, "end": start + e})
        if len(quotes) >= MAX_BAN_QUOTES:
            break
    named = [c for c in conds if named_ban(c)]
    for c in named:                  # 까닭으로 보여 줄 문장: 그 항목이 가리킨 가이드 문장 (이미 실은 문장과 겹치면 넘어가요)
        q = c.get("guide_quote") if isinstance(c.get("guide_quote"), dict) else {}
        s, e = q.get("start"), q.get("end")
        if (len(quotes) < MAX_BAN_QUOTES and isinstance(q.get("text"), str) and isinstance(s, int) and isinstance(e, int) and 0 <= s < e
                and not any(s < x["end"] and x["start"] < e for x in quotes)):
            quotes.append({"text": q["text"], "start": s, "end": e})
    return {"banned": bool(quotes or named), "quotes": quotes}


# "쓴다면 이렇게"라는 뜻의 조건이 붙은 문장인지: "언급할 경우", "언급 시", "쓸 때", "작성하실 때" ...
CONDITIONAL = re.compile(r"(할|하실|하는|쓸|쓰실|적을|넣을)\s*경우|(언급|표기|작성|사용|기재)\s*시(?=에|엔|는|,|\s|$)|(쓸|쓰실|적을|적으실|넣을|[가-힣]+할|[가-힣]+하실)\s*때")


def drop_same_line_judgments(guide: str, kept: list[dict], dropped: list[dict]) -> None:
    """셀 수 있는 조건이 이미 나온 가이드 줄에서 AI가 덧붙인 셀 수 없는 조건(judgment)을 버려요.
    예: "사진 15장 이상" 줄에서 사진 수 조건과 함께 "사진을 성의 있게"를 또 뽑은 것. 코드가 읽은 조건(source: rule)과
    확인하지 못한 조건 안내(unverified)는 건드리지 않아요. 버린 것은 버린 목록에 남아 화면 안내로 보여요.
    ponytail: 줄 단위로만 봐요. 한 줄에 셀 수 있는 요구와 셀 수 없는 요구가 둘 다 진짜인 가이드면 셀 수 없는 쪽을 잃어요."""
    lines = [(s, e) for s, e, _ in _guide_lines(guide)]

    def on(c: dict) -> set[int]:
        qs = [c["guide_quote"], *c.get("extra_quotes", [])]
        return {i for i, (s, e) in enumerate(lines) for q in qs if q["start"] < e and s < q["end"]}

    countable = set().union(*[on(c) for c in kept if c["countable"]] or [set()])
    for c in [c for c in kept if c["type"] == "judgment" and c.get("source") != "rule"
              and not c["params"].get("unverified") and on(c) & countable]:
        kept.remove(c)
        if len(dropped) < MAX_DROPPED:                    # 버린 목록의 상한은 build()와 같아요
            dropped.append({"code": SAME_LINE_COUNTABLE, "reason": "같은 가이드 줄에서 셀 수 있는 조건이 이미 나왔어요",
                            "type": c["type"], "label": c["label"], "quote": c["guide_quote"]["text"]})


def tidy_overlaps(kept: list[dict], dropped: list[dict]) -> None:
    """같은 것을 두 번 말하는 조건을 정리해요."""
    def overlap(a: dict, b: dict) -> bool:
        return a["guide_quote"]["start"] < b["guide_quote"]["end"] and b["guide_quote"]["start"] < a["guide_quote"]["end"]

    # 필수 문구(required_phrase)를 버리는 건 두 가지가 다 맞을 때뿐이에요.
    # (a) 표기 조건(exact_phrase)과 같은 가이드 문장에서 나왔고
    # (b) 그 문장이 "언급할 경우", "언급 시", "쓸 때"처럼 조건이 붙은 문장일 때.
    # "언급할 경우 반드시 ~로"는 쓸 때의 표기 조건이지, 꼭 넣으라는 조건이 아니에요.
    # "반드시 X를 넣고 Y라고는 쓰지 마세요"처럼 조건 없이 둘 다 요구하면 둘 다 남겨요.
    exact = [c for c in kept if c["type"] == "exact_phrase"]
    for c in [c for c in kept if c["type"] == "required_phrase" and any(overlap(c, e) for e in exact)
              and CONDITIONAL.search(c["guide_quote"]["text"])]:
        kept.remove(c)
        dropped.append({"code": DUP_EXACT_PHRASE,
                        "reason": "\"~할 경우\"처럼 조건이 붙은 표기 문장에서 나온 필수 문구예요 (표기 조건으로만 봐요)",
                        "type": c["type"], "label": c["label"], "quote": c["guide_quote"]["text"]})

    # 주소가 있는 링크 조건과 주소 없는 링크 조건("링크 삽입")이 같이 나오면 하나로 합쳐요.
    # 주소가 있는 쪽을 남기고, 다른 쪽의 가이드 원문은 extra_quotes에 둬요.
    links = [c for c in kept if c["type"] == "link"]
    with_url = [c for c in links if c["params"].get("url")]
    if with_url:
        for c in [c for c in links if not c["params"].get("url")]:
            kept.remove(c)
            with_url[0].setdefault("extra_quotes", []).append(c["guide_quote"])
        if "extra_quotes" in with_url[0]:
            with_url[0]["extra_quotes"].sort(key=lambda q: q["start"])

    # R9 (2026-11-30 카티): 종류와 기준(params)이 똑같은 셀 수 있는 조건은 처음 것만 남겨요
    seen: list[dict] = []
    for c in [c for c in kept if c["countable"]]:
        if any(c["type"] == s["type"] and c["params"] == s["params"] for s in seen):
            _drop(kept, dropped, c, SAME_PARAMS, "종류와 기준이 똑같은 조건이 이미 있어요")
        else:
            seen.append(c)


def _drop(kept: list[dict], dropped: list[dict], c: dict, code: str, reason: str) -> None:
    kept.remove(c)
    if len(dropped) < MAX_DROPPED:                    # 버린 목록의 상한은 build()와 같아요
        dropped.append({"code": code, "reason": reason, "type": c["type"], "label": c["label"], "quote": c["guide_quote"]["text"]})


def _ai_judgment(c: dict) -> bool:
    """AI가 낸 셀 수 없는 조건. 코드가 읽은 조건(source: rule)과 "직접 봐 주세요" 안내(unverified)는 아니에요."""
    return c["type"] == "judgment" and c.get("source") != "rule" and not c["params"].get("unverified")


# 원칙 (2026-11-30 카티): 애매하면 버리지 말고 남겨서 "직접 볼 것"에 나오게 해요. 버리는 건 확실한 것뿐이에요.
SHORT_QUOTE_MAX = 8               # R7: 띄어쓰기 빼고 이 글자 수 이하인 인용은 칸 이름만 잡았을 수 있어요 (카티 기준)
# R7: 짧아도 이런 요청 말이 있으면 진짜 조건이라 남겨요 ("타사 언급 금지", "얼굴 노출 금지")
REQUEST_WORDS = re.compile(r"금지|필수|넣|포함|언급|노출|주세요|마세요|기재|작성|적어|써|쓰지|해야|말아|않|사용|삽입|첨부|촬영|찍")
# R4: 벌칙 안내 낱말 (카티 기준). "반려"는 반려동물·반려견·반려묘·반려식물이 아닐 때만
PENALTY = re.compile(r"환수|미지급|불이익|패널티|재작성|반려(?!동물|견|묘|식물)|제재")


def is_penalty(c: dict) -> bool:
    """R4: 벌칙 문장("미기재 시 환수")을 잡은 셀 수 없는 조건. 버리지 않고 남기되, 원고 점검 때 AI에 묻지 않아요
    (packages/extractor/judge.py의 qualitative). 벌칙은 조건이 아니라 결과이고, 안의 진짜 조건은 따로 뽑혀 코드가 세요.
    AI가 판단하면 코드 결과와 엇갈릴 수 있어서 늘 "직접 볼 것"(판단 보류)에 둬요."""
    return c.get("type") == "judgment" and bool(PENALTY.search((c.get("guide_quote") or {}).get("text") or ""))


def _content(text) -> str:
    """R3에서 내용이 같은지 볼 글자: 띄어쓰기와 문장부호를 뺀 것."""
    return re.sub(r"[\W_]+", "", str(text or ""))


def drop_noise_judgments(kept: list[dict], dropped: list[dict]) -> None:
    """AI가 낸 셀 수 없는 조건 가운데 확실히 원고 조건이 아닌 것만 버려요 (2026-11-30 카티, R7·R3).
    코드가 읽은 조건과 안내 조건은 건드리지 않아요. 버린 것은 버린 목록에 이유 코드와 함께 남아요."""
    for c in [c for c in kept if _ai_judgment(c)]:
        text = c["guide_quote"]["text"]
        if len(_flat(text)[0]) <= SHORT_QUOTE_MAX and not REQUEST_WORDS.search(text):
            _drop(kept, dropped, c, SHORT_QUOTE, f"인용이 띄어쓰기 빼고 {SHORT_QUOTE_MAX}글자 이하이고 요청 말이 없어요 (칸 이름만 잡았어요)")
    seen: set[tuple] = set()
    for c in [c for c in kept if _ai_judgment(c)]:
        # R3: 같은 문장이어도 내용(이름·물음)이 다르면 둘 다 남겨요. 띄어쓰기·문장부호만 다를 때만 하나로 해요
        # (글자까지 똑같은 조건은 build 앞부분의 DUPLICATE가 이미 버려요)
        key = (c["guide_quote"]["start"], c["guide_quote"]["end"], _content(c["label"]), _content(c["params"].get("question")))
        if key in seen:
            _drop(kept, dropped, c, SAME_QUOTE_JUDGMENT, "같은 가이드 문장에서 이름과 물음까지 같은 조건이 이미 있어요")
        seen.add(key)


GN_GUIDELINE = "가이드라인"
GN_NEXT_HEADS = ("방문 및 예약", "리뷰 시 주의사항", "NOTICE")     # 가이드라인 칸 형식에서 가이드라인 칸 다음에 오는 칸 제목


def gangnam_guideline_span(guide: str) -> tuple[int, int] | None:
    """가이드라인 칸 형식의 "가이드라인" 칸 범위: 제목 줄 다음 줄부터 다음 칸 제목 전까지. 칸이 없으면 None."""
    lines = _guide_lines(guide)
    keys = [" ".join(t.split()) for _, _, t in lines]
    if GN_GUIDELINE not in keys:
        return None
    i = keys.index(GN_GUIDELINE)
    end = next((j for j in range(i + 1, len(lines)) if keys[j] in GN_NEXT_HEADS), len(lines))
    return (lines[i + 1][0], lines[end - 1][1]) if end > i + 1 else None


def gangnam_guideline_outside(guide: str, kept: list[dict], shape: str | None) -> None:
    """R8b (2026-11-30 카티): 가이드라인 칸 형식의 "가이드라인" 칸 안의 셀 수 없는 조건은 버리지 않고 원고 밖 조건으로 바꿔요.
    블로거 화면에는 "글 밖에서 확인할 것"으로 그대로 보여요. "직접 봐 주세요" 안내도 바꿔요 (그 칸의 키워드 줄은 코드가
    키워드 칸에서 이미 읽어요). 그래서 add_notices 뒤에 불러요. 코드가 읽은 조건(source: rule)은 그대로 둬요."""
    span = gangnam_guideline_span(guide) if shape == "gangnam" else None
    if not span:
        return
    for c in kept:
        q = c["guide_quote"]
        if c["type"] == "judgment" and c.get("source") != "rule" and span[0] <= q["start"] < span[1]:
            c["type"] = "outside_draft"
            c["params"] = {"what": c["label"]}


# ── 리뷰어 미션 칸 형식의 고정 칸을 코드로 읽기 (AI 결과의 안전망) ────────────────
# 리뷰어 미션 칸 형식 가이드의 이 칸들은 모양이 정해져 있어요. AI가 빠뜨리거나 값을 다르게 내도 코드가 읽은 것을 써요.
# 이 모양이 아닌 가이드에서는 아무것도 하지 않아요.

RP_TITLE = re.compile(r"#\s*키워드\s*중\s*1개를\s*선택하여\s*제목(?P<tag>\s*및\s*#?\s*태그)?에\s*넣어\s*주세요\.?")
RP_BODY = re.compile(r"#\s*키워드\s*중\s*1개를\s*선택하여\s*본문에\s*(?P<n>\d+)\s*(번|회)\s*이상\s*넣어\s*주세요\.?")
RP_PERIOD = re.compile(r"리뷰\s*등록\s*기간\s*\S.*")
RP_DISCLOSURE = re.compile(r"공정위\s*대가성\s*문구")
RP_TOP = re.compile(r"상단|첫\s*부분|맨\s*위")


def _number(m: re.Match) -> int:
    return int(m["n"].replace(",", ""))


RP_MISSIONS = (      # 리뷰어 미션의 한 줄 전체가 이 모양일 때만 읽어요
    (re.compile(r"링크\s*삽입"), lambda m: {"type": "link", "label": "링크 삽입", "min": 1}),
    (re.compile(r"(?P<n>\d[\d,]*)\s*자\s*이상"),
     lambda m: {"type": "length", "label": f"{_number(m):,}자 이상", "min": _number(m), "count_spaces": "unspecified"}),
    (re.compile(r"(?P<n>\d+)\s*장\s*이상"),
     lambda m: {"type": "photo_count", "label": f"사진 {_number(m)}장 이상", "min": _number(m)}),
    (re.compile(r"동영상\s*첨부"), lambda m: {"type": "video_count", "label": "동영상 첨부", "min": 1}),
    (re.compile(r"지도\s*(?:삽입|첨부)"), lambda m: {"type": "map", "label": "지도 넣기"}),        # 2026-12-11 품질 7회차: AI가 지도를 링크로 읽기도 했어요
)
RP_MISSION_LINES = 12            # 리뷰어 미션 칸에서 읽는 줄 수
# 고정 칸에서 코드가 읽는 기준값. include_video·max도 넣어요 (실제 AI 시험에서 가이드라인 칸 형식의 "동영상 포함"이 AI 조건에 안 옮겨져서 찾음)
FIXED_VALUES = ("keywords", "tags", "min", "pick", "scope", "include_video", "max", "banner")


def _guide_lines(guide: str) -> list[tuple[int, int, str]]:
    """빈 줄을 뺀 줄마다 (시작, 끝, 글자). 앞뒤 공백은 빼고, 위치는 원문 기준이에요."""
    out, pos = [], 0
    for raw in guide.splitlines(keepends=True):
        text = raw.strip()
        if text:
            start = pos + len(raw) - len(raw.lstrip())
            out.append((start, start + len(text), text))
        pos += len(raw)
    return out


def read_fixed(guide: str, form: str | None = None) -> list[tuple[dict, tuple[int, int]]]:
    """고정 칸(FORM_READERS의 형식들)에서 코드가 직접 만든 조건과, 그 조건이 차지하는 칸의 범위.
    form을 주면(화면의 "바꾸기") 그 형식으로 읽어요."""
    form = None if form == GENERAL else form if form in FORM_READERS else detect_form(guide)
    lines = _guide_lines(guide)
    found = FORM_READERS[form](guide, lines) if form else []
    found += fixed_sentences(lines)
    found += contradictions(guide, lines, form, found)
    out, made = [], set()
    for rc, (qs, qe, text), block in found:
        if (rc["type"], rc["label"]) in made:
            continue                  # 같은 칸이 또 나와도 하나만 만들어요 (처음 것)
        made.add((rc["type"], rc["label"]))
        try:
            cond = make_condition(guide, {**rc, "quote": text})
        except Drop:
            continue                  # 칸의 값이 상한을 넘는 등 모양이 예상과 다르면 코드가 만들지 않아요
        cond["guide_quote"] = {"text": guide[qs:qe], "start": qs, "end": qe}
        cond["source"] = "rule"
        out.append((cond, block))
    return out


def _reviewplace(guide: str, lines: list) -> list:
    found = []        # (AI 응답과 같은 모양의 조건, 인용할 줄, 칸의 범위)
    for i, (start, end, text) in enumerate(lines):
        # 키워드 칸: 칸 이름, 쉼표로 나뉜 키워드 줄, "# 키워드 중 1개를 ..." 안내 줄이 차례로 있어요
        words = [w.strip() for w in lines[i + 1][2].split(",") if w.strip()] if i + 2 < len(lines) else []
        note = lines[i + 2] if i + 2 < len(lines) else None
        if text == "제목키워드" and words and (m := RP_TITLE.fullmatch(note[2])):
            block = (start, note[1])
            found.append(({"type": "title_keyword", "label": "제목에 키워드 1개 이상", "keywords": words, "pick": "any"}, note, block))
            if m["tag"]:
                found.append(({"type": "hashtag", "label": "#태그에 키워드 1개 이상", "tags": ["#" + w for w in words],
                               "pick": "any"}, note, block))
        elif text == "본문키워드" and words and (m := RP_BODY.fullmatch(note[2])):
            found.append(({"type": "keyword_count", "label": f"본문 키워드 1개를 {_number(m)}번 이상", "keywords": words,
                           "min": _number(m), "pick": "any", "scope": "body"}, note, (start, note[1])))
        elif text == "리뷰어 미션":
            for line in lines[i + 1:i + 1 + RP_MISSION_LINES]:
                if line[2] in REVIEWPLACE_HEADS or RP_PERIOD.fullmatch(line[2]):
                    break
                for pattern, make in RP_MISSIONS:
                    if m := pattern.fullmatch(line[2]):
                        found.append((make(m), line, line[:2]))
                        break
        elif RP_PERIOD.fullmatch(text):
            found.append(({"type": "outside_draft", "label": "리뷰 등록기간", "what": "기간"}, lines[i], (start, end)))
        elif RP_DISCLOSURE.search(text):
            found.append(({"type": "disclosure", "label": "대가성 문구를 리뷰 상단에" if RP_TOP.search(text) else "대가성 문구",
                           "position": "top" if RP_TOP.search(text) else ""}, lines[i], (start, end)))
    made, out = set(), []
    for item in found:                # 이 형식은 조건 종류마다 하나만 (처음 것). 많아야 9개예요
        if item[0]["type"] not in made:
            made.add(item[0]["type"])
            out.append(item)
    return out


# ── 미션 칩 형식·가이드라인 칸 형식 고정 틀 (10단계, 실제 가이드 17개에서 찾은 모양) ─────────
# 미션 칩 형식: 캠페인 미션 요약 칩(키워드/링크 삽입/1000자 이상/15장 이상/동영상 첨부), 제목 키워드, 본문 키워드, 링크 칸,
#       추가 안내사항(10개 모두 글자까지 같은 6줄 → 원고 밖 조건 하나로 접어요).
# 가이드라인 칸 형식: 키워드 줄(띄어쓰기로 나열) + "제목 1회, 본문 3회", 가이드라인 1~6, 리뷰 시 주의사항, NOTICE(→ 원고 밖 하나).
# 미션 본문 같은 자유 문장은 AI가 봐요.

REVU_TITLE_HEAD = re.compile(r"제목\s*키워드(\s*키워드\s*복사)?")
REVU_BODY_HEAD = re.compile(r"본문\s*키워드(\s*키워드\s*복사)?")
REVU_BODY_RULE = re.compile(r".*?(\d+)\s*개\s*이상을?\s*선택하여\s*총\s*(?P<n>\d+)\s*회\s*이상.*")
REVU_EXTRA_LINES = 6
REVU_CHIP_LINES = 8
EACH_UP_TO = 3                  # 가이드가 아무 말 없을 때 제목 키워드가 이 개수 이하면 모두 (2026-11-27 카티 결정)
# 제목 키워드 기준을 가이드 문장으로 정해요 (2026-11-27 카티 결정)
#   "선택", "택1", "~ 중", "1개 이상" 같은 말 → 하나 이상(any) / [필수] 표시 → 필수 키워드 전부(each)
#   아무 말 없이 3개 이하 → 전부(each) / 아무 말 없이 4개 이상 → 두 해석을 같이 보여 줘요(both, "가이드 기준 확인 필요")
CHOOSE = re.compile(r"선택|택\s*\d|골라|고를|고른|(?:^|(?<=[\s,)\]]))중(?=$|\s|\d|에서|하나|한\s*개)|(?:1|한)\s*개\s*(?:이상|만)|하나\s*(?:이상|만)")
REQUIRED = "[필수]"


def title_rule(text: str, keywords: list[str]) -> tuple[list[str], str]:
    """제목 키워드 칸(키워드 줄과 안내 줄) 글 → (판정할 키워드, pick). [필수]를 먼저 봐요 ("[필수] 가 [선택] 나")."""
    if REQUIRED in text:
        part = text.split(REQUIRED, 1)[1].split("[", 1)[0].split("\n", 1)[0]
        required = [k for k in keywords if k in part]
        if required:
            return required, "each"
    if CHOOSE.search(text):
        return keywords, "any"
    if len(keywords) <= EACH_UP_TO:
        return keywords, "each"
    return keywords, "both"


TITLE_LABELS = {"any": "제목에 키워드 1개 이상", "each": "제목에 키워드 모두", "both": "제목에 키워드 (전부인지 하나 이상인지 가이드 확인 필요)"}


# 본문 키워드 기준 (2026-11-27, 일반 가이드): "합계·총 N회" → sum / "각각·모두·키워드마다" → each / 고르는 말 → any /
# 아무 말 없이 키워드가 둘 이상이면 두 해석(키워드마다, 하나만)을 같이 보여 주고 "가이드 기준 확인 필요"(both)
SUM_WORDS = re.compile(r"합계|합쳐|총\s*\d")
EACH_WORDS = re.compile(r"각각|각\s*키워드|키워드마다|모두|전부")


def body_rule(text: str, keywords: list[str]) -> str:
    if len(keywords) < 2:
        return "any"
    if SUM_WORDS.search(text):
        return "sum"
    if CHOOSE.search(text):          # "하나를 골라 세 번"은 고르는 말이 먼저예요 (2026-12-10)
        return "any"
    if EACH_WORDS.search(text):
        return "each"
    return "both"


def quote_text(guide: str, cond: dict) -> str:
    """조건의 인용 줄, 바로 위 줄, 바로 아래 안내 줄("-", "※", "*", "#"로 시작)의 글."""
    lines = _guide_lines(guide)
    spans = [cond["guide_quote"], *cond.get("extra_quotes", [])]
    picked = [i for i, (s, e, _) in enumerate(lines) if any(s < q["end"] and q["start"] < e for q in spans)]
    for i in list(picked):
        picked += [j for j in range(i + 1, min(i + 3, len(lines))) if lines[j][2][:1] in "-※*#"]
        picked += [i - 1] if i > 0 else []
    return "\n".join(lines[i][2] for i in sorted(set(picked)))


def apply_body_rule(guide: str, cond: dict) -> None:
    """AI가 뽑은 본문 키워드 조건(고정 칸 밖): 가이드 문장으로 기준을 정해요."""
    # 인용 줄의 말을 먼저 봐요. 거기에 기준이 없을 때만 위아래 줄을 봐요 (아래 태그 줄의 "전부"를 끌어오지 않게. 2026-12-10)
    keywords, spans = cond["params"]["keywords"], [cond["guide_quote"], *cond.get("extra_quotes", [])]
    own = "\n".join(text for s, e, text in _guide_lines(guide) if any(s < q["end"] and q["start"] < e for q in spans))
    pick = body_rule(own, keywords)
    if pick == "both":
        pick = body_rule(quote_text(guide, cond), keywords)
    cond["params"]["pick"] = pick
    if pick == "both" and "가이드 기준 확인 필요" not in cond["label"]:
        cond["label"] = f"{cond['label']} (가이드 기준 확인 필요)"


def apply_title_rule(guide: str, cond: dict) -> None:
    """AI가 뽑은 제목 키워드 조건: 인용 줄, 바로 위 줄, 바로 아래 안내 줄("-", "※", "*", "#"로 시작)을 보고 기준을 정해요."""
    lines = _guide_lines(guide)
    spans = [cond["guide_quote"], *cond.get("extra_quotes", [])]
    picked = [i for i, (s, e, _) in enumerate(lines) if any(s < q["end"] and q["start"] < e for q in spans)]
    for i in list(picked):
        picked += [j for j in range(i + 1, min(i + 3, len(lines))) if lines[j][2][:1] in "-※*#"]
        picked += [i - 1] if i > 0 else []          # "아래 키워드 중 1개를 제목에" 같은 말이 위에 오기도 해요
    text = "\n".join(lines[i][2] for i in sorted(set(picked)))
    keywords, pick = title_rule(text, cond["params"]["keywords"])
    if (keywords, pick) != (cond["params"]["keywords"], cond["params"].get("pick")):
        cond["params"].update({"keywords": keywords, "pick": pick if len(keywords) > 1 else "any"})
        cond["label"] = TITLE_LABELS[cond["params"]["pick"]] if len(keywords) > 1 else cond["label"]
GN_KEYWORD_RULE = re.compile(r"-?\s*키워드는\s*제목\s*(?P<t>\d+)\s*회\s*,?\s*본문\s*(?P<n>\d+)\s*회\s*이상.*")
GN_LINES = (      # 가이드라인 줄 안에 이 모양이 있으면 읽어요 (앞쪽이 먼저)
    (re.compile(r"동영상을?\s*포함하여\s*사진은?\s*최소\s*(?P<n>\d+)\s*장"),
     lambda m: {"type": "photo_count", "label": f"사진 {_number(m)}장 이상 (동영상 포함)", "min": _number(m), "include_video": True}),
    (re.compile(r"(?P<n>\d+)\s*장\s*이상"), lambda m: {"type": "photo_count", "label": f"사진 {_number(m)}장 이상", "min": _number(m)}),
    # 가이드라인 칸 형식은 지도 "하단" 위치가 달라도 검수를 통과한 글이 있어서 빠짐 대신 확인해 주세요로 (2026-11-28 카티 확정)
    (re.compile(r"하단에\s*지도"), lambda m: {"type": "map", "label": "글 하단에 지도", "position": "bottom", "strict": False}),
    (re.compile(r"(?P<n>\d[\d,]*)\s*자\s*이상"),
     lambda m: {"type": "length", "label": f"{_number(m):,}자 이상", "min": _number(m), "count_spaces": "unspecified"}),
)


# 가이드 형식 알아보기 (2026-11-27): 플랫폼마다 가이드에 늘 들어가는 칸 이름과 플랫폼 이름으로 점수를 매겨요.
# 실제 가이드 문장은 넣지 않고 칸 이름만 써요. 가장 높은 점수가 2 이상이고 하나뿐이면 그 형식, 아니면 일반 가이드(None)예요.
FORM_MARKS = {
    "reviewplace": ("제목키워드", "본문키워드", "캠페인 안내", "리뷰어 미션", "리뷰플레이스"),
    "revu": ("캠페인 미션", "추가 안내사항", "키워드 복사", "레뷰"),
    "gangnam": ("가이드라인", "리뷰 시 주의사항", "NOTICE", "강남맛집"),
    # 강조사항 칸 형식 (2026-11-27 처음 봄): 이름, 공정위 배너 주소, "강조사항" 칸. 2026-12-10: "키워드 정보"·"체험단 미션" 칸으로도 알아봐요
    "reviewnote": ("리뷰노트", "reviewnote.cloud", "강조사항", "키워드 정보", "체험단 미션"),
}
GENERAL = "general"                # 화면의 "바꾸기"에서 "일반 가이드"를 고르면 고정 칸을 읽지 않아요


def form_scores(guide: str) -> dict[str, int]:
    flat = " ".join(guide.split())
    return {form: sum(mark in flat for mark in marks) for form, marks in FORM_MARKS.items()}


def detect_form(guide: str) -> str | None:
    """고정 틀 종류: FORM_MARKS의 키 하나, 모르면 None(일반 가이드). (조건 목록의 platform 값은 리뷰어 미션 칸 형식만 써요)"""
    scores = form_scores(guide)
    best = max(scores.values())
    top = [form for form, n in scores.items() if n == best]
    return top[0] if best >= 2 and len(top) == 1 else None


def _words(line: str, sep: str) -> list[str]:
    return list(dict.fromkeys(w.strip() for w in line.split(sep) if w.strip()))      # 목록 안 중복은 하나로


def _revu(guide: str, lines: list) -> list:
    found = []
    keys = [" ".join(text.split()) for _, _, text in lines]
    for i, (start, end, text) in enumerate(lines):
        key = keys[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if key == "캠페인 미션":
            for line in lines[i + 1:i + 1 + REVU_CHIP_LINES]:
                hit = next(((make, m) for pattern, make in RP_MISSIONS if (m := pattern.fullmatch(line[2]))), None)
                if hit:
                    found.append((hit[0](hit[1]), line, line[:2]))
                elif line[2] != "키워드":
                    break                                  # 칩이 끝나고 미션 본문이 시작돼요
        elif REVU_TITLE_HEAD.fullmatch(key) and nxt and ("[" not in nxt[2] or nxt[2].startswith(REQUIRED)):
            # "[필수] 가, 나" 줄 다음에 "[추가] …" 줄이 오기도 해요. [필수] 줄의 키워드만 모두 넣어야 해요
            words = _words(nxt[2].removeprefix(REQUIRED), ",")
            end_line = nxt                                 # 칸 범위는 아래 "[추가]"·"- 안내" 줄까지 (AI가 안내 줄을 인용해도 같은 칸으로 봐요)
            for line in lines[i + 2:i + 6]:
                if not line[2].startswith(("-", "[")):
                    break
                end_line = line
            block_text = "\n".join(t for s, _, t in lines[i + 1:] if s <= end_line[0])
            words, pick = title_rule(block_text, words) if not nxt[2].startswith(REQUIRED) else (words, "each")
            if len(words) == 1:
                pick = "any"
            found.append(({"type": "title_keyword", "label": TITLE_LABELS[pick].replace("키워드", "필수 키워드", 1)
                           if nxt[2].startswith(REQUIRED) else TITLE_LABELS[pick],
                           "keywords": words, "pick": pick}, nxt, (start, end_line[1])))
        elif REVU_BODY_HEAD.fullmatch(key) and nxt and i + 2 < len(lines) and (m := REVU_BODY_RULE.fullmatch(lines[i + 2][2])):
            words = _words(nxt[2], ",")
            found.append(({"type": "keyword_count", "label": f"본문 키워드를 골라 합계 {_number(m)}회 이상", "keywords": words,
                           "min": _number(m), "pick": "sum", "scope": "body"}, lines[i + 2], (start, lines[i + 2][1])))
        elif key == "링크" and nxt and URL_LINE.fullmatch(nxt[2]):
            found.append(({"type": "link", "label": "정해진 링크 넣기", "min": 1, "url": nxt[2]}, nxt, (start, nxt[1])))
        elif key.startswith("추가 안내사항"):
            # 첫 안내가 칸 이름과 같은 줄에 붙어 오기도 해요 ("추가 안내사항<탭>- …")
            same_line = key != "추가 안내사항"
            last = lines[min(i + REVU_EXTRA_LINES - (1 if same_line else 0), len(lines) - 1)]
            found.append(({"type": "outside_draft", "label": "추가 안내사항 (등록기간·양도 금지·유지기간·단독 촬영 등)",      # 생성형 AI 금지는 이름에 넣지 않아요: 칸에 그 문장이 없는 가이드도 있어요 (ai_ban이 문장으로 판단)
                           "what": "추가 안내사항"}, lines[i], (start, last[1])))
    return found


URL_LINE = re.compile(r"https?://\S+")
FORM_READERS: dict = {}            # 형식 → 읽는 함수 (아래 함수들을 정의한 뒤 채워요)


def _gangnam(guide: str, lines: list) -> list:
    found = []
    keys = [" ".join(text.split()) for _, _, text in lines]
    for i, (start, end, text) in enumerate(lines):
        key = keys[i]
        if key == "키워드" and i + 2 < len(lines) and (m := GN_KEYWORD_RULE.fullmatch(lines[i + 2][2])):
            words = lines[i + 1][2].split()
            if "," in lines[i + 1][2]:
                words = _words(lines[i + 1][2], ",")      # 쉼표가 있으면 쉼표에서만 끊어요. 키워드 안 띄어쓰기는 그대로예요 (#84)
            # ponytail: 쉼표 없이 키워드 안에도 띄어쓰기가 있으면("○○ 근처 맛집") 어디서 끊는지 알 수 없어요. 낱말이 겹치거나 한 글자면 AI에 맡겨요.
            # 겹치지 않으면 낱말 하나짜리 키워드를 띄어 나열한 지금 형식과 가를 수 없어서 낱말로 읽어요
            elif len(set(words)) < len(words) or any(len(w) < 2 for w in words):
                continue
            words = list(dict.fromkeys(words))
            if not words:
                continue
            rule_line, block = lines[i + 2], (start, lines[i + 2][1])
            # 가이드라인 칸 형식의 키워드 규칙 (2026-11-27 블로거 확인): 지정 키워드 중 1~2개 + 자율 키워드 1개를 골라, 고른 키워드마다 3회 이상.
            # 제목은 지정 키워드 1개 이상, 횟수는 지정 키워드 중 3회 이상인 것이 1개 이상이면 지킴. 자율 키워드는 블로거가 적어요.
            # 세는 범위 (2026-11-28 카티 확정, 실제 글 검수 통과): 제목 + 본문(해시태그 포함) + 아래 태그 칸, 정확히 같은 낱말만
            found.append(({"type": "title_keyword", "label": "제목에 지정 키워드 1개 이상", "keywords": words, "pick": "any"},
                          lines[i + 1], block))
            found.append(({"type": "keyword_count", "label": f"제목·본문·태그 칸에 지정 키워드 1개 이상을 {m['n']}회 이상",
                           "keywords": words, "min": int(m["n"]), "pick": "any", "scope": "title_body_tags"}, rule_line, block))
            found.append(({"type": "keyword_count", "label": f"제목·본문·태그 칸에 자율 키워드 {m['n']}회 이상 (직접 적어 주세요)",
                           "keywords": [], "min": int(m["n"]), "pick": "each", "scope": "title_body_tags", "free": True},
                          rule_line, block))
        elif key == "가이드라인":
            started = False
            for line in lines[i + 1:i + 10]:
                if not re.match(r"\d+\.", line[2]):
                    if started:
                        break
                    continue                               # 번호 줄 앞의 안내("★…")는 건너뛰어요
                started = True
                for pattern, make in GN_LINES:
                    if (m := pattern.search(line[2])):
                        found.append((make(m), line, line[:2]))
                        break
        elif key == "리뷰 시 주의사항":
            notice = next((ln for ln in lines[i:] if ln[2] == "NOTICE"), None)
            last = lines[-1] if notice else lines[min(i + 8, len(lines) - 1)]
            found.append(({"type": "outside_draft", "label": "리뷰 시 주의사항·NOTICE (예약·비용·유지기간 등)",
                           "what": "리뷰 시 주의사항"}, lines[i], (start, last[1])))
    return found


# ── 강조사항 칸 형식 고정 틀 (2026-12-10 품질 점검 #9·#10. 칸 모양은 코디네이터가 가려서 알려 준 것) ──
# 칸 이름이 한 줄에 혼자 오고 아래에 값이 와요. "키워드 정보"는 한 줄에 키워드 하나(띄어쓰기 없음, 횟수 말은 없음),
# "체험단 미션 (블로그)"는 "- 15장 이상", "- 1,000자", "- 지도 첨부", "- 동영상 or GIF", "- 공정위 표기" 같은 짧은 줄이에요.
# 그 밖의 자유 글(★…★ 줄, 번호 소제목)은 AI가 봐요
RN_HEADS = ("체험단 일정", "제공서비스/물품", "방문 주소", "방문 및 예약 안내", "기자단 안내", "키워드 정보", "체험단 미션 (블로그)",
            "공정위 문구(배너)")
# 키워드 한 줄: 쉼표로 나눈 낱말들. 키워드 안 띄어쓰기는 그대로예요 (2026-12-11 품질 7회차: 띄어 쓴 키워드에서 멈춰서 AI만 믿었어요)
RN_KEYWORD = re.compile(r"[^\s,:][^,:]{0,28}[^\s,:.]")
RN_SENTENCE = re.compile(r"(?:요|다|니다)\s*[.!]?$|https?://")
RN_KEYWORD_LINES = 10
RN_MISSIONS = (      # 미션 줄 하나 전체가 이 모양일 때만 읽어요 ("- 키워드"는 위 키워드 칸을 쓰라는 말이라 따로 만들지 않아요)
    (re.compile(r"(?P<n>\d[\d,]*)\s*자(?:\s*이상)?"),
     lambda m: {"type": "length", "label": f"{_number(m):,}자 이상", "min": _number(m), "count_spaces": "unspecified"}),
    (re.compile(r"(?:사진\s*)?(?P<n>\d+)\s*장\s*이상"), lambda m: {"type": "photo_count", "label": f"사진 {_number(m)}장 이상", "min": _number(m)}),
    (re.compile(r"지도\s*(?:첨부|삽입)?"), lambda m: {"type": "map", "label": "지도 첨부"}),
    (re.compile(r"동영상\s*(?:or|또는|/)\s*gif", re.I), lambda m: {"type": "video_count", "label": "동영상이나 움짤 1개 이상", "min": 1}),
    (re.compile(r"동영상\s*(?:첨부)?"), lambda m: {"type": "video_count", "label": "동영상 첨부", "min": 1}),
    (re.compile(r"공정위\s*(?:표기|문구)"), lambda m: {"type": "disclosure", "label": "공정위 표기", "position": ""}),
    (re.compile(r"링크\s*(?:첨부|삽입)?"), lambda m: {"type": "link", "label": "링크 넣기", "min": 1}),
)


def _key(text: str) -> str:
    return " ".join(text.split())


def _reviewnote(guide: str, lines: list) -> list:
    found = []
    for i, (start, end, text) in enumerate(lines):
        key = _key(text)
        if key == "키워드 정보":
            rows = []
            for line in lines[i + 1:i + 1 + RN_KEYWORD_LINES]:
                items = [w.strip() for w in line[2].split(",")]
                if _key(line[2]) in RN_HEADS or not all(RN_KEYWORD.fullmatch(w) and not RN_SENTENCE.search(w) and w.count(" ") <= 3 for w in items):
                    break
                rows.append(line)
            if rows:
                words = list(dict.fromkeys(" ".join(w.split()) for r in rows for w in r[2].split(",")))
                found.append(({"type": "keyword_count", "label": "본문에 키워드 1개 이상 (횟수는 가이드에 없어요)", "keywords": words,
                               "min": 1, "pick": "any", "scope": "body"}, rows[0], (start, rows[-1][1])))
        elif key.replace(" ", "") == "체험단미션(블로그)":
            for line in lines[i + 1:i + 1 + RP_MISSION_LINES]:
                if not line[2].startswith("-"):
                    break
                item = line[2].lstrip("-").strip()
                hit = next(((make, m) for pattern, make in RN_MISSIONS if (m := pattern.fullmatch(item))), None)
                if hit:
                    found.append((hit[0](hit[1]), line, line[:2]))
    return found


FORM_READERS.update({"reviewplace": _reviewplace, "revu": _revu, "gangnam": _gangnam, "reviewnote": _reviewnote})

# ── 업체 양식에 늘 들어가는 고정 문장 (2026-11-27): 코드가 읽어 조건으로 만들고, AI에는 가려서 보내요 ──
# 가이드라인 칸 형식 NOTICE의 "스폰서 배너를 본문 최상단에" 문장. 배너는 이미지라 글자로 셀 수 없어서 판단 보류(직접 확인) 조건이에요.
# 바로 아래의 괄호 줄(블로그 밖 SNS에 쓸 때의 안내)과 "ex." 예시 줄도 같은 칸으로 가려요 (블로그 원고 조건이 아니에요).
# 리뷰어 미션 칸 형식의 "공정위 대가성 문구 … 상단" 줄은 이미 _reviewplace가 읽어요. 실제 가이드 문장은 넣지 않고 낱말로만 찾아요.
BANNER_TOP = re.compile(r"스폰서\s*배너.{0,30}(최상단|맨\s*위|상단)")
BANNER_LABEL = "체험단 배너를 본문 최상단에"


def fixed_sentences(lines: list) -> list:
    for i, (start, end, text) in enumerate(lines):
        if not BANNER_TOP.search(text):
            continue
        last = lines[i]
        for nxt in lines[i + 1:i + 3]:
            if not nxt[2].startswith(("(", "（", "ex.", "예)", "예시")):
                break
            last = nxt
        # banner: "top" = 엔진이 원칙 점검과 같은 배너 판정으로 보는 항목이에요 (2026-12-01. AI에는 묻지 않아요)
        return [({"type": "judgment", "label": BANNER_LABEL, "question": "본문 맨 위에 체험단 배너를 넣었는가", "banner": "top"},
                 lines[i], (start, last[1]))]
    return []


# ── 사고 나서 돌려받는 캠페인 (2026-12-03 카티 결정 22) ──────────────────────────
# 코드가 가이드 원문의 줄에서 낱말로 찾아요 (packages/checker/phrases.py의 payback. AI에 묻지 않아요).
# 연결 형식에 칸을 더하지 않아요: 그 줄을 인용한 "원고 밖" 항목 하나를 내고, 점검(packages/checker/engine.py의 payback_quotes)이 항목의 인용에서
# 같은 낱말로 알아봐요. AI가 낸 항목이 이미 그 줄을 인용하고 있으면 더 만들지 않아요.
PAYBACK_LABEL = "사고 나서 돌려받는 캠페인"


def add_payback(guide: str, kept: list[dict]) -> None:
    if any(phrases.payback(q["text"]) for c in kept for q in (c["guide_quote"], *c.get("extra_quotes", []))):
        return
    lines = [ln for ln in _guide_lines(guide) if phrases.payback(ln[2]) and len(ln[2]) <= MAX_QUOTE]
    if not lines:
        return
    start, end, text = max(lines, key=lambda ln: len(ln[2]))      # 까닭으로 보여 줄 줄: 칸 이름보다 풀어 쓴 문장
    kept.append({"id": "", "type": "outside_draft", "label": PAYBACK_LABEL, "countable": False, "params": {"what": PAYBACK_LABEL},
                 "guide_quote": {"text": guide[start:end], "start": start, "end": end}, "source": "rule"})


# ── 부정적인 내용을 쓰지 말라는 줄 (2026-12-10 품질 점검 #7) ──
# AI가 이 줄을 조건으로 내지 않으면 초안이 아쉬운 점을 그대로 넣고(bans_cons가 꺼져요) 점검도 말이 없어요.
# 그래서 코드가 그 줄을 셀 수 없는 항목 하나로 남겨요. 이미 그 말을 인용한 항목이 있으면 더하지 않아요
NO_CONS_LABEL = "부정적인 내용 쓰지 않기"


# 지도 (2026-12-11 품질 7회차): 같은 가이드도 AI가 읽을 때마다 달랐어요. 가이드에 없는 "하단"을 붙이거나, 지도를 주소 없는 링크로 읽거나,
# 지도 항목을 두 개 냈어요. 코드가 하나로 맞춰요: 주소 없는 링크가 "지도"만 말하면 지도, 지도는 하나(다른 줄은 extra_quotes),
# 자리는 인용한 가이드 줄에 아래 말이 있을 때만 "bottom". ponytail: 인용 줄 밖에서 자리를 말한 가이드는 못 봐요
MAP_BOTTOM = re.compile(r"하단|맨\s*아래|맨\s*끝|글\s*끝|아래쪽|마지막")


def tidy_maps(kept: list[dict]) -> None:
    for c in kept:
        if c["type"] == "link" and not c["params"].get("url") and "지도" in c["guide_quote"]["text"] and "링크" not in c["guide_quote"]["text"]:
            c["type"], c["params"] = "map", {"position": None}
    maps = sorted((c for c in kept if c["type"] == "map"), key=lambda c: c["guide_quote"]["start"])
    if not maps:
        return
    keep = maps[0]
    for c in maps[1:]:
        if c["params"].get("strict") is False:
            keep["params"]["strict"] = False
        kept.remove(c)
        for q in [c["guide_quote"], *c.get("extra_quotes", [])]:
            if not any(q["start"] < o["end"] and o["start"] < q["end"] for o in [keep["guide_quote"], *keep.get("extra_quotes", [])]):
                keep.setdefault("extra_quotes", []).append(q)
    said = " ".join(q["text"] for q in [keep["guide_quote"], *keep.get("extra_quotes", [])])
    keep["params"]["position"] = "bottom" if MAP_BOTTOM.search(said) else None


def content_ban(guide: str, start: int, end: int) -> dict:
    """막은 낱말 없이 내용을 막은 가이드 줄: 글 내용 항목이에요 (판단 보류. 2026-12-11).
    이름은 점검(packages/checker/engine.py의 rule_hold)이 설명을 고를 때 봐요."""
    no_cons = phrases.NO_CONS.search(guide[start:end])
    said = " ".join(guide[start:end].split()).lstrip("-•·* ")       # 글 AI는 이름과 물음만 받아요. 무엇을 막았는지 물음에 실어요
    said = said if len(said) <= BAN_QUOTE_MAX else said[:BAN_QUOTE_MAX] + "…"
    return {"id": "", "type": "judgment", "label": NO_CONS_LABEL if no_cons else BAN_CONTENT_LABEL, "countable": False,
            "params": {"question": "단점이나 아쉬운 점을 쓰지 않았는가" if no_cons else f'가이드의 "{said}" 줄에서 막은 내용을 쓰지 않았는가'},
            "guide_quote": {"text": guide[start:end], "start": start, "end": end}, "source": "rule"}


# 연락처를 소개해 달라는 가이드 줄 (2026-12-11 카티 결정: 같은 줄의 지도 항목 때문에 AI가 낸 연락처 항목이 버려지거나, AI가 아예 놓쳤어요).
# 셀 수 없는 글 내용 항목(판단 보류)으로 코드가 만들어요. 초안은 가이드에 번호가 없으면 빈칸으로 남겨요
# ponytail: "연락처" 낱말과 소개하라는 말로만 봐요. "전화번호를 적어 주세요"처럼 다른 낱말이면 못 봐요
CONTACT_LABEL = "연락처 소개"
CONTACT_ASK = re.compile(r"연락처[^\n]{0,20}?(?:소개|기재|적어|넣어|남겨|표기|포함|첨부|언급|안내해)")
CONTACT_NOT = re.compile(r"넣지|쓰지|적지|말아|마세요|금지|빼\s*주|제외|않")


def add_contact(guide: str, kept: list[dict]) -> None:
    if any("연락처" in s for c in kept for s in (c["label"], (c.get("params") or {}).get("question")) if isinstance(s, str)):
        return
    lines = _guide_lines(guide)
    spans = other_review_spans(lines)
    line = next((ln for ln in lines if (m := CONTACT_ASK.search(ln[2])) and not CONTACT_NOT.search(ln[2][m.start():])
                 and len(ln[2]) <= MAX_QUOTE and not _not_blog(lines, spans, ln[0])), None)
    if line:
        kept.append({"id": "", "type": "judgment", "label": CONTACT_LABEL, "countable": False, "params": {"question": "본문에 가게 연락처를 소개했는가"},
                     "guide_quote": {"text": guide[line[0]:line[1]], "start": line[0], "end": line[1]}, "source": "rule"})


def add_no_cons(guide: str, kept: list[dict]) -> None:
    if any(isinstance(s, str) and phrases.NO_CONS.search(s) for c in kept for s in (c["label"], c["guide_quote"]["text"])):
        return
    line = next((ln for ln in _guide_lines(guide) if phrases.NO_CONS.search(ln[2]) and len(ln[2]) <= MAX_QUOTE), None)
    if line:
        kept.append(content_ban(guide, line[0], line[1]))


# ── 지시 줄·협찬 설명·제목의 이름 (2026-12-10 품질 점검 #11·#13·#22) ──
# ponytail: 낱말 목록으로만 봐요 (우리 기준). 목록 밖 꼴은 전처럼 AI 답 그대로예요
VISIT_DO = re.compile(r"주문|시켜|예약|체크\s*인|체크\s*아웃|입실|퇴실|방문\s*(?:전|시|때)|전화")
POST_ASK = re.compile(r"본문|글에|글\s*안|포스팅|리뷰에|후기에|원고|작성|적어|써\s*주|언급|넣어|담아|소개|문구")
VISIT_LABEL = "방문 때 할 일"
# 문구가 서술어 없이 끝나고 바로 뒤에 "임을", "이라는"이 오면 가이드가 내용을 설명한 말이에요 ("…받은 상품임을 알려 주세요")
DESCRIBED = re.compile(r"\s*['\"‘’“”」』]?\s*(?:임을|이라는|라는|이란|이라고|라고|인\s*것을)")
PREDICATE_END = re.compile(r"(?:다|요|죠|음|함|니다)[.!~]?\s*$")
TITLE_NAME_WORDS = r"상품명|제품명|매장명|업체명|가게명|브랜드명|상호명?|업장명|가게\s*이름|매장\s*이름|상품\s*이름|제품\s*이름"
TITLE_NAME = re.compile(rf"제목[^\n]{{0,15}}?(?P<a>{TITLE_NAME_WORDS})|(?P<b>{TITLE_NAME_WORDS})[^\n]{{0,15}}?제목")
TITLE_NAME_ASK = re.compile(r"필수|꼭|반드시|넣|포함|기재|적어|들어가|빠지지")
TITLE_NAME_NOT = re.compile(r"넣지|쓰지|적지|말아|마세요|금지|빼\s*주|제외|경우|다면|시에는")      # "언급할 경우"는 넣으라는 말이 아니에요


def mission_name(phrase: str) -> bool:
    """미션 칸의 짧은 줄 이름("지도 첨부", "공정위 표기", "15장 이상")인지."""
    item = phrase.strip().lstrip("-•·*").strip()
    return item == "키워드" or any(p.fullmatch(item) for p, _ in RN_MISSIONS + RP_MISSIONS)


def visit_lines_outside(guide: str, kept: list[dict]) -> None:
    """방문 때 할 일·예약 때 할 말·체크인 시간 줄에서 AI가 낸 꼭 넣을 문구는 글 밖 조건이에요 (#11). 글에 넣으라는 말이 있으면 그대로예요."""
    lines = _guide_lines(guide)
    for c in kept:
        if c["type"] != "required_phrase" or c["params"].get("scope") == "title" or c.get("source") == "rule":
            continue
        line = _line_of(lines, c["guide_quote"]["start"]) or c["guide_quote"]["text"]
        if VISIT_DO.search(line) and not POST_ASK.search(line):
            c.update(type="outside_draft", countable=False, params={"what": VISIT_LABEL})


def described_disclosure(guide: str, kept: list[dict]) -> None:
    """협찬 문구가 서술어 없는 조각이고 가이드가 "…임을 알려 주세요"로 설명한 말이면 글자 그대로 찾지 않아요 (#13)."""
    lines = _guide_lines(guide)
    for c in kept:
        phrase = c["params"].get("phrase") if c["type"] == "disclosure" else None
        if not phrase or PREDICATE_END.search(phrase):
            continue
        line = _line_of(lines, c["guide_quote"]["start"]) or c["guide_quote"]["text"]
        at = line.find(phrase)
        if at >= 0 and DESCRIBED.match(line[at + len(phrase):]):
            c["params"]["phrase"] = None


SLOT_WORD = re.compile(rf"[\[(【<]?(?:{TITLE_NAME_WORDS})[\])】>]?(?:\((?:{TITLE_NAME_WORDS})\))?")


def add_title_name(guide: str, kept: list[dict], dropped: list[dict]) -> list[tuple[int, int]]:
    """제목에 상품명·가게 이름을 꼭 넣으라는 줄을 제목 항목 하나로 (#22). 이름 자리라서 점검은 블로거가 확인한 이름이 제목에 있는지 보고
    (초안 점검: packages/draft/draft.py의 named), 이름을 모르면 직접 확인이에요 (engine의 SLOT_NOTE).
    2026-12-11 카티 결정: 같은 줄을 AI가 판단·이름 자리 문구·"매장명"과 "제품명"을 따로 넣는 키워드로 읽을 때마다 달라서, 그 줄에서 AI가 낸
    이름 자리 항목은 버리고 코드가 읽은 항목 하나만 둬요. 코드가 맡은 줄의 범위를 돌려줘요 (그 줄의 "직접 봐 주세요" 안내를 만들지 않게)."""
    found = []
    for start, end, text in _guide_lines(guide):
        m = TITLE_NAME.search(text)
        if m and TITLE_NAME_ASK.search(text) and not TITLE_NAME_NOT.search(text) and len(text) <= MAX_QUOTE:
            word = re.sub(r"\s*이름$", "명", m["a"] or m["b"]).replace(" ", "")
            found.append((start, end, word + "명" if word == "상호" else word))
    slots = lambda ws: bool(ws) and all(isinstance(w, str) and SLOT_WORD.fullmatch(w.strip()) for w in ws)
    named_slot = lambda c: (c["type"] == "title_keyword" and slots(c["params"].get("keywords"))
                            or c["type"] in ("required_phrase", "exact_phrase") and slots([c["params"].get("phrase") or c["params"].get("allowed")]))
    covered = []
    for start, end, word in found:
        on = lambda c: any(q["start"] < end and start < q["end"] for q in (c["guide_quote"], *c.get("extra_quotes", [])))
        for c in [c for c in kept if c.get("source") != "rule" and on(c) and (named_slot(c) or c["type"] == "judgment"
                  and "제목" in f'{c["label"]} {c["params"].get("question") or ""}')]:
            _drop(kept, dropped, c, DUPLICATE, "제목의 이름 자리 줄은 코드가 읽어요")
        if any(word in " ".join(c["params"].get("keywords") or [c["params"].get("phrase") or ""]) for c in kept
               if c["type"] in ("title_keyword", "required_phrase", "exact_phrase") and not named_slot(c)):
            continue                                  # 이름 자리와 키워드를 한 항목에 같이 넣은 것은 그대로 둬요
        quote = {"text": guide[start:end], "start": start, "end": end}
        same = next((c for c in kept if c["type"] == "title_keyword" and named_slot(c)), None)
        if same:
            if not on(same):
                same.setdefault("extra_quotes", []).append(quote)
        else:
            kept.append({"id": "", "type": "title_keyword", "label": f"제목에 {word}", "countable": True,
                         "params": {"keywords": [word], "pick": "any"}, "guide_quote": quote, "source": "rule"})
        covered.append((start, end))
    return covered


# 2026-12-11 카티 결정: "…혜택 강조", "…임을 어필", "…를 소개"는 그 글자를 넣으라는 말이 아니라 그 내용을 드러내라는 말이에요.
# AI가 이런 줄에서 꼭 넣을 문구를 내면 판단 항목으로 바꿔요. 문구를 그대로 넣으라는 말이 있는 줄은 그대로예요
CONVEY = re.compile(r"^\s*['\"‘’“”]?\s*(?:(?:이?라는|다는|인|한)?\s*(?:점|것|부분|내용)?\s*(?:을|를|이|가|은|는|도|임을|함을)?\s*)?"
                    r"(?:꼭\s*|잘\s*|많이\s*|적극\s*)?(?:강조|어필|소개|부각)")
CONVEY_END = re.compile(r"(?:강조|어필|소개|부각)\s*(?:해\s*주세요|해\s*주시면[^\n]*|부탁\s*드[^\n]*|해\s*주시길[^\n]*|하기|해요|합니다)?\s*[.!~]*\s*$")
CONVEY_WORDS = re.compile(r"문구|그대로|넣어|기재|포함|적어|표기|써\s*주")


# 2026-12-11 카티 결정: "영업시간과 주차 안내를 본문에 적어 주세요"처럼 적을 내용을 말하는 줄은 그 글자를 넣으라는 말이 아니에요.
# 따옴표로 묶지 않은 말 뒤에 조사가 오고 "본문·글에 적어/기재/작성/써/넣어/언급/안내"로 끝나는 줄의 꼭 넣을 문구는 적을 내용(판단 항목)이에요.
# "문구·그대로·표기·글자"가 든 줄과 협찬 표시 말이 든 문구(공정위)는 그대로 문구예요. 애매하면 문구로 남겨요
WRITE_ABOUT = re.compile(r"^\s*(?:을|를|과|와|및|,|은|는|도|이나|나)\s*[^'\"‘’“”「」『』\n]{0,40}?(?:본문|글|내용|포스팅|리뷰|후기)\s*(?:에|안에|속에|에도)?\s*"
                         r"(?:꼭\s*|반드시\s*|함께\s*|같이\s*)?(?:적어|기재|작성|써|넣어|언급|안내해)")
WRITE_VERBATIM = re.compile(r"문구|그대로|표기|글자|똑같이")
QUOTES = "'\"‘’“”「」『』"


def conveyed_lines(guide: str, kept: list[dict]) -> None:
    lines = _guide_lines(guide)
    for c in kept:
        phrase = c["params"].get("phrase") or "" if c["type"] == "required_phrase" else ""
        line = _line_of(lines, c["guide_quote"]["start"]) or c["guide_quote"]["text"] if phrase else ""
        at = line.find(phrase) if phrase else -1
        if (at >= 0 and c.get("source") != "rule" and c["params"].get("scope") != "title" and not WRITE_VERBATIM.search(line)
                and not any(t in phrase for t in (*phrases.DISCLOSURE_TERMS, *phrases.UNCLEAR_TERMS)) and (at == 0 or line[at - 1] not in QUOTES)
                and WRITE_ABOUT.match(line[at + len(phrase):])):
            c.update(type="judgment", countable=False, label=f"본문에 적을 내용: {phrase}"[:40],
                     params={"question": f"글에 이 내용을 적었는가: {phrase}"[:120]})
            continue
        if c["type"] != "required_phrase" or c.get("source") == "rule" or c["params"].get("scope") == "title":
            continue
        phrase = c["params"].get("phrase") or ""
        line = _line_of(lines, c["guide_quote"]["start"]) or c["guide_quote"]["text"]
        at = line.find(phrase) if phrase else -1
        tells = CONVEY.match(line[at + len(phrase):]) if at >= 0 else CONVEY_END.search(line)
        if tells and not CONVEY_WORDS.search(line):
            c.update(type="judgment", countable=False, params={"question": f"글에 이 내용이 드러나 있는가: {phrase or line}"[:120]})


# ── 가이드 안에서 말이 다른 곳 (10단계): 하나를 고르지 않고 "확인해 주세요"로 보여 줘요 ──
CONFLICT = "가이드 안에서 말이 달라요"
MISSION_LINK = re.compile(r"링크.{0,20}(필수|삽입|넣어|첨부|포함)")
DELIVERY = re.compile(r"배송형|택배|배송")
MAP_LINE = re.compile(r"지도\s*(위치\s*)?링크")


def contradictions(guide: str, lines: list, form: str | None, found: list) -> list:
    out = []
    chip_link = any(rc["type"] == "link" and rc["label"] == "링크 삽입" for rc, _, _ in found)    # 요약 칩의 "링크 삽입"
    if form == "revu" and not chip_link:
        hit = next((ln for ln in lines if MISSION_LINK.search(ln[2]) or URL_LINE.fullmatch(ln[2])), None)
        if hit:
            out.append(({"type": "judgment", "label": f"{CONFLICT}: 링크",
                         "question": "요약 칩에는 링크가 없는데 미션이나 링크 칸에는 링크가 있어요. 링크가 필요한지 확인해 주세요"}, hit, (0, 0)))
    for rc, _, _ in found if form in ("revu", "gangnam") else []:
        if rc["type"] != "title_keyword":
            continue
        for k in rc["keywords"]:
            if " " in k or len(k) < 3:
                continue
            spaced = re.compile(r"\s*".join(map(re.escape, k)))
            other = next((ln for ln in lines for m in spaced.finditer(ln[2]) if " " in m.group()), None)
            if other:
                out.append(({"type": "judgment", "label": f"{CONFLICT}: 키워드 띄어쓰기",
                             "question": f"제목 키워드는 \"{k[:30]}\"인데 가이드 다른 곳에는 띄어 써 있어요. 어느 표기인지 확인해 주세요"},
                            other, (0, 0)))
                break
    if form == "gangnam" and DELIVERY.search(guide):
        hit = next((ln for ln in lines if MAP_LINE.search(ln[2])), None)
        if hit:
            out.append(({"type": "judgment", "label": f"{CONFLICT}: 지도",
                         "question": "배송형인데 지도 위치 링크 문장이 있어요. 다른 양식에서 남은 문장일 수 있어요. 확인해 주세요"}, hit, (0, 0)))
    return out


# 사진 장수 범위 "15~20장", "15-20장" → 셀 수 있는 사진 조건에 상한(max)을 넣어요. 같은 줄에 "영상"이 있으면 동영상도 장수에 넣어요
PHOTO_RANGE = re.compile(r"(?P<lo>\d+)\s*[~∼〜\-]\s*(?P<hi>\d+)\s*장")


def apply_photo_range(guide: str, kept: list[dict]) -> None:
    for start, end, text in _guide_lines(guide):
        m = PHOTO_RANGE.search(text)
        if not m or int(m["hi"]) < int(m["lo"]):
            continue
        lo, hi = int(m["lo"]), int(m["hi"])
        for c in kept:
            p = c["params"]
            if c["type"] == "photo_count" and c["countable"] and "max" not in p and not p.get("gif") and p.get("min", 0) <= lo:   # 움짤 조건은 사진 장수 범위가 아니에요
                p.update({"min": lo, "max": hi})
                if "영상" in text:
                    p["include_video"] = True
                c["label"] = f"사진 {lo}~{hi}장" + (" (동영상 포함)" if p.get("include_video") else "")
                if (start, end) != (c["guide_quote"]["start"], c["guide_quote"]["end"]):
                    c.setdefault("extra_quotes", []).append({"text": text, "start": start, "end": end})
                    c["extra_quotes"].sort(key=lambda q: q["start"])
        return                                   # 가이드의 첫 범위 하나만 써요


def apply_fixed(guide: str, kept: list[dict], dropped: list[dict], form: str | None = None) -> list[tuple[int, int]]:
    """코드가 읽은 고정 칸 조건을 AI 결과에 맞춰 넣어요. 고정 칸의 범위들을 돌려줘요.

    - AI 결과에 같은 조건(같은 종류, 같은 칸)이 없으면 코드가 만든 것을 넣어요 (source: "rule").
    - 있으면 AI 것을 쓰되, 기준값(키워드, 태그, 숫자, pick, scope)과 인용 줄은 코드가 읽은 것으로 맞춰요.
      이 칸은 모양이 정해져 있어서 needs_review는 달지 않아요.
    """
    blocks = []
    for rule, (bs, be) in read_fixed(guide, form):
        blocks.append((bs, be))
        inside = lambda q: q["start"] < be and bs < q["end"]
        same = [c for c in kept if c["type"] == rule["type"] and any(inside(q) for q in (c["guide_quote"], *c.get("extra_quotes", [])))]
        if not same or rule["params"].get("free"):      # 자율 키워드 조건은 AI 조건과 합치지 않아요
            kept.append(rule)
            continue
        mine = same[0]
        for again in same[1:]:           # 같은 칸에서 같은 종류가 두 번 나왔으면 하나만 남겨요
            kept.remove(again)
            dropped.append({"code": DUPLICATE, "reason": "같은 칸에서 같은 조건이 두 번 나왔어요", "type": again["type"],
                            "label": again["label"], "quote": again["guide_quote"]["text"]})
        mine["params"].update({k: v for k, v in rule["params"].items() if k in FIXED_VALUES})
        mine["params"].pop("needs_review", None)
        if inside(mine["guide_quote"]):
            mine["guide_quote"] = rule["guide_quote"]
    return blocks


# ── 블로그 글이 아닌 부분 가르기, 협찬 표시·글자 수 메우기 (2026-12-03 카티 결정) ─────────
# 원칙: AI가 놓친 것을 AI를 한 번 더 불러 메우지 않아요. 셀 수 있는 것은 코드가 가이드 원문에서 직접 찾아요.
# 순서: ① 블로그 글이 아닌 부분(방문 리뷰·영수증 리뷰 등)의 조건을 "원고 밖"으로 옮기고
#       ② "꼭 넣을 문구"로 나온 협찬 문구를 협찬 표시로 바로잡고
#       ③ 협찬 표시·글자 수 항목이 하나도 없을 때만 블로그 부분의 줄에서 찾아 만들어요 (source: "rule").
#          사진 수·키워드 횟수·링크는 조건이 여럿 든 줄에서만 메워요.
# 애매하면 블로그 조건으로 남겨요 (2026-12-04 카티 결정): 부분의 끝이 분명할 때만 "블로그 글이 아닌 부분"으로 봐요.
# 실제 가이드 문장은 넣지 않고 낱말로만 찾아요. 낱말과 숫자는 실제 가이드로 잰 우리 기준이에요.
OTHER_REVIEW = re.compile(r"(?:방문자?|영수증|플레이스|지도)\s*리뷰|구매평")     # ponytail: 새 이름이 나오면 낱말을 더해요 ("방문 후기"는 블로그 글에도 써서 뺐어요)
BLOG_WORD = re.compile(r"블로그|포스팅|원고|본문")
# 줄 맨 앞의 표시: 번호("1.", "2)", "①")와 글자·숫자·괄호·따옴표가 아닌 기호(-, ■, ※, 👉 …)
BULLET = re.compile(r"\d+[.)]|[①-⑳]|[^\w\s\[\](){}<>\"'“”‘’「」『』【】〈〉《》#@~]+")
ITEM_MARKS = ("-", "*", "•", "·")    # 목록 항목의 표시. 이 표시가 붙은 줄은 부분의 제목 줄로 보지 않아요
SENTENCE_TAIL = re.compile(r"[.!?]$|(?:니다|세요|어요|아요|해요|예요|에요)\)?$")
HEAD_MAX = 30                    # 제목 줄로 보는 길이
SECTION_MAX_LINES = 12           # 이 줄 수 안에 부분의 끝이 안 보이면 부분으로 보지 않아요 (애매하면 블로그 조건으로 남겨요)
DISCLOSURE_ASK = re.compile(r"공정위\s*(?:문구|표기|배너)|대가성\s*(?:문구|표기)|(?:스폰서|협찬)\s*배너|배너.{0,30}(?:붙여|삽입|첨부|올려)"
                            r"|(?:협찬|광고)\s*(?:문구|표기|표시)")
# "협찬받은 글이라는 걸 밝히는 문장은 꼭 넣어 주세요", "광고임을 밝혀 주세요", "제공받았다는 내용을 적어 주세요" (2026-12-04 밤)
DISCLOSURE_SAY = (r"(?:협찬|광고|대가|제공\s*받|지원\s*받)[^.\n]{0,15}?(?=밝히|밝혀|명시|고지|알려|알리)"     # 하라는 말 앞에서 끝내요 ("밝히지 않아도"를 하지 말라는 줄로 보게)
                  r"|(?:협찬|광고|대가|제공\s*받|지원\s*받)[^.\n]{0,15}?(?:문장|문구|내용|사실)(?=[^.\n]{0,8}(?:넣|적|써|쓰|기재|포함|남겨))")
DISCLOSURE_ASK = re.compile(DISCLOSURE_ASK.pattern + "|" + DISCLOSURE_SAY)
PHRASE_ASK = re.compile(r"(?:공정위|대가성|협찬|광고)\s*(?:문구|표기|표시)(?!\s*[(\[]?\s*배너)|" + DISCLOSURE_SAY)       # 글자로 적으라는 말 (배너 얘기가 아닌 것)
# 대가를 받고 썼다는 문구 ("구매 금액을 돌려받는 조건으로 작성했어요", "제품을 받아 사용해 보고 쓴 글입니다"). 협찬·제공 낱말이 없어도 협찬 표시예요 (2026-12-04 밤)
# ponytail: "받아/받는/받고 … 작성/쓴" 꼴만 봐요 (우리 기준). 가이드가 넣으라고 한 문구일 때만 써요
REWARD_PHRASE = re.compile(r"받(?:아|고|은|는|았|으며|으면서)[^.!?\n]{0,20}?(?:작성|쓴|썼|씁|쓰는)")
EXAGGERATED = re.compile(r"(?:과장|과대|허위|거짓)[^\n]{0,6}광고")                        # "과장 광고 문구"는 협찬 표시 얘기가 아니에요
# 협찬 표시를 하지 말라는 줄 ("협찬 표기 없이", "광고 문구 금지", "표기하지 않으셔도"). 빠뜨리지 말라는 줄("누락 금지", "없으면 반려")은 하라는 줄이에요
TOLD_NOT = r"없이|없어도|금지|불가|불필요|피해|피하|지양|자제|삼가|필요\s*(?:없|하지\s*않)|생략(?:해도|\s*가능)|(?:안|않)\s*(?:해|써|넣어|적어|하셔|쓰셔)도|[가-힣]지\s*(?:않|말|마)"
TOLD_MUST = re.compile(r"누락|빠뜨리|빠트리|빠지|미기재|미표기|미표시|생략\s*(?:하지|금지|불가|시)|없으면|없을\s*(?:시|경우)|않으면|없이\s*[가-힣]+면|안\s*[가-힣]{1,2}면")
TOP_PLACE = re.compile(r"상단|맨\s*위|맨\s*앞|첫\s*(?:줄|부분|문단|머리)|서두")
EXAMPLE_BEFORE = re.compile(r"(?:ex|e\.g|예시|예)\s*[.:)]?\s*[\"“”'‘’(\[]*\s*$", re.I)
EXAMPLE_AFTER = re.compile(r"[\"“”'‘’)\]]*\s*(?:등|[과와]\s*같|같은|처럼)")
BANNER_ASK_LABEL = "협찬 배너 넣기"
LENGTH_LINE = re.compile(r"(?P<n>\d[\d,]*)\s*자\s*이상")
LENGTH_NUMBER = re.compile(r"(?P<n>\d[\d,]*)\s*자")       # AI가 낸 글자 수 항목의 숫자를 그 줄에서 찾을 때 ("1,500자 권장"처럼 "이상"이 없어도 돼요)
SPACES = ((re.compile(r"(?:공백|띄어쓰기)\s*[을를은는]?\s*(?:제외|빼고|미포함)"), "no"), (re.compile(r"(?:공백|띄어쓰기)\s*[을를은는]?\s*포함"), "yes"))
LENGTH_FILL_MIN = 300            # 이보다 작은 "N자 이상"은 한 줄 평 같은 다른 글의 숫자일 수 있어서 만들지 않아요 (우리 기준)
SOFT = re.compile(r"권장|권고|추천|권해|가급적|되도록|가능하면|좋겠|강제[는가]?\s*아니|강제[는가]?\s*아닙|필수[는가]?\s*아니|필수[는가]?\s*아닙"
                  r"|쯤|정도|내외|안팎|가량|좋아요|좋습니다|좋을\s*것|정해진\s*(?:건|것은?|게)\s*없|정해\s*두지\s*않|자유|상관\s*없")      # 꼭 지킬 숫자가 아니라는 말
SOFT_NEAR = 20                   # 숫자 앞에서 보는 길이
SOFT_FAR = 40                    # 숫자 뒤에서 보는 길이 (다른 숫자, 문장 끝, 쉼표에서 멈춰요. 2026-12-04 밤에 20에서 넓혔어요)
FIRM = re.compile(r"필수(?![는가]?\s*아니|[는가]?\s*아닙)|반드시|꼭|최소|무조건|미달|미만|[가-힣]야\s*(?:하|합|해|돼|됩)")      # 숫자와 권장 말 사이에 있으면 꼭 지킬 숫자예요
CLAUSE_END = re.compile(r"[,，]\s")
NUMBER_UNIT = re.compile(r"\d[\d,]*\s*(?:자|장|회|번|개)")
# AI가 빠뜨린 사진 수·키워드 횟수·링크 (2026-12-04): 한 줄에 조건이 여럿 든 가이드에서 AI가 하나만 뽑을 때가 있어요.
# ponytail: 조건 꼴이 둘 이상 든 줄에서만, "N장 이상"·"N회 이상"·"링크 … 첨부" 꼴만 봐요. 조건이 하나뿐인 줄에서 AI가 놓친 것은 메우지 않아요.
#           넓히려면 AI가 다른 종류(직접 볼 것)로 낸 줄과 겹치지 않게 하는 규칙이 먼저 있어야 해요
PHOTO_FILL = re.compile(r"(?:사진|이미지)[^\d\n]{0,12}(?P<n>\d+)\s*장\s*이상")
KEYWORD_FILL = re.compile(r"키워드[^\d\n]{0,20}(?P<n>\d+)\s*(?:회|번)\s*이상")
LINK_FILL = re.compile(r"링크[^\n.,]{0,15}(?:첨부|삽입|넣어|포함|걸어|달아|필수)")
LINK_NOT = re.compile(r"금지|불가|마세요|말아|않")
TAG_ONLY = re.compile(r"(?:#[^\s#]+\s*){2,}")
TAG_SOME = re.compile(r"예시|추천|참고|중|골라|고르|선택|\d+\s*개")      # 몇 개만 고르거나 보기로 든 태그 목록은 "모두"로 읽지 않아요 (AI에 맡겨요)
URL_IN = re.compile(r"https?://[^\s<>\"')]+")
ADDRESS_ASK = re.compile(r"(?:주소|링크)[^\n]{0,12}(?:기입|넣어|첨부|삽입|포함|소개|기재)")
NOT_LINK = re.compile(r"배너|공정위|가이드|참고|금지|불가")


def _lead(text: str) -> tuple[str, str]:
    """(맨 앞 표시, 표시를 뗀 글자). 번호("1.", "2)", "①")는 모두 "1"로 봐요. 표시가 없으면 ""예요."""
    m = BULLET.match(text)
    if not m:
        return "", text
    return ("1" if m.group()[0].isdigit() or "①" <= m.group() <= "⑳" else m.group()), text[m.end():].strip()


def _is_head(text: str) -> bool:
    """제목 줄: 짧고, 문장으로 끝나지 않고, 맨 앞 표시(글머리표·번호)를 떼면 숫자가 없는 줄."""
    bare = _lead(text)[1]
    return len(text) <= HEAD_MAX and bool(bare) and not re.search(r"\d", bare) and not SENTENCE_TAIL.search(bare)


def other_review_spans(lines: list) -> list[tuple[int, int]]:
    """블로그 글이 아닌 리뷰(방문 리뷰·영수증 리뷰 등)를 다루는 부분들: 그 이름이 든 제목 줄부터 다음 제목 줄 앞까지.
    제목 줄에는 번호나 ■ 같은 표시가 붙어도 돼요 (목록 표시 "-"가 붙은 줄과, 바로 아랫줄과 표시가 같은 줄은 목록의 한 항목이라 아니에요).
    다음 제목 줄은 ① 시작한 제목 줄과 표시가 같거나 ② 부분 안의 줄과 표시가 다르거나 ③ 블로그를 말하는 제목 줄이에요.
    SECTION_MAX_LINES 안에 다음 제목 줄도 가이드의 끝도 안 나오면 부분으로 보지 않아요: 애매하면 블로그 조건으로 남겨요 (2026-12-04)."""
    spans, i = [], 0
    while i < len(lines):
        text = lines[i][2]
        mark = _lead(text)[0]
        body = _lead(lines[i + 1][2])[0] if i + 1 < len(lines) else ""
        if not (_is_head(text) and OTHER_REVIEW.search(text) and "블로그" not in text and mark not in ITEM_MARKS and (not mark or mark != body)):
            i += 1
            continue
        # 제목 줄에 표시가 있으면, 같은 표시가 붙은 다음 줄은 제목 줄이 아니어도 옆 항목이에요 ("5) 방문자 리뷰" 다음의 "6) …")
        ends = lambda t: bool(mark and _lead(t)[0] == mark) or (
            _is_head(t) and (_lead(t)[0] == mark or _lead(t)[0] != body or bool(BLOG_WORD.search(t) and not OTHER_REVIEW.search(t))))
        j = i + 1
        while j < len(lines) and j - i <= SECTION_MAX_LINES and not ends(lines[j][2]):
            j += 1
        if j < len(lines) and j - i > SECTION_MAX_LINES:
            i += 1                       # 끝이 안 보여요. 부분으로 보지 않아요
            continue
        spans.append((lines[i][0], lines[j - 1][1]))
        i = j
    return spans


def _line_of(lines: list, pos: int) -> str:
    return next((text for start, end, text in lines if start <= pos < end), "")


def _not_blog(lines: list, spans: list, pos: int) -> bool:
    """이 자리가 블로그 글이 아닌 리뷰의 조건인지: 그런 부분 안이거나, 줄이 그 리뷰만 가리킬 때 (블로그·본문 같은 말이 같이 있으면 아니에요)."""
    line = _line_of(lines, pos)
    return any(s <= pos < e for s, e in spans) or bool(OTHER_REVIEW.search(line) and not BLOG_WORD.search(line))


def _rule(guide: str, line: tuple, rc: dict) -> dict:
    """코드가 가이드의 한 줄에서 만든 조건 (source: "rule")."""
    start, end, text = line
    cond = make_condition(guide, {**rc, "quote": text})
    cond["guide_quote"] = {"text": guide[start:end], "start": start, "end": end}
    cond["source"] = "rule"
    return cond


def move_other_reviews(guide: str, kept: list[dict]) -> None:
    """① 블로그 글이 아닌 부분의 조건은 블로그 원고로 점검하지 않아요. 지우지 않고 "원고 밖"으로 옮겨요.
    겹친 조건을 정리(tidy_overlaps)하기 전에 불러요: 기준이 같은 블로그 조건이 대신 버려지지 않게요."""
    lines = _guide_lines(guide)
    spans = other_review_spans(lines)
    for c in kept:
        q = c["guide_quote"]
        if c["type"] != "outside_draft" and c.get("source") != "rule" and q["end"] > q["start"] and _not_blog(lines, spans, q["start"]):
            c.update(type="outside_draft", countable=False, params={"what": c["label"]})


def _disclosure_ask(text: str) -> bool:
    """협찬 표시를 하라는 줄인지. 하지 말라는 줄과 과장 광고 얘기는 아니에요. 빠뜨리지 말라는 줄은 하라는 줄이에요."""
    text = EXAGGERATED.sub("", text)
    m = DISCLOSURE_ASK.search(text)
    if not m:
        return False
    return not re.match(rf"[^.,\n]{{0,25}}?(?:{TOLD_NOT})", text[m.end():]) or bool(TOLD_MUST.search(text))


def _soft(text: str, m: re.Match) -> bool:
    """숫자(m) 옆에 꼭 지킬 숫자가 아니라는 말이 있는지. 앞은 SOFT_NEAR자, 뒤는 SOFT_FAR자까지 보되 다른 숫자와 문장 끝에서 멈춰요.
    뒤쪽 권장 말보다 먼저 꼭 지킬 말("필수", "꼭")이 나오면 꼭 지킬 숫자예요 ("1,000자 이상 필수, 더 길면 좋아요")."""
    lo, hi = max(0, m.start() - SOFT_NEAR), min(len(text), m.end() + SOFT_FAR)
    for o in NUMBER_UNIT.finditer(text):
        if o.end() <= m.start():
            lo = max(lo, o.end())
        elif o.start() >= m.end():
            hi = min(hi, o.start())
            break
    lo = max([lo] + [e.end() for e in SENTENCE_END.finditer(text, lo, m.start())])
    stops = [s for s in (SENTENCE_END.search(text, m.end(), hi), CLAUSE_END.search(text, m.end(), hi)) if s]      # 뒤쪽은 쉼표에서도 멈춰요 ("…써 주셔야 하고, 사진은 추천 화면…")
    hi = min(s.start() for s in stops) + 1 if stops else hi
    if SOFT.search(text[lo:m.start()]):
        return True
    after = SOFT.search(text, m.end(), hi)
    return bool(after) and not FIRM.search(text, m.end(), after.start())


def _soft_length(guide: str, line: tuple, n: int) -> dict:
    """"권장" 글자 수 항목: 꼭 지킬 숫자로 넣지 않고 판단 보류("직접 볼 것")로만 보여 줘요. AI에도 묻지 않아요 (2026-12-04 카티 결정)."""
    soft = _rule(guide, line, {"type": "judgment", "label": f"글자 수 {n:,}자 이상 (권장)", "question": f"권장 글자 수({n:,}자 이상)를 채웠는가"})
    soft["params"]["unverified"] = True
    return soft


def fill_gaps(guide: str, kept: list[dict], dropped: list[dict]) -> None:
    lines = _guide_lines(guide)
    spans = other_review_spans(lines)
    line_at = lambda pos: next((ln for ln in lines if ln[0] <= pos < ln[1]), None)
    # ① 배너 줄에서 AI가 낸 "꼭 넣을 문구"("체험단 배너 이미지")는 글자가 아니라 그림이에요. 글자로 찾으면 늘 "고칠 것"이 떠서,
    #   배너 항목(점검에서 지킴 아니면 직접 볼 것)으로 바꿔요 (2026-12-04 카티 결정). 배너를 넣으라는 줄일 때만이에요:
    #   "위 배너에 적힌 차례로 …" 같은 안내 문장을 넣으라는 문구는 글자로 찾는 게 맞아요
    for i, c in enumerate(kept):
        ln = line_at(c["guide_quote"]["start"])
        if (c["type"] == "required_phrase" and c["params"].get("scope") != "title" and "배너" in (c["params"].get("phrase") or "")
                and ln and _disclosure_ask(ln[2])):
            kept[i] = _rule(guide, ln, {"type": "judgment", "label": BANNER_ASK_LABEL, "question": "글 맨 위에 협찬 배너를 넣었는가", "banner": "top"})
    # AI가 낸 글자 수 항목도 그 줄에서 숫자 옆에 권장 말이 있으면 꼭 지킬 숫자가 아니에요. 직접 볼 것으로 바꿔요 (2026-12-04 카티 결정)
    for i, c in enumerate(kept):
        ln = line_at(c["guide_quote"]["start"])
        if c["type"] != "length" or not c["countable"] or c.get("source") == "rule" or not ln:
            continue
        m = next((m for m in LENGTH_NUMBER.finditer(ln[2]) if _number(m) == c["params"].get("min")), None)
        if m and _soft(ln[2], m):
            kept[i] = _soft_length(guide, ln, _number(m))
    # ② 협찬 표현이 든 "꼭 넣을 문구"는 협찬 표시예요. 가이드가 예로 든 문구면 문구를 비우고, 자리 말(맨 위 등)이 있으면 담아요
    for c in [c for c in kept if c["type"] == "required_phrase" and c["params"].get("scope") != "title"]:
        phrase, q = c["params"]["phrase"], c["guide_quote"]
        if not any(term.replace(" ", "") in re.sub(r"\s+", "", phrase) for term in phrases.DISCLOSURE_TERMS) and not REWARD_PHRASE.search(phrase):
            continue
        line = _line_of(lines, q["start"]) or q["text"]
        at = line.find(phrase)
        example = at >= 0 and bool(EXAMPLE_BEFORE.search(line[:at]) or EXAMPLE_AFTER.match(line[at + len(phrase):]))
        if any(k["type"] == "disclosure" and k["guide_quote"]["start"] < q["end"] and q["start"] < k["guide_quote"]["end"] for k in kept):
            _drop(kept, dropped, c, DUPLICATE, "같은 줄에서 협찬 표시가 이미 나왔어요")
            continue
        c.update(type="disclosure", params={"phrase": None if example else phrase, "position": "top" if TOP_PLACE.search(line) else None})
    # ③ 메우기: 블로그 부분의 줄에서만 찾아요
    blog = [ln for ln in lines if not _not_blog(lines, spans, ln[0]) and len(ln[2]) <= MAX_QUOTE]
    has = lambda kind: any(c["type"] == kind for c in kept)
    on = lambda ln, kind: any(c["type"] == kind and c["guide_quote"]["start"] < ln[1] and ln[0] < c["guide_quote"]["end"] for c in kept)
    first = lambda pool: next((ln for ln in pool if TOP_PLACE.search(ln[2])), pool[0])
    asks = [ln for ln in blog if _disclosure_ask(ln[2])]
    banners = [ln for ln in asks if "배너" in ln[2]]
    worded = [ln for ln in asks if PHRASE_ASK.search(EXAGGERATED.sub("", ln[2]))]
    # 배너 줄과 문구 줄이 따로 있으면 둘 다 만들어요 (2026-12-04 카티 결정): 배너는 직접 볼 것까지, 문구는 글에 없으면 고칠 것이에요.
    # 협찬 표시 항목이 다른 줄에서 이미 나왔어도 배너 항목을 만들어요 (2026-12-04 밤). 배너가 문구를 대신하는지는 엔진이 가이드 문장으로 정해요.
    # AI가 배너 줄을 협찬 표시로 읽었으면 그 줄에서 배너 항목을 또 만들지 않아요
    if banners and not any(c["params"].get("banner") for c in kept) and not any(on(ln, "disclosure") for ln in banners):
        # 배너는 그림이라 글자로 셀 수 없어요. 코드가 읽는 배너 문장(fixed_sentences)과 같은 모양으로 만들어요: 점검에서 늘 지킴 아니면
        # 판단 보류예요 ("고칠 것"으로 나오지 않아요). 가이드가 자리를 안 적었어도 맨 위 배너로 봐요 (공정위 기준이 글 맨 앞이라서요)
        kept.append(_rule(guide, first(banners), {"type": "judgment", "label": BANNER_ASK_LABEL, "question": "글 맨 위에 협찬 배너를 넣었는가", "banner": "top"}))
    if worded and not has("disclosure"):
        line = first(worded)
        top = bool(TOP_PLACE.search(line[2]))
        kept.append(_rule(guide, line, {"type": "disclosure", "label": "협찬 표시" + (" (글 맨 위)" if top else ""), "position": "top" if top else None}))
    if not any(c["type"] == "length" and c["countable"] for c in kept):
        found = [(ln, m) for ln in blog for m in [LENGTH_LINE.search(ln[2])] if m and LENGTH_FILL_MIN <= _number(m) <= MAX_MIN]
        must = next(((ln, m) for ln, m in found if not _soft(ln[2], m)), None)
        if must:
            ln, m = must
            spaces = next((value for pattern, value in SPACES if pattern.search(ln[2])), None)      # 가이드가 정했을 때만 담아요
            kept.append(_rule(guide, ln, {"type": "length", "label": f"{_number(m):,}자 이상", "min": _number(m), "count_spaces": spaces}))
        elif found and not any(c["guide_quote"]["start"] < found[0][0][1] and found[0][0][0] < c["guide_quote"]["end"] for c in kept):
            ln, m = found[0]
            kept.append(_soft_length(guide, ln, _number(m)))
    crowded = [ln for ln in blog if sum(bool(p.search(ln[2])) for p in (LENGTH_LINE, PHOTO_FILL, KEYWORD_FILL, LINK_FILL)) >= 2]
    if not has("photo_count"):
        for ln in crowded:
            m = PHOTO_FILL.search(ln[2])
            if m and 1 <= _number(m) <= MAX_MIN and not _soft(ln[2], m) and not photo_subject(ln[2]) and not GIF_COUNT.search(ln[2]):
                video = bool(re.search(r"동영상[을를]?\s*포함", ln[2]))
                kept.append(_rule(guide, ln, {"type": "photo_count", "label": f"사진 {_number(m)}장 이상", "min": _number(m), **({"include_video": True} if video else {})}))
                break
    if not has("keyword_count"):
        for ln in crowded:
            m = KEYWORD_FILL.search(ln[2])
            if m and 1 <= _number(m) <= MAX_MIN and not _soft(ln[2], m):
                # 어떤 키워드인지는 이 줄만으로 몰라요. 자율 키워드처럼 비워 두고 블로거가 조건표에서 적어요 (그때까지 판단 보류)
                scope = "title_and_body" if "제목" in ln[2] and "본문" in ln[2] else "body"
                kept.append(_rule(guide, ln, {"type": "keyword_count", "label": f"키워드 {_number(m)}회 이상", "min": _number(m), "free": True, "scope": scope}))
                break
    if not has("link"):
        for ln in crowded:
            m = LINK_FILL.search(ln[2])
            if m and not MAP_LINE.search(ln[2]) and "배너" not in ln[2] and not LINK_NOT.search(ln[2][m.start():]):
                kept.append(_rule(guide, ln, {"type": "link", "label": "링크 넣기", "min": 1}))
                break
    # 해시태그 개수 (#83): AI가 개수를 옮기지 않았으면 코드가 블로그 줄에서 읽어요. 그 줄에서 AI가 낸 셀 수 없는 조건은 같은 조건이라 버려요
    hit = next(((ln, n) for ln in blog if (n := tag_count(ln[2]))), None)
    if hit and not any(c["type"] == "hashtag" and "min" in c["params"] for c in kept):
        ln, n = hit
        near = lambda c: c["guide_quote"]["start"] < ln[1] and ln[0] < c["guide_quote"]["end"]
        tagged = next((c for c in kept if c["type"] == "hashtag" and near(c)), None)
        if tagged:
            tagged["params"]["min"] = n
        else:
            kept.append(_rule(guide, ln, {"type": "hashtag", "label": f"해시태그 {n}개 이상"}))
        for c in [c for c in kept if c["type"] == "judgment" and c.get("source") != "rule" and not c["params"].get("unverified") and near(c)]:
            _drop(kept, dropped, c, SAME_LINE_COUNTABLE, "같은 가이드 줄에서 셀 수 있는 조건이 이미 나왔어요")
    # 2026-12-11 품질 7회차: 같은 가이드도 읽을 때마다 AI가 놓쳤어요. 가이드 줄의 모양으로 코드가 읽어요
    on_line = lambda ln, kind: any(c["type"] == kind and any(q["start"] < ln[1] and ln[0] < q["end"] for q in (c["guide_quote"], *c.get("extra_quotes", [])))
                                   for c in kept)
    whole = [ln for ln in lines if not _not_blog(lines, spans, ln[0])]
    for before, ln in zip(whole, whole[1:]):
        # 해시태그를 말한 줄 바로 아래 #태그만 있는 줄 → 그 태그 모두
        tags = TAG_ONLY.fullmatch(ln[2]) and re.findall(r"#[^\s#]+", ln[2])
        if tags and len(tags) >= 2 and "해시태그" in before[2] and not TAG_SOME.search(before[2]) and not on_line(ln, "hashtag"):
            kept.append(_rule(guide, ln, {"type": "hashtag", "label": "해시태그 모두 넣기", "tags": list(dict.fromkeys(tags)), "pick": "each"}))
        # 주소·링크를 넣으라는 줄 바로 아래 주소 줄 → 그 주소를 넣는 링크. ponytail: 요청과 주소가 한 줄인 꼴은 AI에 맡겨요
        url = URL_IN.search(ln[2])
        if (url and ADDRESS_ASK.search(before[2]) and not URL_IN.search(before[2]) and not NOT_LINK.search(before[2] + ln[2]) and not on_line(ln, "link")
                and not any(c["type"] == "link" and c["params"].get("url") == url.group(0) for c in kept)):
            kept.append(_rule(guide, ln, {"type": "link", "label": "정해진 주소 넣기", "min": 1, "url": url.group(0)}))


# ── 조용히 버리지 않기 ───────────────────────────────────────────────────
# AI가 낸 조건을 확인하지 못해 버렸으면, 조건표에 "직접 봐 주세요" 안내를 조건 하나로 남겨요 (점검에서는 판단 보류).
# 안내에는 코드가 가이드에서 찾은 줄만 실어요. AI가 쓴 인용이나 라벨은 싣지 않아요.

NOTICE_CODES = (QUOTE_NOT_FOUND, VALUE_NOT_IN_GUIDE, SCHEMA_INVALID, LIMIT_EXCEEDED)
NOTICE_LABEL = "자동으로 확인하기 어려운 부분"
# 값이 비어서 버린 조건(SCHEMA_INVALID)은 안내 이름 뒤에 무슨 조건이었는지 붙여요 (2026-12-03). 화면(apps/web-legacy/app.js의 TYPE)과 같은 이름이에요.
# AI가 쓴 글자는 싣지 않아요: 종류는 정해진 목록 안에서만 골라요
KIND_NAMES = {"title_keyword": "제목 키워드", "keyword_count": "본문 키워드", "length": "글자 수", "photo_count": "사진 수",
              "video_count": "동영상", "link": "링크", "hashtag": "해시태그", "exact_phrase": "이름 표기", "banned_terms": "쓰면 안 되는 말",
              "required_phrase": "꼭 넣을 문구", "disclosure": "협찬 문구"}
# 가이드 줄이 없을 때도 무슨 조건이었는지 이름에 붙여요 (2026-12-10 C2). 셀 수 없는 조건은 정해진 이름으로만
NO_LINE_KINDS = {**KIND_NAMES, "judgment": "글 내용", "outside_draft": "글 밖 조건"}
# 쓰면 안 되는 말 (2026-12-10 C1): 가이드 줄에서 막은 낱말을 코드가 찾아 이름에 붙여요 (AI가 쓴 글자는 싣지 않아요).
# 낱말이 없는 줄은 "쓰면 안 되는 내용", 사진 얘기 줄은 "사진 주의"예요. 낱말이 없는 줄을 AI가 그대로 인용했으면
# 안내가 아니라 글 내용 항목(content_ban)으로 남겨요 (2026-12-11)
# ponytail: 따옴표 안 낱말과 "가, 나, 다 등" 꼴만 찾아요 (우리 기준). 다른 꼴은 낱말 없이 "쓰면 안 되는 내용"으로 남아요
BAN_CONTENT_LABEL = "쓰면 안 되는 내용"
BAN_QUOTE_MAX = 80               # 물음에 실을 가이드 줄 글자 수 (물음은 MAX_NOTE까지)
QUOTED_WORD = re.compile(r"['\"‘’“”「」『』]([^'\"‘’“”「」『』\n]{1,15})['\"‘’“”「」『』]")
LISTED_WORDS = re.compile(r"((?:[가-힣A-Za-z0-9]{1,10}\s*,\s*)+[가-힣A-Za-z0-9]{1,10})\s*(?:등|같은)")
BANNED_WORDS_MAX = 5


def banned_words(line: str) -> list[str]:
    words = [w.strip() for w in QUOTED_WORD.findall(line) if w.strip()]
    if not words and (m := LISTED_WORDS.search(line)):
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
    return list(dict.fromkeys(words))[:BANNED_WORDS_MAX]


def banned_kind(line: str) -> str:
    if PHOTO_WORD.search(line):
        return "사진 주의"
    words = banned_words(line)
    head = KIND_NAMES["banned_terms"]
    named = f"{head}: {', '.join(words)}"
    return named if words and len(f"{NOTICE_LABEL} ({named})") <= MAX_LABEL else BAN_CONTENT_LABEL


NOTICE_QUESTION = "가이드의 이 부분을 다시 읽고 확인해 주세요"      # 2026-12-11 카티 결정 (전에는 "직접 봐 주세요")
NOTICE_QUESTION_NO_LINE = "가이드를 직접 다시 봐 주세요"
MAX_NOTICES = 10
SIMILAR = 0.5                    # 줄과 인용이 이만큼 닮았으면 그 줄로 봐요 (우리 기준, 두 글자씩 묶어 겹치는 비율)


def _pairs(text: str) -> set[str]:
    flat = _flat(text)[0]
    return {flat[i:i + 2] for i in range(len(flat) - 1)}


def locate_line(guide: str, lines: list, quote, line_pairs: list | None = None) -> tuple[tuple[int, int] | None, bool]:
    """AI가 쓴 인용이 가리키는 가이드 줄과, 인용이 원문에 실제로 있었는지.

    그대로 있으면 (그 줄, True), 없으면 (가장 닮은 줄, False), 닮은 줄도 없으면 (None, False).
    """
    if not isinstance(quote, str) or not quote.strip():
        return None, False
    found = find_quote(guide, quote)
    if found:
        return next(((s, e) for s, e, _ in lines if s <= found[0] < e), found), True
    if line_pairs is None:
        line_pairs = []
    if not line_pairs:                    # 줄마다 한 번만 계산해 둬요
        line_pairs.extend(_pairs(text) for _, _, text in lines)
    want = _pairs(quote)
    best, best_score = None, SIMILAR
    for (s, e, _), have in zip(lines, line_pairs):
        score = 2 * len(want & have) / (len(want) + len(have)) if want and have else 0
        if score > best_score:
            best, best_score = (s, e), score
    return best, False


def add_notices(guide: str, kept: list[dict], dropped: list[dict], blocks: list[tuple[int, int]]) -> None:
    lines = _guide_lines(guide)
    line_pairs: list = []
    seen = set()
    for d in dropped:
        if d.get("code") not in NOTICE_CODES:
            continue                      # 같은 조건이라 합친 것(키워드 줄, 겹친 표기 등)은 안내하지 않아요
        span, exact = locate_line(guide, lines, d.get("quote"), line_pairs)
        if exact and any(bs < span[1] and span[0] < be for bs, be in blocks):
            continue                      # 인용이 고정 칸의 줄에 실제로 있으면, 그 줄은 코드가 직접 읽었어요
        if exact and d.get("code") == SCHEMA_INVALID and d.get("type") in ("required_phrase", "exact_phrase", "disclosure") and any(
                c["type"] == "disclosure" and c["guide_quote"]["start"] < span[1] and span[0] < c["guide_quote"]["end"] for c in kept):
            continue                      # 같은 줄에서 협찬 표시 항목이 이미 나왔어요
        key = span or (d.get("type") if d.get("type") in TYPES else None)
        if key in seen or len(seen) >= MAX_NOTICES:
            continue
        seen.add(key)
        start, end = span or (0, 0)
        kind = KIND_NAMES.get(d.get("type")) if d.get("code") == SCHEMA_INVALID else None
        if d.get("type") == "banned_terms" and span:
            kind = banned_kind(guide[start:end])
            line = guide[start:end]
            # 막은 낱말 없이 내용을 막은 줄: 안내 대신 글 내용 항목 (같은 줄의 내용 항목이 있으면 그것으로 돼요).
            # 인용이 닮기만 했으면 부정적인 내용 줄일 때만이에요 (그 줄인지 코드가 무늬로 알아봐요)
            if not PHOTO_WORD.search(line) and not banned_words(line) and (exact or phrases.NO_CONS.search(line)):
                if not any(c["type"] == "judgment" and c["guide_quote"]["start"] < end and start < c["guide_quote"]["end"] for c in kept):
                    kept.append(content_ban(guide, start, end))
                continue
            # 막은 낱말을 코드가 줄에서 찾았으면 셀 수 있는 항목이에요: 글에서 그 낱말을 직접 찾아 고칠 것·지킴으로 판정해요 (2026-12-11 카티 결정)
            words = [] if PHOTO_WORD.search(line) else banned_words(line)
            if words:
                if not any(c["type"] == "banned_terms" and set(words) <= set(c["params"].get("terms") or []) for c in kept):
                    named = f'{KIND_NAMES["banned_terms"]}: {", ".join(words)}'
                    kept.append({"id": "", "type": "banned_terms", "label": named if len(named) <= MAX_LABEL else KIND_NAMES["banned_terms"],
                                 "countable": True, "params": {"terms": words, "category": None, "scope": "title_and_body"},
                                 "guide_quote": {"text": line, "start": start, "end": end}})
                continue
        elif not span:
            kind = NO_LINE_KINDS.get(d.get("type"))
        kept.append({
            "id": "", "type": "judgment", "label": f"{NOTICE_LABEL} ({kind})" if kind else NOTICE_LABEL, "countable": False,
            "params": {"question": NOTICE_QUESTION if span else NOTICE_QUESTION_NO_LINE, "unverified": True},
            "guide_quote": {"text": guide[start:end], "start": start, "end": end},
        })


def build(guide: str, raw: dict, guide_id: str | None = None, form: str | None = None) -> tuple[dict, list[dict]]:
    """LLM이 뽑은 것(raw)을 확인해서 (조건 목록, 버린 목록)으로 만들어요. form: 화면에서 바꾼 가이드 형식(없으면 알아봐요)."""
    try:
        return _build(guide, raw, guide_id, form)
    finally:
        _flat.cache_clear()      # 붙여 넣은 가이드는 이 일에만 써요. 끝나면(실패해도) 기억해 둔 글을 지워요


def _build(guide: str, raw: dict, guide_id: str | None, form: str | None) -> tuple[dict, list[dict]]:
    kept, dropped = [], []
    items = raw.get("conditions") if isinstance(raw, dict) else None
    for rc in items if isinstance(items, list) else []:
        try:
            if not isinstance(rc, dict):
                raise Drop(SCHEMA_INVALID, "조건 모양이 아니에요")
            if len(kept) >= MAX_CONDITIONS:
                raise Drop(LIMIT_EXCEEDED, "조건이 너무 많아요")
            if FIXED_MARK in str(rc.get("quote")):
                raise Drop(FIXED_FIELD, "코드가 이미 읽은 칸이에요")
            cond = make_condition(guide, {k: v for k, v in rc.items() if k not in ("free", "banner")})   # 자율 키워드와 배너 표시는 코드가 만들어요
            if any(cond == k for k in kept):
                raise Drop(DUPLICATE, "같은 조건이 두 번 나왔어요")
            kept.append(cond)
        except Drop as why:
            safe = rc if isinstance(rc, dict) else {}
            clip = lambda v: " ".join(v.split())[:200] if isinstance(v, str) else None     # 버린 목록도 글자로만, 짧게
            if len(dropped) < MAX_DROPPED:
                dropped.append({"code": why.code, "reason": str(why), "type": clip(safe.get("type")),
                                "label": clip(safe.get("label")), "quote": clip(safe.get("quote"))})
    blocks = apply_fixed(guide, kept, dropped, form)
    for cond in kept:            # 고정 칸 밖에서 AI가 뽑은 제목 키워드도 가이드 문장으로 기준을 정해요 (고정 칸은 코드가 읽은 기준)
        q = cond["guide_quote"]
        outside_blocks = cond.get("source") != "rule" and not any(q["start"] < be and bs < q["end"] for bs, be in blocks)
        if cond["type"] == "title_keyword" and outside_blocks:
            apply_title_rule(guide, cond)
        if cond["type"] == "keyword_count" and outside_blocks and not cond["params"].get("free"):
            apply_body_rule(guide, cond)
    apply_photo_range(guide, kept)
    shape = None if form == GENERAL else form if form in FORM_READERS else detect_form(guide)
    move_other_reviews(guide, kept)          # 블로그가 아닌 부분(방문 리뷰 등)의 조건은 원고 밖으로
    tidy_overlaps(kept, dropped)
    apply_photo_subject(kept)
    if DROP_SAME_LINE_JUDGMENT:
        drop_same_line_judgments(guide, kept, dropped)
    drop_noise_judgments(kept, dropped)
    visit_lines_outside(guide, kept)         # 방문 때 할 일 줄의 꼭 넣을 문구는 글 밖 조건으로 (협찬 바로잡기보다 먼저: "체험단"이 든 말이 많아요)
    fill_gaps(guide, kept, dropped)          # 협찬 문구 바로잡기 → 협찬 표시·글자 수 메우기 (코드가 가이드 원문에서)
    described_disclosure(guide, kept)        # "…임을 알려 주세요"의 조각은 글자 그대로 찾지 않아요
    conveyed_lines(guide, kept)              # "…강조"·"…어필"·"…소개" 줄은 꼭 넣을 문구가 아니라 판단 항목
    blocks = blocks + add_title_name(guide, kept, dropped)      # 제목에 상품명·가게 이름을 넣으라는 줄 (이름 자리 항목은 코드가 하나로)
    add_notices(guide, kept, dropped, blocks)
    gangnam_guideline_outside(guide, kept, shape)
    add_payback(guide, kept)                 # 사고 나서 돌려받는 캠페인이면 그 줄을 "원고 밖" 항목으로 (점검이 인용에서 알아봐요)
    add_no_cons(guide, kept)                 # 부정적인 내용을 막은 줄을 AI가 놓쳤으면 항목으로 (초안의 bans_cons가 봐요)
    add_contact(guide, kept)                 # 연락처를 소개해 달라는 줄을 AI가 놓쳤거나 같은 줄 규칙으로 버렸으면 항목으로 (2026-12-11)
    tidy_maps(kept)                          # 지도는 하나, 자리는 인용한 가이드 줄의 말로만
    kept.sort(key=lambda c: c["guide_quote"]["start"])     # 가이드에 나온 순서. 같은 자리는 LLM이 낸 순서
    for i, cond in enumerate(kept, 1):
        cond["id"] = f"c{i}"
    doc = {"version": VERSION}
    if guide_id:
        doc["guide_id"] = guide_id
    doc["platform"] = "reviewplace" if shape == "reviewplace" else None
    doc["campaign_type"] = check_campaign_type(guide, raw.get("campaign_type") if isinstance(raw, dict) else None)
    doc["ai_ban"] = ai_ban(guide, kept)    # 생성형 AI 금지: 가이드 문장과 AI가 뽑은 항목 가운데 하나라도 금지면 금지 (판단은 여기 한 곳)
    doc["conditions"] = kept
    return doc, dropped


def drop_counts(dropped: list[dict]) -> dict[str, int]:
    """버린 이유를 "이유 코드:조건 종류" → 개수로. 기록에 남겨도 되는 것만 담아요 (가이드 글과 AI가 쓴 글은 없어요)."""
    out: dict[str, int] = {}
    for d in dropped:
        kind = d.get("type") if d.get("type") in TYPES else "?"       # AI가 낸 종류는 아무 글자나 올 수 있어요
        key = f'{d.get("code") if d.get("code") in DROP_CODES else "?"}:{kind}'
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))


# ── 캐시 (개발용) ────────────────────────────────────────────────────────

def cache_dir_for(guide_file: Path) -> Path:
    """가이드 파일이 private 폴더 아래에 있으면 private 캐시를, 아니면 보통 캐시를 써요."""
    return PRIVATE_CACHE_DIR if "private" in Path(guide_file).resolve().parts else CACHE_DIR


def cache_path(cache_dir: Path, guide: str, form: str | None = None) -> Path:
    """열쇠는 AI에 실제로 가는 글(코드가 칸을 가린 글)과 모델·지시문 버전이에요. 가리는 코드가 바뀌면 다시 불러요 (2026-12-10 품질 점검)."""
    sent = build_request(guide, form)["messages"][0]["content"]
    key = hashlib.sha256("\n".join((model_name(), PROMPT_VERSION, sent)).encode("utf-8")).hexdigest()[:32]
    return Path(cache_dir) / f"{key}.json"


def cached(cache_dir: Path | None, guide: str, form: str | None = None) -> dict | None:
    if cache_dir is None:
        return None
    path = cache_path(cache_dir, guide, form)
    return json.loads(path.read_text(encoding="utf-8"))["raw"] if path.exists() else None


def extract(guide: str, *, llm=None, cache_dir: Path | None = None, guide_id: str | None = None, form: str | None = None):
    """가이드 원문 → (조건 목록, 버린 목록).

    같은 가이드·모델·프롬프트면 cache_dir의 결과를 쓰고 API를 다시 부르지 않아요.
    cache_dir가 없으면 아무것도 파일에 남기지 않아요.
    """
    raw = cached(cache_dir, guide, form)
    if raw is None:
        raw = llm(guide) if llm else call_llm(guide, form) if form else call_llm(guide)
        if cache_dir is not None:
            path = cache_path(cache_dir, guide, form)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"model": model_name(), "prompt": PROMPT_VERSION, "raw": raw},
                                       ensure_ascii=False, indent=2), encoding="utf-8")
    return build(guide, raw, guide_id, form)
