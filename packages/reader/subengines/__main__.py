"""서브 엔진 하나를 재요: python -m packages.reader.subengines <icp|usp|path|click|order> [--answers 폴더]

- AI를 부르지 않아요. 지어낸 가이드(samples/reader/*.md)마다 저장한 AI 답을 독자 엔진 전체에 다시 넣고,
  그 서브 엔진이 맡은 칸과 그 단계의 코드 검사에 걸린 까닭만 보여 줘요.
- 저장한 답은 samples/reader/answers/<가이드 이름>.json ({"data": AI 답}), 조건 목록은 samples/reader/conditions/<가이드 이름>.json이에요.
  --answers로 다른 답 폴더를 줄 수 있어요 (파일 이름은 가이드 이름과 같게).
- 맨 끝 한 줄: 사례 수, 검사에 걸려 빠진 값, 빈칸(○○), 검사에 걸린 까닭의 수.
- 정답지와 견주지 않아요. 정답지는 담당이 서브 엔진의 eval/ 폴더에 직접 써요.
"""
import argparse
import json
import sys
from pathlib import Path

from .. import reader
from . import SUBENGINES
from .icp import checks as icp_checks
from .usp import checks as usp_checks

SAMPLES = Path(__file__).resolve().parents[3] / "samples" / "reader"


def cases(answers: Path):
    """(가이드 이름, 가이드 글, 조건 목록, 저장한 AI 답). 답 파일이 없는 가이드는 건너뛰어요."""
    for guide in sorted(SAMPLES.glob("*.md")):
        saved = answers / f"{guide.stem}.json"
        if saved.exists():
            yield (guide.stem, guide.read_text(encoding="utf-8"),
                   json.loads((SAMPLES / "conditions" / f"{guide.stem}.json").read_text(encoding="utf-8")),
                   json.loads(saved.read_text(encoding="utf-8"))["data"])


def replay(conditions: dict, guide: str, data: dict) -> dict:
    """저장한 답을 AI 자리에 넣고 독자 엔진을 돌려요 (검사에 걸려 다시 불러도 같은 답을 줘요)."""
    real = reader.call_llm
    reader.call_llm = lambda request: (data, None)
    try:
        return reader.make(conditions, {"guide_text": guide})
    finally:
        reader.call_llm = real


def counts(name: str, data: dict, ctx: reader.Ctx, part) -> tuple[int, int]:
    """(AI가 이 칸에 낸 값, 결과에 남은 값). 잠긴 자리와 개수 한도를 넘은 값은 세지 않아요."""
    if name == "icp":
        return min(len(icp_checks.named(data)), 3), len(part)
    if name == "usp":
        return min(len(usp_checks.named(data)), 3), len(part)
    if name == "click":
        slots = [k for k, lock in reader.SLOT_LOCK.items() if not ctx.locked[lock] and (data.get(k) or "").strip()]
        return (len(slots) + len(reader.ai_lines(data, ctx)),
                sum(part[k]["text"] is not None for k in slots) + sum(x["from"] == "guess" for x in part["first_lines"]["lines"]))
    if name == "order":
        given = [] if ctx.locked["order"] else [o for o in data.get("order") or [] if isinstance(o, dict) and (o.get("part") or "").strip()]
        return min(len(given), 7), max(0, len(part["order"]) - 1)      # 맨 앞 협찬 표시는 코드가 넣은 것이에요
    return len(part["words"]), len(part["words"])                       # 들어오는 길은 코드만이라 빠질 것이 없어요


def measure(name: str, answers: Path) -> list[str]:
    stage, key = SUBENGINES[name]
    lines, total, dropped, blanks, hits = [], 0, 0, 0, 0
    for stem, guide, conditions, data in cases(answers):
        part = replay(conditions, guide, data)[key]
        ctx = reader.Ctx(conditions, {"guide_text": guide})
        mine = [p.lstrip(reader.FACT) for p in reader.problems(data, ctx) if any(w in p for w in reader.STAGE_PROBLEMS.get(stage, ()))]
        given, shown = counts(name, data, ctx, part)
        text = json.dumps(part, ensure_ascii=False, indent=1)
        total, dropped, blanks, hits = total + 1, dropped + max(0, given - shown), blanks + text.count(reader.BLANK), hits + len(mine)
        lines += [f"── {stem}", text, "검사에 걸린 까닭:" + ("" if mine else " 없음"), *(f"- {p}" for p in mine), ""]
    if not total:
        return []
    return [*lines, f"{name}({reader.STAGE_NAMES[stage]}): 사례 {total}개 · 검사에 걸려 빠진 값 {dropped}개 · 빈칸(○○) {blanks}개 · 검사에 걸린 까닭 {hits}개"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m packages.reader.subengines", description="서브 엔진 하나를 저장한 AI 답으로 재요 (AI를 부르지 않아요)")
    parser.add_argument("name", choices=list(SUBENGINES), help="서브 엔진 이름")
    parser.add_argument("--answers", type=Path, default=SAMPLES / "answers", help="저장한 AI 답 폴더 (기본: samples/reader/answers)")
    args = parser.parse_args(argv)
    lines = measure(args.name, args.answers)
    if not lines:
        print(f"저장한 답이 없어요: {args.answers}")
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
