"""고를 이유(USP)를 정답지와 견줘요: python -m packages.reader.subengines.usp.eval.score [--key 파일] [--answers 폴더]

- AI를 부르지 않아요. 저장한 AI 답을 독자 엔진에 다시 넣어(python -m packages.reader.subengines usp와 같은 방법) 결과의 reasons를 봐요.
- 정답지는 이 폴더의 answer-key.json이에요. 담당이 직접 써요 (Claude가 만들거나 고치지 않아요).

정답지 칸 (가이드 이름마다, 파일 이름에서 .md를 뺀 것):
    {"01-visit-food": {"reasons_ok": [], "reasons_bad": []}}
- reasons_ok: 이곳만의 이유(대안과 견줘 이곳을 고를 까닭)를 알아볼 낱말
- reasons_bad: 어디에나 맞는 이유(같은 업종 어디서나 할 수 있는 말)를 알아볼 낱말
이유의 text와 quote(가이드 문장)에서 낱말을 찾아요. 띄어쓰기는 보지 않아요.
AI는 같은 이유를 매번 조금씩 다르게 써서 문장째로는 거의 안 맞아요.

맨 끝 한 줄: 맨 앞 이유 맞음, 맞는 이유, 어디에나 맞는 이유, 근거 없는 이유(가이드 문장을 대지 못한 것).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ... import __main__ as runner

KEY = Path(__file__).with_name("answer-key.json")


def _flat(text) -> str:
    return "".join(str(text or "").split())


def has_word(reason: dict, words: list[str]) -> bool:
    """이유의 text·quote에 정답지 낱말이 있는지 (띄어쓰기는 보지 않아요)."""
    text = _flat(f"{reason.get('text') or ''} {reason.get('quote') or ''}")
    return any(_flat(w) and _flat(w) in text for w in words)


def score(reasons: list[dict], key: dict) -> dict:
    """가이드 하나의 숫자."""
    ok_words, bad_words = key.get("reasons_ok") or [], key.get("reasons_bad") or []
    return {
        "reasons": len(reasons),
        "first_ok": bool(reasons) and has_word(reasons[0], ok_words),
        "ok": sum(has_word(r, ok_words) for r in reasons),
        "bad": sum(has_word(r, bad_words) for r in reasons),
        "guess": sum(r.get("source") != "guide" for r in reasons),
    }


def measure(key_file: Path, answers: Path) -> list[str]:
    if not key_file.exists():
        return [f"정답지가 없어요: {key_file} (칸은 이 파일 맨 위 설명에 있어요)"]
    keys = json.loads(key_file.read_text(encoding="utf-8"))
    lines, rows = [], []
    for stem, guide, conditions, data in runner.cases(answers):
        if stem not in keys:
            lines.append(f"── {stem}: 정답지에 없어서 건너뛰어요")
            continue
        reasons = runner.replay(conditions, guide, data)["reasons"]
        s = score(reasons, keys[stem])
        rows.append(s)
        lines.append(f"── {stem}: 고를 이유 {s['reasons']}개 · 맨 앞 맞음 {'O' if s['first_ok'] else 'X'} · 맞는 이유 {s['ok']} · "
                     f"어디에나 맞는 이유 {s['bad']} · 근거 없는 이유 {s['guess']}")
        lines += [f"   - {r['text']} ({r['source']})" for r in reasons]
    if not rows:
        return [*lines, "견줄 사례가 없어요"]
    n = len(rows)
    lines.append(f"usp 정답지: 사례 {n}개 · 맨 앞 맞음 {sum(r['first_ok'] for r in rows)}/{n} · "
                 f"맞는 이유 {sum(r['ok'] for r in rows)}/{sum(r['reasons'] for r in rows)} · "
                 f"어디에나 맞는 이유 {sum(r['bad'] for r in rows)} · 근거 없는 이유 {sum(r['guess'] for r in rows)}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m packages.reader.subengines.usp.eval.score", description="고를 이유를 정답지와 견줘요 (AI를 부르지 않아요)")
    parser.add_argument("--key", type=Path, default=KEY, help="정답지 (기본: 이 폴더의 answer-key.json)")
    parser.add_argument("--answers", type=Path, default=runner.SAMPLES / "answers", help="저장한 AI 답 폴더 (기본: samples/reader/answers)")
    args = parser.parse_args(argv)
    print("\n".join(measure(args.key, args.answers)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
