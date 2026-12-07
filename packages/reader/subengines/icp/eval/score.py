"""읽을 사람(ICP)을 정답지와 견줘요: python -m packages.reader.subengines.icp.eval.score [--key 파일] [--answers 폴더]

- AI를 부르지 않아요. 저장한 AI 답을 독자 엔진에 다시 넣어(python -m packages.reader.subengines icp와 같은 방법) 결과의 readers를 봐요.
- 정답지는 이 폴더의 answer-key.json이에요. 담당이 직접 써요 (Claude가 만들거나 고치지 않아요). 칸은 README.md에 있어요.
- 낱말로 견줘요: AI는 같은 사람을 매번 조금씩 다르게 써서("근처 직장인", "회사 다니는 사람") 문장째로는 거의 안 맞아요.
- 맨 끝 한 줄: 맨 앞 사람 맞음, 맞는 사람 비율, 어디에나 맞는 사람, 근거 틀림.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ... import __main__ as runner

KEY = Path(__file__).with_name("answer-key.json")
LOOK = ("who", "situation")            # 맞는 사람·어디에나 맞는 사람을 볼 칸


def _flat(text) -> str:
    return "".join(str(text or "").split())


def has_word(reader: dict, words: list[str]) -> bool:
    """읽을 사람의 who·situation에 정답지 낱말이 있는지 (띄어쓰기는 보지 않아요)."""
    text = _flat(" ".join(str(reader.get(k) or "") for k in LOOK))
    return any(_flat(w) and _flat(w) in text for w in words)


def grounded(reader: dict, key: dict) -> bool:
    """"가이드 근거"인 사람의 인용이 정말 그 사람을 말하는지: 정답지의 대상 문장이거나, 인용에 맞는 사람 낱말이 있어요."""
    quote = _flat(reader.get("quote"))
    target = _flat(key.get("target_quote"))
    if target and quote and (target in quote or quote in target):
        return True
    return any(_flat(w) and _flat(w) in quote for w in key.get("readers_ok") or [])


def score(readers: list[dict], key: dict) -> dict:
    """가이드 하나의 숫자."""
    ok = [r for r in readers if has_word(r, key.get("readers_ok") or [])]
    from_guide = [r for r in readers if r.get("source") == "guide"]
    return {
        "readers": len(readers),
        "first_ok": bool(readers) and has_word(readers[0], key.get("readers_ok") or []),
        "ok": len(ok),
        "bad": sum(has_word(r, key.get("readers_bad") or []) for r in readers),
        "from_guide": len(from_guide),
        "wrong_ground": sum(not grounded(r, key) for r in from_guide),
    }


def measure(key_file: Path, answers: Path) -> list[str]:
    if not key_file.exists():
        return [f"정답지가 없어요: {key_file} (칸은 README.md에 있어요)"]
    keys = json.loads(key_file.read_text(encoding="utf-8"))
    lines, rows = [], []
    for stem, guide, conditions, data in runner.cases(answers):
        if stem not in keys:
            lines.append(f"── {stem}: 정답지에 없어서 건너뛰어요")
            continue
        readers = runner.replay(conditions, guide, data)["readers"]
        s = score(readers, keys[stem])
        rows.append(s)
        lines.append(f"── {stem}: 읽을 사람 {s['readers']}명 · 맨 앞 맞음 {'O' if s['first_ok'] else 'X'} · 맞는 사람 {s['ok']} · "
                     f"어디에나 맞는 사람 {s['bad']} · 근거 틀림 {s['wrong_ground']}/{s['from_guide']}")
        lines += [f"   - {r['who']} ({r['source']})" for r in readers]
    if not rows:
        return [*lines, "견줄 사례가 없어요"]
    n = len(rows)
    total = sum(r["readers"] for r in rows)
    lines.append(f"icp 정답지: 사례 {n}개 · 맨 앞 맞음 {sum(r['first_ok'] for r in rows)}/{n} · "
                 f"맞는 사람 {sum(r['ok'] for r in rows)}/{total} · 어디에나 맞는 사람 {sum(r['bad'] for r in rows)} · "
                 f"근거 틀림 {sum(r['wrong_ground'] for r in rows)}/{sum(r['from_guide'] for r in rows)}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m packages.reader.subengines.icp.eval.score", description="읽을 사람을 정답지와 견줘요 (AI를 부르지 않아요)")
    parser.add_argument("--key", type=Path, default=KEY, help="정답지 (기본: 이 폴더의 answer-key.json)")
    parser.add_argument("--answers", type=Path, default=runner.SAMPLES / "answers", help="저장한 AI 답 폴더 (기본: samples/reader/answers)")
    args = parser.parse_args(argv)
    print("\n".join(measure(args.key, args.answers)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
