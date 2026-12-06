"""들어오는 길: 검색어가 읽을 사람·찾는 때와 이어진 수를 재요 (2026-12-06, #178). 정답지와 견주지 않고 코드로 셀 수 있는 것만 세요.

실행: python -m ai.subengines.path.measure [--answers 폴더]   (AI를 부르지 않아요. 저장한 답을 다시 넣어요)
- 고치기 전: 지금 화면에 보이는 이어짐이에요. 가설 문장이 첫 검색어를 첫 읽을 사람과 그 사람의 찾는 때에 잇는 것 하나뿐이에요.
- 고친 뒤: checks.ties가 검색어마다 정한 이어짐이에요. 아직 결과(search)에는 넣지 않았어요.
- 가이드 근거: 이어진 읽을 사람이 가이드 문장으로 확인된 사람이에요 (source guide, 인용이 가이드에 있음).
"""
import argparse
import sys
from pathlib import Path

from ... import draft, promreader, reader
from ..__main__ import SAMPLES, cases, replay
from . import checks


def measure(answers: Path) -> list[str]:
    n = words = b_link = b_guide = b_none = a_link = a_guide = a_time = 0
    for _stem, guide, conditions, data in cases(answers):
        out = replay(conditions, guide, data)
        ws, rs, sentence = out["search"]["words"], out["readers"], out["hypothesis"]["sentence"] or ""
        n, words = n + 1, words + len(ws)
        if ws and rs and f"'{ws[0]['word']}'" in sentence:
            r = rs[0]
            text = reader.squeeze(" ".join(r.get(k) or "" for k in checks.READER_FIELDS))
            b_link += 1
            b_guide += r["source"] == "guide" and reader.in_guide(r["quote"] or "", guide)
            b_none += not any(p in text for p in draft.title_words(ws[0]["word"]))
        ind = out["promreader"]["industry"]
        by_word = ind["meet"] == "visit" and ind["kind"] not in promreader.SAVE_KINDS     # 이때만 검색어 낱말이 찾는 때를 정해요
        for t in checks.ties(out, guide):
            a_link += t["reader"] is not None
            a_guide += t["reader_by"] == "guide"
            a_time += t["time_by"] == "ai" or (by_word and bool(reader.rules.REGION.search(t["word"]) or promreader.MEAL.search(t["word"])))
    if not n:
        return []
    return [f"path 이어짐(고치기 전): 사례 {n}개 · 검색어 {words}개 · 읽을 사람·찾는 때와 이어진 검색어 {b_link}개"
            f" · 그중 가이드 근거 {b_guide}개 · 겹치는 낱말 없이 이어진 것 {b_none}개",
            f"path 이어짐(고친 뒤): 사례 {n}개 · 검색어 {words}개 · 읽을 사람·찾는 때와 이어진 검색어 {a_link}개"
            f" · 그중 가이드 근거 {a_guide}개 · 겹치는 낱말이 없어 잇지 않은 것 {words - a_link}개"
            f" · 찾는 때를 그 검색어 낱말이나 가이드 문장으로 정한 것 {a_time}개"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ai.subengines.path.measure", description="검색어와 읽을 사람·찾는 때의 이어짐을 세요 (AI를 부르지 않아요)")
    parser.add_argument("--answers", type=Path, default=SAMPLES / "answers", help="저장한 AI 답 폴더 (기본: samples/reader/answers)")
    lines = measure(parser.parse_args(argv).answers)
    print("\n".join(lines) if lines else "저장한 답이 없어요")
    return 0 if lines else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
