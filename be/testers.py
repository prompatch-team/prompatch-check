"""단계별 확인 시험 (2026-12-05): 참가 번호와 단계 기록. 숫자만 다뤄요.

- 참가 번호는 "숫자-태그"예요. 태그는 .env의 PROMPATCH_TESTER_SECRET으로 만든 HMAC 앞 6자리라, 서버는 목록 없이 맞는지만 봐요.
  비밀이 없거나 비어 있으면 어떤 번호도 맞지 않아요 (시험 기능이 꺼져요).
- 기록(be/data/reader-steps.jsonl)에는 시각, 참가 숫자, 단계, 한 일(join·like·regen), 까닭 코드만 남겨요.
  가이드, 글, AI가 쓴 글, "기타"의 글은 받지도 남기지도 않아요. 6개월이 지나면 지워요.

    python -m be.testers make 1 20     참가 번호 1~20번을 만들어 보여 줘요 (.env의 비밀로)
    python -m be.testers table         단계마다 좋아요·다시 만들기·까닭 수를 표로 보여 줘요 (숫자만)
"""
import hashlib
import hmac
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

SECRET_ENV = "PROMPATCH_TESTER_SECRET"
STEPS_FILE = Path(__file__).resolve().parent / "data" / "reader-steps.jsonl"    # 저장소에 올라가지 않아요 (be/.gitignore)
MAX_BYTES = 5_000_000
KEEP_DAYS = 183
CODE = re.compile(r"(\d{1,4})-([0-9a-f]{6})")
STAGES = ("who", "why", "path", "click", "order", "type")
ACTIONS = ("join", "like", "regen")
REASONS = ("fit", "guide", "plain", "awkward", "other")


def tag(n: int, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), str(n).encode("ascii"), hashlib.sha256).hexdigest()[:6]


def number(code) -> int | None:
    """맞는 참가 번호면 숫자, 아니면 None. 비밀이 없으면 늘 None이에요."""
    secret = os.environ.get(SECRET_ENV, "").strip()
    m = CODE.fullmatch(code) if isinstance(code, str) else None
    if not secret or not m:
        return None
    return int(m.group(1)) if hmac.compare_digest(m.group(2), tag(int(m.group(1)), secret)) else None


def write(n: int, stage: str | None, action: str, reason: str | None = None) -> bool:
    """한 줄 남겨요. 파일이 너무 크면 남기지 않고 False."""
    if STEPS_FILE.exists() and STEPS_FILE.stat().st_size > MAX_BYTES:
        return False
    STEPS_FILE.parent.mkdir(parents=True, exist_ok=True)
    drop_old()
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "p": n, "stage": stage, "action": action, "reason": reason}
    with STEPS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return True


def drop_old(now: float | None = None) -> None:
    if not STEPS_FILE.exists():
        return
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((time.time() if now is None else now) - KEEP_DAYS * 86400))
    lines = STEPS_FILE.read_text(encoding="utf-8").splitlines()
    kept = [x for x in lines if x.startswith('{"at": "') and x[8:28] >= cutoff]
    if len(kept) != len(lines):
        STEPS_FILE.write_text("".join(x + "\n" for x in kept), encoding="utf-8")


def table(lines: list[str]) -> str:
    """단계마다: 참가자 수, 좋아요, 다시 만들기, 까닭 코드별 수 (마크다운 표, 숫자만)."""
    rows = [json.loads(x) for x in lines if x.strip()]
    head = "| 단계 | 참가자 | 좋아요 | 다시 만들기 | " + " | ".join(REASONS) + " |"
    out = [f"참가 동의 {len({r['p'] for r in rows if r['action'] == 'join'})}명", "", head, "|" + " --- |" * (4 + len(REASONS))]
    for s in STAGES:
        mine = [r for r in rows if r["stage"] == s]
        why = Counter(r["reason"] for r in mine if r["action"] == "regen")
        out.append(f"| {s} | {len({r['p'] for r in mine})} | {sum(r['action'] == 'like' for r in mine)} | "
                   f"{sum(r['action'] == 'regen' for r in mine)} | " + " | ".join(str(why[k]) for k in REASONS) + " |")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if argv[:1] == ["make"] and len(argv) == 3:
        from be import recorded
        recorded.load_env(Path(__file__).resolve().parents[1] / ".env")
        secret = os.environ.get(SECRET_ENV, "").strip()
        if not secret:
            print(f".env에 {SECRET_ENV}가 없어요. 긴 임의 값을 넣고 서버에도 같은 값을 넣어 주세요.")
            return 1
        for n in range(int(argv[1]), int(argv[2]) + 1):
            print(f"{n}-{tag(n, secret)}")
        return 0
    if argv == ["table"]:
        print(table(STEPS_FILE.read_text(encoding="utf-8").splitlines() if STEPS_FILE.exists() else []))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
