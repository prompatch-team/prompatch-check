"""미리보기와 가설 문장이 다른 단계와 어긋나는지 세요: python -m packages.reader.subengines.click.eval.bind [--answers 폴더]

AI를 부르지 않아요. 저장한 AI 답을 독자 엔진 전체에 다시 넣고 결과를 봐요 (#180). 정답지와 견주지 않아요.
낱말이 겹치는지만 봐서 뜻이 같은지는 몰라요 (우리 기준).
- 이유 없음: 미리보기의 AI 줄(협찬 줄 빼고)에 가설의 고를 이유 낱말이 없는 사례 (AI 줄이 없거나 첫 문단이 잠기면 빼요)
- 독자 어긋남: 가설 문장의 읽을 사람이 첫 독자가 아닌 사례
- 이유 어긋남: 가설 문장의 고를 이유가 결과가 고른 고를 이유(PromReader와 같은 것)가 아닌 사례
- 제목·미리보기 어긋남: 추천 제목과 미리보기 AI 줄 모두에 가설의 고를 이유 낱말이 없는 사례
- 끊긴 문장: 가설 문장이 "…을 검색창에"처럼 끊기거나 해요체로 끝나지 않는 사례
- 어긋났는데 성립: 위의 어긋남(이유 없음, 제목·미리보기 어긋남, 끊긴 문장)이 있는데 가설 등급이 "성립(holds)"인 사례 (0이어야 해요)
- 알리지 않음: 미리보기에 이유가 없는데 미리보기 칸 아래에 알리지 않은 사례 (0이어야 해요)
저장한 답은 다시 불러도 같은 답이라 어긋남 자체는 줄지 않아요. 코드가 낮추고 알리는지를 아래 두 값으로 봐요.
맨 끝 한 줄이 합계예요.
"""
import argparse
import sys
from pathlib import Path

from .... import reader as common
from ...__main__ import SAMPLES, cases, replay
from .. import checks


def hypo_reason(out: dict) -> dict | None:
    """가설 문장에 글자가 든 고를 이유."""
    sentence = out["hypothesis"]["sentence"] or ""
    return next((u for u in out["reasons"] if sentence and common.as_reason(u["text"]) in sentence), None)


def score(out: dict, ctx: common.Ctx) -> dict:
    """사례 하나의 값. 해당 없으면 None이에요."""
    sentence = out["hypothesis"]["sentence"]
    line = checks.preview_text(out["click"])
    reason = hypo_reason(out)
    has = lambda text: bool(reason and text and common.stems(text, ctx) & common.stems(reason["text"], ctx))
    title = " ".join(t["text"] for t in out["click"].get("titles") or []) or out["click"]["title"]["text"] or ""
    chosen = common.lead_reason(out["readers"], out["reasons"], ctx, line)
    return {"no_reason": None if not (line and reason) else not has(line),
            "who": None if not (sentence and out["readers"]) else out["readers"][0]["who"] not in sentence,
            "why": None if not (sentence and chosen) else reason is not chosen and (reason or {}).get("text") != chosen["text"],
            "click": None if not (reason and (title or line)) else not (has(title) or has(line)),
            "broken": None if not sentence else bool(common.BROKEN.search(sentence)) or not common.haeyo(sentence),
            "grade": out["hypothesis"]["grade"],
            "note": (out["click"].get("first_lines") or {}).get("note")}


KEYS = (("no_reason", "이유 없음"), ("who", "독자 어긋남"), ("why", "이유 어긋남"), ("click", "제목·미리보기 어긋남"), ("broken", "끊긴 문장"),
        ("holds_anyway", "어긋났는데 성립"), ("silent", "알리지 않음"))
NOTE = "고를 이유가 안 보여요"            # 미리보기 칸 아래 안내 (checks.PREVIEW_REASON_NOTE)


def measure(answers: Path) -> list[str]:
    lines, rows = [], []
    for stem, guide, conditions, data in cases(answers):
        s = score(replay(conditions, guide, data), common.Ctx(conditions, {"guide_text": guide}))
        off = any(s[k] is True for k in ("no_reason", "click", "broken"))
        s["holds_anyway"] = off and s["grade"] == "holds"
        s["silent"] = None if s["no_reason"] is None else bool(s["no_reason"] and NOTE not in (s["note"] or ""))
        rows.append(s)
        lines.append(f"{stem}: " + " · ".join(f"{name} {s[k]}" for k, name in KEYS) + f" · 등급 {s['grade']}")
    if not rows:
        return []
    n = lambda k: sum(r[k] is True for r in rows)
    seen = lambda k: sum(r[k] is not None for r in rows)
    return [*lines, f"click 묶기: 사례 {len(rows)}개 · " + " · ".join(f"{name} {n(k)}/{seen(k)}" for k, name in KEYS)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m packages.reader.subengines.click.eval.bind", description="미리보기·가설이 단계와 어긋나는지 세요 (AI를 부르지 않아요)")
    parser.add_argument("--answers", type=Path, default=SAMPLES / "answers", help="저장한 AI 답 폴더 (기본: samples/reader/answers)")
    lines = measure(parser.parse_args(argv).answers)
    print("\n".join(lines) if lines else "저장한 답이 없어요")
    return 0 if lines else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
