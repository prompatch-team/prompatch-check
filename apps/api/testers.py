"""시험 기간 이용 열쇠와 단계별 확인 기록 (2026-12-05).

- 시험 기간에는 열쇠가 있어야 점검과 AI 요청을 받아요. 스위치 PROMPATCH_TEST_KEYS=1일 때만 켜져요.
  기본은 꺼짐이라 열쇠 없이 원래대로 열려요 (2026-12-05 바꿈. 서버에 확인 파일을 넣은 뒤에 켜요).
  켰는데 확인 파일이 없거나 깨졌으면 서버가 시작할 때 크게 알려요 (startup_problem).
- 열쇠는 두 종류예요. 관리자 열쇠(팀원)는 요청 한도와 다시 만들기 5번 제한이 없고 시험 기록에 남지 않아요.
  참가 열쇠는 열쇠 하나가 참가 번호 하나예요. 단계별 좋아요·다시 만들기가 켜지고 한도는 그대로예요.
- 서버에는 열쇠 자체를 두지 않아요. 열쇠 확인 파일(PROMPATCH_KEYS_FILE, 없으면 apps/api/data/access-keys.json)에는
  소금 값과 열쇠마다 확인용 값(PBKDF2)·종류·번호·껐는지만 있어요. 열쇠 목록은 만든 사람이 저장소 밖 파일로 받아요.
- 기록(apps/api/data/reader-steps.jsonl)에는 시각, 참가 번호(숫자), 단계, 한 일(join·like·regen), 까닭 코드만 남겨요.
  열쇠, IP, 가이드, 글, AI가 쓴 글은 남기지 않아요. 까닭은 코드만 받아요 (글칸이 없어요). 6개월이 지나면 지워요.

    python -m apps.api.testers make 4 20 목록파일     관리자 열쇠 4개와 참가 열쇠 20개를 더 만들어요 (목록은 목록파일 끝에 붙여요)
    python -m apps.api.testers off 3                  참가 번호 3의 열쇠를 꺼요 (관리자는 off a2처럼)
    python -m apps.api.testers table                  단계마다 좋아요·다시 만들기·까닭 수를 표로 보여 줘요 (참가 열쇠 기록만, 숫자만)

  확인 파일을 바꾼 뒤에는 서버의 확인 파일도 바꿔 넣어야 해요 (끈 열쇠는 그때부터 안 돼요).
"""
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from collections import Counter
from pathlib import Path

SWITCH_ENV = "PROMPATCH_TEST_KEYS"
KEYS_ENV = "PROMPATCH_KEYS_FILE"
ROOT = Path(__file__).resolve().parents[2]
KEYS_FILE = Path(__file__).resolve().parent / "data" / "access-keys.json"          # 저장소에 올라가지 않아요 (apps/api/.gitignore)
STEPS_FILE = Path(__file__).resolve().parent / "data" / "reader-steps.jsonl"
MAX_BYTES = 5_000_000
KEEP_DAYS = 183
# 검색어(path)는 코드가 정해서 좋아요도 받지 않아요 (2026-12-11 카티 결정). 지난 기록의 검색어 좋아요는 표 아래에 따로 세요
STAGES = ("who", "why", "click", "order", "type")
OLD_STAGES = ("path",)
ACTIONS = ("join", "like", "regen")
# 표의 까닭 칸: 단계마다 받는 코드(packages/reader/reader.py의 STAGE_REASONS)를 모두 모은 것. title·preview는 2026-12-11에 더했어요
REASONS = ("fit", "guide", "plain", "awkward", "title", "preview", "other")
# 헷갈리는 글자(0 O o 1 l I)는 빼요. 8자면 경우가 56^8쯤이라 맞혀 보기 어려워요
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
KEY_SHAPE = re.compile(f"[{ALPHABET}]{{8}}")
MISS = object()


def keys_on() -> bool:
    return os.environ.get(SWITCH_ENV, "").strip() == "1"


def keys_path() -> Path:
    return Path(os.environ.get(KEYS_ENV, "").strip() or KEYS_FILE)


def startup_problem() -> str | None:
    """켰는데 확인 파일이 없거나 읽을 수 없으면 알릴 말. 꺼져 있거나 괜찮으면 None."""
    if not keys_on():
        return None
    path = keys_path()
    if not path.exists():
        return (f"열쇠를 켰는데(PROMPATCH_TEST_KEYS=1) 확인 파일이 없어요: {path}\n"
                "이대로면 아무도 점검할 수 없어요. 확인 파일을 넣거나 PROMPATCH_TEST_KEYS를 비워 주세요.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        bytes.fromhex(data["salt"])
        assert data["salt"] and isinstance(data["keys"], list)
    except Exception:                                                    # 깨진 파일은 요청마다 500이 나요. 시작할 때 알려요
        return (f"열쇠 확인 파일을 읽지 못했어요: {path}\n"
                "python -m apps.api.testers make로 만든 파일을 그대로 넣어 주세요.")
    return None


def digest(key: str, salt: str) -> str:
    # 확인 파일이 새도 8자 열쇠를 하나씩 대 보기 어렵게 느린 셈을 써요
    return hashlib.pbkdf2_hmac("sha256", key.encode("ascii"), bytes.fromhex(salt), 200_000).hex()      # 어느 서버의 파이썬에나 있어요


def new_key() -> str:
    while True:
        key = "".join(secrets.choice(ALPHABET) for _ in range(8))
        if any(c.isdigit() for c in key) and any(c.isalpha() for c in key):     # 영문과 숫자를 섞어요
            return key


# 확인 파일은 바뀌었을 때만 다시 읽어요. 맞은 열쇠는 메모리에 기억해서 느린 셈을 한 번만 해요
_lock = threading.Lock()
_loaded: dict = {"stamp": None, "salt": "", "by_hash": {}, "hits": {}}


def _load() -> dict:
    path = keys_path()
    try:
        st = path.stat()
        stamp = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None                                                     # 확인 파일이 없으면 어떤 열쇠도 맞지 않아요
    with _lock:
        if stamp != _loaded["stamp"]:
            data = json.loads(path.read_text(encoding="utf-8")) if stamp else {"salt": "", "keys": []}
            _loaded.update(stamp=stamp, salt=data["salt"], hits={},
                           by_hash={k["hash"]: {"role": k["role"], "n": k["n"]} for k in data["keys"] if not k.get("off")})
        return _loaded


def known(key):
    """느린 셈 없이 알 수 있는 답: 맞은 적 있는 열쇠면 {"role", "n"}, 모양이 틀리거나 확인 파일이 없으면 None, 셈이 필요하면 MISS."""
    if not isinstance(key, str) or not KEY_SHAPE.fullmatch(key):
        return None
    loaded = _load()
    return loaded["hits"].get(key, MISS) if loaded["salt"] else None


def who(key) -> dict | None:
    """맞는 열쇠면 {"role": "admin"|"tester", "n": 번호}, 아니면(없음·틀림·끔) None."""
    got = known(key)
    if got is not MISS:
        return got
    loaded = _load()
    found = loaded["by_hash"].get(digest(key, loaded["salt"]))
    if found:
        with _lock:
            loaded["hits"][key] = found
    return found


def read_keys(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"salt": secrets.token_hex(16), "keys": []}


def save_keys(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def make(path: Path, admins: int, testers: int, listing: Path) -> list[str]:
    """열쇠를 더 만들어요. 소금과 이미 준 열쇠는 그대로 두고, 번호는 이어서 매겨요 (끈 번호도 다시 쓰지 않아요)."""
    data = read_keys(path)
    lines = []
    for role, count, name in (("admin", admins, "관리자 a"), ("tester", testers, "참가 ")):
        start = max((k["n"] for k in data["keys"] if k["role"] == role), default=0)
        for n in range(start + 1, start + count + 1):
            key = new_key()
            data["keys"].append({"role": role, "n": n, "hash": digest(key, data["salt"])})
            lines.append(f"{name}{n}\t{key}")
    save_keys(path, data)
    listing.parent.mkdir(parents=True, exist_ok=True)
    with listing.open("a", encoding="utf-8") as f:
        f.write("".join(x + "\n" for x in lines))
    return lines


def turn_off(path: Path, name: str) -> bool:
    """"3"이면 참가 번호 3, "a2"면 관리자 2의 열쇠를 꺼요. 번호는 지우지 않아서 다시 쓰이지 않아요."""
    m = re.fullmatch(r"(a?)(\d{1,4})", name)
    if not m or not path.exists():
        return False
    data = read_keys(path)
    hit = [k for k in data["keys"] if k["role"] == ("admin" if m.group(1) else "tester") and k["n"] == int(m.group(2))]
    for k in hit:
        k["off"] = True
    if hit:
        save_keys(path, data)
    return bool(hit)


def write(n: int, stage: str | None, action: str, reason: str | None = None) -> bool:
    """참가 열쇠의 기록 한 줄. 파일이 너무 크면 남기지 않고 False."""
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
    """단계마다: 참가자 수, 좋아요, 다시 만들기, 까닭 코드별 수 (마크다운 표, 숫자만). 참가 번호(숫자)가 있는 줄만 세요."""
    rows = [r for r in map(json.loads, filter(str.strip, lines)) if type(r.get("p")) is int]
    head = "| 단계 | 참가자 | 좋아요 | 다시 만들기 | " + " | ".join(REASONS) + " |"
    out = [f"참가 동의 {len({r['p'] for r in rows if r['action'] == 'join'})}명", "", head, "|" + " --- |" * (4 + len(REASONS))]
    for s in STAGES:
        mine = [r for r in rows if r["stage"] == s]
        why = Counter(r["reason"] for r in mine if r["action"] == "regen")
        out.append(f"| {s} | {len({r['p'] for r in mine})} | {sum(r['action'] == 'like' for r in mine)} | "
                   f"{sum(r['action'] == 'regen' for r in mine)} | " + " | ".join(str(why[k]) for k in REASONS) + " |")
    for s in OLD_STAGES:
        old = [r for r in rows if r["stage"] == s and r["action"] == "like"]
        if old:
            out += ["", f"지난 기록: {s} 좋아요 {len(old)}개 (참가자 {len({r['p'] for r in old})}명, 지금은 받지 않는 단계)"]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if argv[:1] == ["make"] and len(argv) == 4 and argv[1].isdigit() and argv[2].isdigit():
        listing = Path(argv[3]).resolve()
        if listing.is_relative_to(ROOT):
            print("열쇠 목록은 저장소 밖에 두세요 (예: 혼자 버전 폴더의 private/).")
            return 1
        for line in make(keys_path(), int(argv[1]), int(argv[2]), listing):
            print(line.split("\t")[0])                                   # 화면에는 번호만. 열쇠는 목록 파일에만 써요
        print(f"목록: {listing}\n확인 파일: {keys_path()} (서버에도 같은 파일을 넣어 주세요)")
        return 0
    if argv[:1] == ["off"] and len(argv) == 2:
        if not turn_off(keys_path(), argv[1]):
            print("그 번호의 열쇠가 없어요.")
            return 1
        print(f"껐어요. 서버의 확인 파일도 이 파일로 바꿔 넣어 주세요: {keys_path()}")
        return 0
    if argv == ["table"]:
        print(table(STEPS_FILE.read_text(encoding="utf-8").splitlines() if STEPS_FILE.exists() else []))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
