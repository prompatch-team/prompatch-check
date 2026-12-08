"""AI 답 그대로의 글 차례가 글 꼴·분량·가이드 자리와 어긋난 곳을 세요: python -m packages.reader.subengines.order.eval.fit [--answers 폴더]

AI를 부르지 않아요. 코드가 맞추기 전의 AI 답을 봐요 (지시를 고친 효과를 보려고요). 정답지와 견주지 않아요.
맨 끝 한 줄: 사례 수, 어긋난 곳의 수 (글 꼴 · 개수 · 가이드 자리).
"""
import argparse
import sys
from pathlib import Path

from .... import reader
from ...__main__ import SAMPLES, cases
from .. import checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m packages.reader.subengines.order.eval.fit")
    parser.add_argument("--answers", type=Path, default=SAMPLES / "answers")
    found, total = [], 0
    for stem, guide, conditions, data in cases(parser.parse_args(argv).answers):
        miss = checks.misfits(data, reader.Ctx(conditions, {"guide_text": guide}))
        total, found = total + 1, found + miss
        print(f"{stem}: {', '.join(miss) or '없음'}")
    kinds = [sum(m.startswith(k) for m in found) for k in ("글 꼴", "분량")]
    print(f"order 맞춤(AI 답 그대로): 사례 {total}개 · 어긋난 곳 {len(found)}개 (글 꼴 {kinds[0]} · 개수 {kinds[1]} · 가이드 자리 {len(found) - kinds[0] - kinds[1]})")
    return 0 if total else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
