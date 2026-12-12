"""클릭(단계 코드 click: 제목·미리보기 첫 두 줄·대표 사진)의 코드 검사와 결과 조각. 2026-12-05에 packages/reader/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(packages/reader/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

import re

from packages.checker import engine as rules
from packages.draft import draft
from ... import reader as common
from ..usp import own as usp_own

# 가이드가 정한 자리 (제목, 첫 문단, 대표 사진). 잠그는 일은 common.locks가 해요
# 제목은 점검기의 title_lock 한 곳에서 봐요 (2026-12-10: 초안·점검과 같은 답). 이 이름은 옛 import를 위해 남겨 둬요
# ponytail: 첫 문단·대표 사진은 가이드 줄의 낱말로만 봐요 (우리 기준). 돌려 말한 가이드는 놓쳐서 잠그지 못할 수 있어요. 놓치면 낱말을 늘려요
TITLE_LOCK = rules.TITLE_LOCK
FIRST_LOCK = re.compile(r"(?:첫|도입)\s*(?:문단|부분|줄|문장|머리)|서두|도입부|맨\s*(?:위|앞)|최?상단")
COVER_LOCK = re.compile(r"대표\s*(?:사진|이미지)|썸네일|첫\s*(?:번째\s*)?(?:사진|이미지)|메인\s*(?:사진|이미지)")
PREVIEW_LINES = 2                         # 검색 결과 미리보기에 보이는 줄 수 (우리 기준)
SPONSOR_FULL = "협찬 문구가 미리보기 두 줄을 다 차지해요"
REPEAT_MAX = 2                           # 추천 제목에 같은 낱말은 두 번까지 (우리 기준)
TITLES_MAX = 3                           # 추천 제목은 세 개를 보여 주고 블로거가 하나 골라요 (2026-12-06 밤 카티 결정)
# 제목에 쓰지 않는 말 (2026-12-06 밤 카티 결정): 체중 감소, 몸의 기능이 바뀐다는 말, 약과 견주는 말.
# 병·치료·피부 재생 같은 말은 공통 검사(common.bad_words: 효능, 병)가 이미 봐요. 여기는 거기에 없는 것만 더해요
# ponytail: 낱말 무늬예요 (우리 기준). 돌려 말한 것("옷이 헐렁해졌어요")은 놓쳐요. 놓치는 것이 보이면 낱말을 늘려요
BODY_CHANGE = re.compile(r"몸무게|감량|뱃살|다이어트|군살|콜레스테롤|개선|키\s*성장|(?:기능|수치|시력|기억력|체력)\s*(?:이|가)?\s*(?:좋아|향상|강화|올라|내려|돌아)"
                         r"|약\s*(?:보다|대신|처럼|만큼|없이|못지)|병원\s*(?:대신|안\s*가)")
# 고칠 자리로 표시하는 기간·횟수·숫자 (가이드·키워드·제품 이름에 없는 것만). 한글로 쓴 수는 흔한 것만 봐요
COUNTED = re.compile(r"\d[\d,.]*\s?(?:개월|주일|시간|[가-힣%])?|(?:한|두|세|네|몇|반)\s?(?:달|번|주|해|차례|통|병)|일주일|이틀|사흘|보름|며칠|매일")


def ai_lines(data: dict, ctx: common.Ctx) -> list[str]:
    """AI가 쓴 미리보기 줄 가운데 쓸 것 (협찬 줄 다음 남은 줄 수만큼). 첫 문단이 잠겼으면 없어요."""
    if ctx.locked["first"]:
        return []
    # AI가 협찬 줄을 따라 쓰거나 바꿔 써도 버려요: 협찬 줄은 코드가 넣은 것 하나뿐이에요 (실제 AI가 자주 그대로 옮겼어요, 2026-12-05)
    lines = [x for x in data.get("first_lines") or [] if isinstance(x, str) and x.strip() and not draft.SPONSOR_WORDS.search(x)]
    # 줄이 남으면 고를 이유 낱말이 든 줄부터 써요 ("확인해 보세요" 줄을 먼저 쓰고 이유 줄을 버렸어요, 2026-12-06 실제 AI)
    keys = set().union(*(common.stems(r.get("text") or "", ctx) for r in data.get("reasons") or [] if isinstance(r, dict)))
    lines.sort(key=lambda x: not common.stems(x, ctx) & keys)
    return lines[: ctx.free_lines]


def preview_text(click: dict) -> str:
    """미리보기에 보이는 AI 줄 (협찬 줄은 빼요)."""
    return " ".join(x["text"] for x in (click.get("first_lines") or {}).get("lines", []) if x["from"] == "guess")   # 미리보기 칸이 없던 옛 결과도 받아요


def click_text(click: dict) -> str:
    """추천 제목들과 미리보기 AI 줄 (#180). 가설 문장이 같은 이유를 고르고, 단계가 어긋나는지 보는 데 써요. 잠긴 자리는 비어 있어요."""
    titles = [t["text"] for t in click.get("titles") or []] or [click["title"]["text"] or ""]
    return " ".join([*titles, preview_text(click)]).strip()


# 미리보기에 고를 이유 (#180, 2026-12-08 카티 결정): 협찬 줄 다음 AI 줄에 가설이 고를 고를 이유의 낱말이 없으면 까닭을 붙여 한 번 다시 불러요.
# 그래도 없으면 받은 줄을 그대로 쓰고 미리보기 칸 아래에 알려요 (못 넘은 기준으로 세지 않아요: common.build가 이 까닭은 빼요)
PREVIEW_REASON = "미리보기 고를 이유"
PREVIEW_REASON_NOTE = "미리보기에 고를 이유가 안 보여요. 직접 봐 주세요"


def missing_reason(data: dict, ctx: common.Ctx, reasons: list[dict]) -> str | None:
    """미리보기 AI 줄에 없는 고를 이유 (가설과 같은 이유: 결과의 맨 앞 이유). reasons는 결과에 남는 것(USP가 정한 차례)이에요.
    줄이 없거나 첫 문단이 잠기면 None.
    ponytail: 낱말 앞 두 글자가 겹치는지만 봐요 (우리 기준). 돌려 말한 이유는 없다고 볼 수 있어요"""
    lines = ai_lines(data, ctx)
    if not lines or not reasons:
        return None
    lead = common.lead_reason(reasons)
    return None if common.stems(" ".join(lines), ctx) & common.stems(lead["text"], ctx) else lead["text"]


def check_preview_reason(data: dict, ctx: common.Ctx, reasons: list[dict]) -> list[str]:
    reason = missing_reason(data, ctx, reasons)
    return [f"first_lines에 {PREVIEW_REASON} '{common.cut(reason, 40)}'{common.josa(common.cut(reason, 40), '이가')} 안 보여요: 그 이유가 보이게 다시 써 주세요"] if reason else []


def too_many(title: str) -> str | None:
    """제목에 세 번 넘게 나오는 낱말 (제품 이름·키워드 안에 든 것도 세요)."""
    flat = common.squeeze(draft.unmark(title))
    return next((w for w in dict.fromkeys(draft.title_words(title)) if flat.count(w) > REPEAT_MAX), None)


RECEIVED_MAX = 6                         # AI가 더 줘도 여기까지만 봐요 (걸린 제목과 넘치는 질문형을 빼고 셋을 채우려고)


def is_question(title: str) -> bool:
    return "?" in title or "？" in title


TITLES_ASKED = 4                         # AI에는 넷을 받아요 (2026-12-06 밤 카티 결정): 보통 제목 셋과 질문형 하나. 화면에는 셋을 골라 보여 줘요
# 질문형이 가이드의 사실을 물었는지 볼 때 세지 않는 낱말: 어느 가이드에나 있는 말이에요
# ponytail: 낱말 목록이에요 (우리 기준). 가이드에 있는 낱말이 하나라도 있으면 통과라서, 사실을 묻지 않아도 넘어가는 물음이 있어요. 보이면 낱말을 늘려요
GENERIC = {"후기", "리뷰", "방문", "방문기", "체험", "체험단", "제품", "사용", "사진", "추천", "솔직", "느낌", "이야기", "정리", "기록", "블로그", "포스팅", "작성", "소개", "정보",
           "보니", "어떤", "어떻게", "무엇", "정말", "진짜", "과연", "얼마나", "직접", "실제", "실제로", "내용", "장점", "특징", "이유", "매력"}


def vague_question(title: str, ctx: common.Ctx) -> bool:
    """두루뭉술한 질문형 (2026-12-06 밤 카티 결정): 물음인데 숫자도 없고, 가이드에 있는 낱말(제목에 꼭 넣을 키워드와 제품 이름 말고)도 없어요."""
    if not is_question(title):
        return False
    # 키워드와 제품 이름은 사실이 아니에요: 메인 키워드뿐 아니라 가이드의 다른 키워드와 그 안의 낱말("아침 선식"의 "선식")도 세지 않아요
    keys = [w for c in ctx.conditions.get("conditions") or [] if c.get("type") in ("title_keyword", "keyword_count")
            for w in (c.get("params") or {}).get("keywords") or [] if isinstance(w, str)]
    names = [ctx.product, *keys, *(w for g in title_musts(ctx) for w in g)]
    rest = title
    for name in sorted(filter(None, names), key=len, reverse=True):
        rest = rest.replace(name, " ")
    skip = GENERIC | {w for name in names for w in draft.title_words(name or "")}
    guide = common.squeeze(ctx.guide + "".join(row for _, rows in ctx.own for row in rows))      # 블로거가 알려 준 사실을 물어도 돼요 (다시 보기)
    return not (re.search(r"\d", rest) or any(w not in skip and w in guide for w in draft.title_words(rest)))


def titles_of(data: dict, most: int = TITLES_ASKED) -> list[str]:
    """AI가 쓴 추천 제목들: title이 첫째, more_titles가 그다음 (모두 네 개까지). 옛 답에는 title 하나뿐이에요."""
    more = data.get("more_titles")
    return [t for t in [data.get("title"), *(more if isinstance(more, list) else [])] if isinstance(t, str) and t.strip()][:most]


def title_musts(ctx: common.Ctx) -> list[list[str]]:
    """제목에 꼭 넣을 키워드 묶음. 초안과 같은 함수예요 (draft.title_musts. 2026-12-08: 가이드에 키워드가 없으면 블로거 키워드, 없으면 제품 이름)."""
    return draft.title_musts(ctx.conditions, [w["word"] for w in ctx.words if w.get("source") == "blogger"], ctx.product)


def title_problem(text: str, data: dict, ctx: common.Ctx) -> str | None:
    """추천 제목 하나가 걸린 규칙 (AI에 그대로 줄 까닭. 없으면 None): 메인 키워드, 가이드에 없는 서브 키워드, 몸이 바뀐다는 말."""
    flat = common.squeeze(text)
    gone = next((g for g in title_musts(ctx) if not any(common.squeeze(w) in flat for w in g)), None)
    if gone and len(gone) > 1:      # 여럿 가운데 하나: 고를 수 있는 것을 모두 알려 줘요 (제품 이름과 비슷한 키워드를 제품 이름으로 바꿔 쓰는 일이 있어요)
        return "title마다 " + ", ".join(f"'{w}'" for w in gone) + " 가운데 하나를 글자 그대로 넣어 주세요 (비슷한 말이나 제품 이름으로 바꿔 쓰지 마세요)"
    if gone:
        return (f"title마다 메인 키워드 '{gone[0]}'{common.josa(gone[0], '을를')} 글자 그대로 넣어 주세요"
                + (": 다른 키워드 바로 옆에 붙이지 말고 문장의 다른 자리에 넣어요" if len(title_musts(ctx)) > 1 else ""))
    known = common.squeeze(ctx.known)
    new = next((k for k in data.get("sub_keywords") or [] if isinstance(k, str) and k.strip() and common.squeeze(k) in flat and common.squeeze(k) not in known), None)
    if new:
        return f"title에 넣은 서브 키워드 '{common.cut(new, 30)}'{common.josa(common.cut(new, 30), '은는')} 가이드에 없어요: 가이드에 있는 말만 서브 키워드로 써 주세요"
    if BODY_CHANGE.search(ctx.without_names(text)):
        return f"{common.FACT}title에 몸이 바뀐다는 말이나 약과 견주는 말이 있어요: 빼고 다시 써 주세요"
    return None


def title_marks(text: str, data: dict, ctx: common.Ctx) -> list[dict]:
    """제목에서 블로거가 고칠 자리 [{start, end}] (end는 포함하지 않아요): 가이드에 없는 기간·횟수·숫자와, AI가 지어냈다고 적은 말(guesses).
    둘 다 없는데 경험·평가 말이 있으면 제목 전체예요 (초안 제목의 [예시]와 같은 생각)."""
    masked = text
    for name in sorted([ctx.product, *(w["word"] for w in ctx.words)], key=len, reverse=True):      # 제품 이름·키워드 안의 숫자는 가이드가 정한 말이에요
        if name:
            masked = masked.replace(name, "\0" * len(name))
    known = common.squeeze(ctx.known)
    spans = [(m.start(), m.end() - (len(m.group()) - len(m.group().rstrip()))) for m in COUNTED.finditer(masked) if common.squeeze(m.group()) not in known]
    for g in data.get("guesses") or []:
        at = text.find(g.strip()) if isinstance(g, str) and g.strip() and common.squeeze(g) not in known else -1
        if at >= 0:
            spans.append((at, at + len(g.strip())))
    if not spans and common.is_example(ctx.without_names(text)):
        spans = [(0, len(text))]
    out: list[list[int]] = []
    for a, b in sorted(spans):                         # 겹치거나 맞닿은 자리는 하나로
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [{"start": a, "end": b} for a, b in out]


# 메인 키워드를 제목 끝에 덩그러니 이어 붙인 꼴 (2026-12-11): 키워드가 맨 끝이고 바로 앞이 구분 기호이거나 문장이 이미 끝났을 때만이에요 (좁게. 우리 기준).
# 까닭을 붙여 한 번 다시 부르고(check_tacked), 그래도 그러면 그 제목을 빼요. 빼서 셋 밑으로 줄면 그대로 둬요 (recommended)
TACKED = "이어 붙이지"
TACK_BEFORE = re.compile(r"(?:[,·|/\-–—]|(?:요|니다|[었았했였]다|한다)[.!?~]*|[!?])$")


def tacked(text: str, ctx: common.Ctx) -> str | None:
    """제목 끝에 이어 붙인 메인 키워드 (없으면 None)."""
    text = (text or "").rstrip()
    for w in sorted({w for g in title_musts(ctx) for w in g if w}, key=len, reverse=True):
        if text.endswith(w) and TACK_BEFORE.search(text[:-len(w)].rstrip()):
            return w
    return None


def stuck(text: str, ctx: common.Ctx) -> bool:
    """가이드 키워드 둘이 띄어쓰기나 쉼표만 사이에 두고 나란히 붙은 제목 (2026-12-11 카티 결정: 키워드를 이어 붙인 꼴).
    초안 점검과 같은 함수예요 (draft.stuck_keywords). 키워드 + 가게 이름은 기본 틀이라 보지 않아요."""
    words = {w for g in title_musts(ctx) for w in g} | {w for c in ctx.conditions.get("conditions") or [] if c.get("type") == "title_keyword"
                                                      for w in (c.get("params") or {}).get("keywords") or [] if isinstance(w, str) and not draft.blank_word(w)}
    return draft.stuck_keywords(text, sorted(words - {ctx.product}))


def check_tacked(data: dict, ctx: common.Ctx) -> list[str]:
    """보여 줄 추천 제목에 이어 붙인 꼴이 남았을 때만 다시 불러요. 다시 부르기만 하고 못 넘은 기준으로 세지 않아요 (reader.build)."""
    shown = [] if ctx.locked["title"] else recommended(data, ctx)
    if not any(tacked(t["text"], ctx) or stuck(t["text"], ctx) for t in shown):
        return []
    return [f"title 끝에 메인 키워드를 구분 기호나 끝난 문장 뒤에 {TACKED} 마세요. 키워드 둘을 띄어쓰기나 쉼표만 두고 나란히 붙이지도 마세요: "
            "키워드마다 문장의 다른 자리에 넣어 한 문장으로 써 주세요"]


def recommended(data: dict, ctx: common.Ctx) -> list[dict]:
    """추천 제목 [{text, marks}] (세 개까지). 걸린 제목은 빼요. 제품 사실의 숫자(값·용량)와 지어낸 지역 이름은 빈칸으로, 기간·횟수는 고칠 자리로 둬요.
    반복 낱말은 지우지 않아요 (2026-12-06 밤 카티 결정: 지워서 어색해지는 것보다 반복이 나아요). 두 번까지는 그대로 두고, 세 번 넘으면 그 제목을 빼요 (too_many)."""
    out: list[dict] = []
    for raw in titles_of(data, RECEIVED_MAX):
        # 끝에 괄호나 구분 기호로 덧붙인 키워드는 떼요 (2026-12-11 카티 결정. 떼도 메인 키워드가 모두 있을 때만)
        text = draft.untack(draft.blank_facts(draft.blank_regions(common.cut(raw, 180), ctx.known), ctx.known), title_musts(ctx), ctx.conditions)
        if (not text or common.bad_words(text, ctx) or common.who_guess(text, ctx) or too_many(text) or title_problem(text, data, ctx)
                or draft.title_banned(text, ctx.conditions)      # 가이드의 금지어 (고른 제목이 초안 제목이 돼서 같이 봐요)
                or vague_question(text, ctx)      # 두루뭉술한 질문형은 보통 제목이 모자라도 쓰지 않아요: 그럴 때는 둘만 보여 줘요 (2026-12-06 밤 카티 결정)
                or any(common.squeeze(text) == common.squeeze(t["text"]) for t in out)):
            continue
        out.append({"text": text, "marks": title_marks(text, data, ctx)})
    # 키워드를 끝에 이어 붙이거나 나란히 붙인 제목은 빼요. 셋 밑으로 줄면 빼지 않고 뒤로 보내요: 고르지 않았을 때의 제목(첫째)이 초안 제목이에요 (2026-12-11)
    clean = [t for t in out if not tacked(t["text"], ctx) and not stuck(t["text"], ctx)]
    return shown(clean if len(clean) >= TITLES_MAX else clean + [t for t in out if t not in clean])


def shown(out: list[dict]) -> list[dict]:
    """보여 줄 제목 셋 고르기 (앞에 있는 것부터)."""
    # 질문형은 하나만 남겨 맨 뒤(셋째)에 둬요 (2026-12-06 밤 카티 결정. 실제 AI가 질문형을 둘 쓰거나 첫째에 쓰기도 해요).
    # 나머지 자리는 보통 제목으로 채우고, 보통 제목이 모자랄 때만 받은 질문형을 그대로 더 써요. 고르지 않았을 때의 제목(첫째)은 보통 제목이에요
    asks = [t for t in out if is_question(t["text"])]
    plain = [t for t in out if not is_question(t["text"])]
    picked = plain[:TITLES_MAX - 1 if asks else TITLES_MAX]
    spare = asks[1:][:TITLES_MAX - len(picked) - len(asks[:1])]
    return picked + spare + asks[:1]


def first_of(titles: list[dict]) -> dict:
    """추천 제목의 첫째로 만든 click.title. 고칠 자리가 있으면 [예시]로 시작해요."""
    return {"text": (common.EXAMPLE if titles[0]["marks"] else "") + titles[0]["text"], "locked": False, "source": "guess", "note": None}


def keys_of(fresh: list[str], old: list[str], ctx: common.Ctx) -> set[str]:
    """새로 들어온 고를 이유를 제목에서 알아볼 낱말: 어느 제목에나 있는 키워드·제품 이름과 지난 이유의 낱말은 빼요 (메모 대조와 같은 열쇠)."""
    words = lambda rows: set().union(*map(usp_own.words, rows))
    said = words(fresh) - words([ctx.product, *(w["word"] for w in ctx.words), *(w for g in title_musts(ctx) for w in g)])
    return said - words(old) or said


def shows(title: str, keys: set[str]) -> bool:
    return bool(usp_own.words(title) & keys)


def merge(old: list[dict], new: list[dict], keys: set[str]) -> list[dict]:
    """다시 보기의 추천 제목 (2026-12-12 카티 결정): 새로 받은 것을 쓰고, 새 이유가 보이는 제목을 앞에 둬요. 모자라면 지난 제목으로 채워요.
    블로거가 고르거나 고친 제목을 그대로 두는 일은 화면이 해요 (apps/web-legacy/app.js의 keepTitle. 서버는 무엇을 골랐는지 몰라요)."""
    new = sorted(new, key=lambda t: not shows(t["text"], keys))
    return shown(new + [t for t in old if all(common.squeeze(t["text"]) != common.squeeze(n["text"]) for n in new)])


# 블로거가 고르거나 고친 제목을 다시 볼 때의 화면 말 (이름, 상태, 설명). 상태는 고칠 것(missing) 또는 직접 볼 것(hold)이에요
RECHECK_SAY = {
    "denial": ("제목의 대가를 받지 않았다는 말", "missing", "협찬 글 제목에 쓰면 안 되는 말이 있어요. 빼 주세요."),
    "efficacy": ("제목의 효능을 단정하는 말", "missing", "제목에 효능을 단정하는 말이 있어요. 빼 주세요."),
    "disease": ("제목의 병이나 치료를 말하는 표현", "missing", "제목에 병이나 치료를 말하는 표현이 있어요. 빼 주세요."),
    "body": ("제목의 몸이 바뀐다는 말", "missing", "제목에 몸이 바뀐다는 말이나 약과 견주는 말이 있어요. 빼 주세요."),
    "bait": ("제목의 과장해 보이는 말", "hold", "제목에 과장해 보일 수 있는 말이 있어요. 이 기준은 우리 기준이에요."),
    "benefit": ("제목의 가이드에 없는 혜택", "hold", "제목에 가이드에 없는 혜택 말이 있어요. 맞는지 봐 주세요."),
}


def recheck(title: str, ctx: common.Ctx) -> list[dict]:
    """고르거나 고친 제목 하나를 코드로 다시 봐요 (2026-12-06 밤 카티 결정. AI를 부르지 않아요): 메인 키워드, 막는 말, 가이드의 금지어.
    돌려주는 것은 [{code, label, status, note}]이고 걸린 것이 없으면 빈 목록이에요."""
    out, flat = [], common.squeeze(title)
    # 가이드가 제목에 넣으라고 한 키워드인지 (title_musts와 같은 눈으로 봐요). 아니면 메인 키워드는 우리 기준이라 직접 볼 것이에요
    by_guide = any((c.get("params") or {}).get("keywords") and (c.get("type") == "title_keyword" or (c.get("type") == "keyword_count"
                   and (c.get("params") or {}).get("scope") in draft.TITLE_SCOPES)) for c in ctx.conditions.get("conditions") or [])
    for group in title_musts(ctx):
        if not any(common.squeeze(w) in flat for w in group):
            out.append({"code": "keyword", "label": "제목 키워드", "status": "missing" if by_guide else "hold",
                        "note": f"제목에 '{group[0]}'{common.josa(group[0], '이가')} 없어요. 넣어 주세요." + ("" if by_guide else " 이 기준은 우리 기준이에요.")})
    for code in (common.bad_words(title, ctx), "body" if BODY_CHANGE.search(ctx.without_names(title)) else None):
        if code in RECHECK_SAY:
            label, status, note = RECHECK_SAY[code]
            out.append({"code": code, "label": label, "status": status, "note": note})
    out += [{"code": "banned", "label": common.cut("제목의 " + r["label"], 80), "status": "missing", "note": common.cut(r["note"], 300)}
            for r in draft.title_banned_rows(title, ctx.conditions)]
    return out


def preview(data: dict, ctx: common.Ctx) -> dict:
    """미리보기 첫 두 줄: 협찬 줄(코드, 가이드 문구 그대로 또는 고정 문구) + AI가 쓴 나머지 줄. 검사에 걸리거나 해요체가 아닌 줄은 빼요."""
    if ctx.locked["first"]:
        return {"lines": [], "locked": True, "note": ctx.locked["first"]}
    lines = [{"text": s[:300], "from": "guide" if s != draft.DISCLOSURE_EXAMPLE else "fixed"} for s in ctx.sponsor]
    for raw in ai_lines(data, ctx):
        text = ctx.blank(common.cut(raw, 80))
        if text and common.haeyo(text) and not common.bad_words(text, ctx) and not common.who_guess(text, ctx):
            lines.append({"text": (common.EXAMPLE if common.is_example(ctx.without_names(text)) else "") + text, "from": "guess"})
    note = SPONSOR_FULL if not ctx.free_lines else None if len(lines) == PREVIEW_LINES else "알맞은 둘째 줄을 만들지 못했어요. 직접 써 주세요"
    return {"lines": lines, "locked": False, "note": note}


# 아래 check_* 는 common.problems가 정해진 차례로 불러요 (맨 앞 까닭이 화면 말이 돼서 차례가 곧 결과예요)
def check_who(data: dict, ctx: common.Ctx) -> list[str]:
    """제목과 미리보기 줄에 든 가이드에 없는 나이·성별 말."""
    out = []
    for where, text in [*(("title", t) for t in ([] if ctx.locked["title"] else titles_of(data))), *(("first_lines", x) for x in ai_lines(data, ctx))]:
        if common.who_guess(text, ctx):
            out.append(f"{common.FACT}{where}에 가이드에 없는 나이·성별 말이 있어요: 빼 주세요")
    return out


def check_title_and_cover(data: dict, ctx: common.Ctx) -> list[str]:
    """제목의 낱말 반복, 대표 사진의 얼굴·피부·전후 장면."""
    out = []
    word = None if ctx.locked["title"] else next((w for w in map(too_many, titles_of(data)) if w), None)
    if word:
        out.append(f"title에 '{word}'{common.josa(word, '이가')} 세 번 넘게 나와요: 두 번까지만 써 주세요")
    scene = None if ctx.locked["cover"] else draft.PRIVATE_SCENE.search(data.get("cover_photo") or "")
    if scene:
        out.append(f"{common.FACT}cover_photo에 얼굴·피부·전후 장면이 있어요 ({scene.group()}): 다른 장면으로 써 주세요")
    return out


def check_keyword(data: dict, ctx: common.Ctx) -> list[str]:
    """추천 제목마다: 메인 키워드가 없을 때, 가이드에 없는 서브 키워드를 넣었을 때, 몸이 바뀐다는 말이 있을 때 (2026-12-06 밤 카티 결정)."""
    if ctx.locked["title"]:
        return []
    if len(recommended(data, ctx)) >= TITLES_MAX:      # 넷을 받아 셋을 채웠으면 걸린 하나 때문에 다시 부르지 않아요 (걸린 제목은 빠져요)
        return []
    return list(dict.fromkeys(p for p in (title_problem(t, data, ctx) for t in titles_of(data)) if p))


# 질문·의문형 (2026-12-06 밤 카티 결정): 추천 제목 셋 가운데 하나는 가이드에 있는 사실을 물음으로 바꾼 제목이에요.
# 없으면 까닭을 붙여 한 번 다시 불러요. 그래도 없으면 받은 제목을 그대로 써요 (못 넘은 기준으로 세지 않아요: common.build가 이 까닭은 빼요).
# 메인 키워드, 막는 말, 고칠 자리 표시는 다른 추천 제목과 같은 검사를 그대로 지나요
ASK_QUESTION = "질문형"


PRESS = "기자단"


def check_press(data: dict, ctx: common.Ctx) -> list[str]:
    """기자단인데 제목·미리보기·대표 사진이 다녀온 글·써 본 글처럼 읽힐 때 (2026-12-10 감사). 다시 부르기만 해요 (reader.build가 failed에서 빼요).
    초안은 그런 고른 제목을 쓰지 않아요 (draft.make)."""
    if ctx.conditions.get("campaign_type") != PRESS:
        return []
    titles = [] if ctx.locked["title"] else titles_of(data)
    rest = [*ai_lines(data, ctx), data.get("cover_photo") if isinstance(data.get("cover_photo"), str) else ""]
    if any(draft.PRESS_TITLE.search(t) for t in titles) or any(draft.PRESS_EXPERIENCE.search(t) for t in rest if t):
        return [f"{PRESS} 캠페인이에요: 제목·first_lines·cover_photo를 다녀오거나 써 본 글처럼 쓰지 말고(방문기, 후기, 직접, 써 본 같은 말 없이) 받은 자료로 소개하는 말로 다시 써 주세요"]
    return []


def check_question(data: dict, ctx: common.Ctx) -> list[str]:
    """제목을 여럿 받았는데 물음표가 든 제목이 하나도 없을 때. 가이드가 제목을 정했거나 제목이 하나뿐인 답(옛 답)은 보지 않아요."""
    titles = titles_of(data)
    if ctx.locked["title"] or len(titles) < 2 or any(is_question(t) for t in titles):
        return []
    return [f"more_titles의 마지막 title은 {ASK_QUESTION}으로 써 주세요: 가이드에 있는 사실 하나를 물음으로 바꾸고 물음표로 끝내요"]


def build(data: dict, ctx: common.Ctx, reasons: list[dict] | None = None) -> dict:
    """AI 답 → 결과의 click. 제목과 대표 사진은 common.slot이, 미리보기는 preview가 만들어요.
    reasons(결과에 남는 것)를 주면 미리보기에 고를 이유가 없을 때 칸 아래에 알려요 (#180)."""
    # 추천 제목 셋 (2026-12-06 밤): title은 그 가운데 첫째예요 (옛 화면과 초안 요청이 읽는 칸). 고칠 자리가 있으면 [예시]로 시작해요
    titles = [] if ctx.locked["title"] else recommended(data, ctx)
    first = (first_of(titles) if titles
             else common.slot("", ctx, ctx.locked["title"], title=True))
    lines = preview(data, ctx)
    if lines["note"] is None and any(x["from"] == "guess" for x in lines["lines"]) and missing_reason(data, ctx, reasons or []):
        lines["note"] = PREVIEW_REASON_NOTE
    click = {"title": first, "titles": titles,
             "first_lines": lines,
             "cover_photo": common.slot("" if draft.PRIVATE_SCENE.search(data.get("cover_photo") or "") else data.get("cover_photo") or "",
                                        ctx, ctx.locked["cover"], mark=False)}
    return click
