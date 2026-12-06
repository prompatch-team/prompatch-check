"""클릭(단계 코드 click: 제목·미리보기 첫 두 줄·대표 사진)의 코드 검사와 결과 조각. 2026-12-05에 ai/reader.py에서 옮겼어요 (하는 일은 그대로예요).

공통 함수와 낱말 목록은 common(ai/reader.py)에 있어요. 다른 단계도 쓰는 것이라 고칠 때는 공통 담당과 먼저 얘기해요.
"""
from __future__ import annotations

import re

from ... import draft
from ... import reader as common

# 가이드가 정한 자리 (제목, 첫 문단, 대표 사진). 잠그는 일은 common.locks가 해요
# ponytail: 가이드 줄의 낱말로만 봐요 (우리 기준). 돌려 말한 가이드는 놓쳐서 잠그지 못할 수 있어요. 놓치면 낱말을 늘려요
TITLE_LOCK = re.compile(r"제목\s*(?:은|는|:|：)?\s*(?:형식|양식|틀|예시|고정|그대로)|제목\s*[:：]\s*\S")
FIRST_LOCK = re.compile(r"(?:첫|도입)\s*(?:문단|부분|줄|문장|머리)|서두|도입부|맨\s*(?:위|앞)|최?상단")
COVER_LOCK = re.compile(r"대표\s*(?:사진|이미지)|썸네일|첫\s*(?:번째\s*)?(?:사진|이미지)|메인\s*(?:사진|이미지)")
PREVIEW_LINES = 2                         # 검색 결과 미리보기에 보이는 줄 수 (우리 기준)
SPONSOR_FULL = "협찬 문구가 미리보기 두 줄을 다 차지해요"
REPEAT_MAX = 2                           # 추천 제목에 같은 낱말은 두 번까지 (우리 기준)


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
    """미리보기에 보이는 AI 줄 (협찬 줄은 빼요). 가설 문장이 같은 이유를 고르는 데 써요."""
    return " ".join(x["text"] for x in (click.get("first_lines") or {}).get("lines", []) if x["from"] == "guess")   # 미리보기 칸이 없던 옛 결과도 받아요


def too_many(title: str) -> str | None:
    """제목에 세 번 넘게 나오는 낱말 (제품 이름·키워드 안에 든 것도 세요)."""
    flat = common.squeeze(draft.unmark(title))
    return next((w for w in dict.fromkeys(draft.title_words(title)) if flat.count(w) > REPEAT_MAX), None)


def tidy_title(text: str, ctx: common.Ctx) -> str:
    """초안 제목처럼 뒤에 또 나온 낱말을 지워요. 첫 키워드와 제품 이름은 쪼개지 않아요."""
    names = [n for n in ((ctx.words[0]["word"] if ctx.words else ""), ctx.product) if n]
    return draft.dedupe_title(text, names)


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
    for where, text in [("title", "" if ctx.locked["title"] else data.get("title") or ""), *(("first_lines", x) for x in ai_lines(data, ctx))]:
        if common.who_guess(text, ctx):
            out.append(f"{common.FACT}{where}에 가이드에 없는 나이·성별 말이 있어요: 빼 주세요")
    return out


def check_title_and_cover(data: dict, ctx: common.Ctx) -> list[str]:
    """제목의 낱말 반복, 대표 사진의 얼굴·피부·전후 장면."""
    out = []
    title = data.get("title") or ""
    word = None if ctx.locked["title"] else too_many(title)
    if word:
        out.append(f"title에 '{word}'{common.josa(word, '이가')} 세 번 넘게 나와요: 두 번까지만 써 주세요")
    scene = None if ctx.locked["cover"] else draft.PRIVATE_SCENE.search(data.get("cover_photo") or "")
    if scene:
        out.append(f"{common.FACT}cover_photo에 얼굴·피부·전후 장면이 있어요 ({scene.group()}): 다른 장면으로 써 주세요")
    return out


def check_keyword(data: dict, ctx: common.Ctx) -> list[str]:
    """제목에 키워드가 하나도 없을 때."""
    out = []
    title = data.get("title") or ""
    if not ctx.locked["title"] and ctx.words and title and not any(common.squeeze(w["word"]) in common.squeeze(title) for w in ctx.words):
        out.append(f"title에 키워드가 없어요. '{ctx.words[0]['word']}'를 그대로 넣어 주세요")
    return out


def build(data: dict, ctx: common.Ctx) -> dict:
    """AI 답 → 결과의 click. 제목과 대표 사진은 common.slot이, 미리보기는 preview가 만들어요."""
    click = {"title": common.slot(data.get("title") or "", ctx, ctx.locked["title"], title=True),
             "first_lines": preview(data, ctx),
             "cover_photo": common.slot("" if draft.PRIVATE_SCENE.search(data.get("cover_photo") or "") else data.get("cover_photo") or "",
                                        ctx, ctx.locked["cover"], mark=False)}
    return click
