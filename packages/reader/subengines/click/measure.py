"""클릭이 다른 단계와 맞물리는지 재요: python -m packages.reader.subengines.click.measure [--answers 폴더]

AI를 부르지 않아요. python -m packages.reader.subengines click과 같은 사례(지어낸 가이드 + 저장한 AI 답)를 독자 엔진에 다시 넣고 세요.
정답지 없이 코드로 셀 수 있는 값만 봐요. 낱말이 겹치는지만 봐서 뜻이 같은지는 몰라요 (우리 기준).
- 이유 보임: 미리보기의 AI 줄에 고를 이유(결과의 reasons) 낱말이 든 사례 / AI 줄이 있는 사례
- 가설≠미리보기: 가설 문장의 고를 이유 낱말이 미리보기 AI 줄에 없는 사례
- 가설 독자≠이유: 가설의 이유는 첫 독자와 겹치는 낱말이 없는데 다른 이유는 겹치는 사례
- 사진≠가설: 대표 사진 장면에 가설 문장의 고를 이유 낱말이 없는 사례 (잠긴 자리는 빼요)
- 가설 깨진 말: 가설 문장이 "…을 검색창에", "…미리 검색해", "…봐요 검색창에"처럼 끊긴 사례
- 빈 자리: 잠기지 않았는데 대표 사진이 비었거나, 쓸 줄이 있는데 미리보기 AI 줄이 없는 사례
"""
import argparse
import re
import sys
from pathlib import Path

from ... import reader as common
from ..__main__ import SAMPLES, cases, replay
from . import checks

BROKEN = re.compile(r"(?:[을를요]|미리|먼저) (?:검색창에|검색해 볼)")
READER_KEYS = ("who", "situation", "wants", "alternative")


def hypo_reason(out: dict) -> dict | None:
    """가설 문장에 들어간 고를 이유 (문장에 글자가 든 것)."""
    sentence = out["hypothesis"]["sentence"] or ""
    return next((u for u in out["reasons"] if sentence and common.as_reason(u["text"]) in sentence), None)


def score(out: dict, ctx: common.Ctx) -> dict:
    """사례 하나의 값 (해당 없으면 None)."""
    line = checks.preview_text(out["click"])
    words = common.stems(line, ctx)
    reason = hypo_reason(out)
    shown = any(words & common.stems(u["text"], ctx) for u in out["reasons"]) if line else None
    off = None if not (line and reason) else not (words & common.stems(reason["text"], ctx))
    apart = None
    if reason and out["readers"]:
        mine = common.stems(" ".join(out["readers"][0][k] for k in READER_KEYS), ctx)
        apart = not (mine & common.stems(reason["text"], ctx)) and any(mine & common.stems(u["text"], ctx) for u in out["reasons"])
    cover = out["click"]["cover_photo"]["text"]
    photo = None if not (cover and reason) else not (common.stems(cover, ctx) & common.stems(reason["text"], ctx))
    ctx_free = 0 if ctx.locked["first"] else ctx.free_lines
    empty = (not cover and not ctx.locked["cover"]) or bool(ctx_free and not line)
    sentence = out["hypothesis"]["sentence"]
    return {"empty": empty, "shown": shown, "off": off, "apart": apart, "photo": photo, "broken": None if not sentence else bool(BROKEN.search(sentence))}


def measure(answers: Path) -> list[str]:
    lines, rows = [], []
    for stem, guide, conditions, data in cases(answers):
        s = score(replay(conditions, guide, data), common.Ctx(conditions, {"guide_text": guide}))
        rows.append(s)
        lines.append(f"── {stem}: 이유 보임 {s['shown']} · 가설≠미리보기 {s['off']} · 가설 독자≠이유 {s['apart']} · 사진≠가설 {s['photo']} · 가설 깨진 말 {s['broken']} · 빈 자리 {s['empty']}")
    if not rows:
        return []
    n = lambda k, v=True: sum(r[k] is v for r in rows)
    return [*lines, f"click 맞물림: 사례 {len(rows)}개 · 미리보기에 이유 보임 {n('shown')}/{n('shown') + n('shown', False)}개"
                    f" · 가설≠미리보기 {n('off')}개 · 가설 독자≠이유 {n('apart')}개 · 사진≠가설 {n('photo')}개 · 가설 깨진 말 {n('broken')}개 · 빈 자리 {n('empty')}개"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m packages.reader.subengines.click.measure", description="클릭이 다른 단계와 맞물리는지 재요 (AI를 부르지 않아요)")
    parser.add_argument("--answers", type=Path, default=SAMPLES / "answers", help="저장한 AI 답 폴더 (기본: samples/reader/answers)")
    lines = measure(parser.parse_args(argv).answers)
    print("\n".join(lines) if lines else "저장한 답이 없어요")
    return 0 if lines else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
