"""연결 형식 확인: 내가 만든 JSON이 약속한 형식에 맞는지 봐요.

사용법
    pip install jsonschema
    python packages/contracts/validate.py conditions  내파일.json
    python packages/contracts/validate.py check-request 내파일.json
    python packages/contracts/validate.py check-result  내파일.json
    python packages/contracts/validate.py photo-request 내파일.json     (사진 확인, 연결 ③)
    python packages/contracts/validate.py photo-result  내파일.json
    python packages/contracts/validate.py reader-request 내파일.json    (독자 엔진, 연결 ⑥)
파일을 안 주면 그 종류의 예시 파일(<종류>.example*.json)을 전부 확인해요.
"""
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).parent
KINDS = ("conditions", "check-request", "check-result", "photo-request", "photo-result", "draft-request", "draft-result", "title-request", "title-result",
         "reader-request", "reader-result", "title-check-request", "title-check-result")


def check(kind: str, path: Path) -> int:
    schema = json.loads((HERE / f"{kind}.schema.json").read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda e: list(e.path))
    if not errors:
        print(f"OK  {kind}: {path}")
        return 0
    print(f"형식이 달라요  {kind}: {path}")
    for e in errors:
        where = "/".join(str(p) for p in e.path) or "(맨 위)"
        print(f"  - {where}: {e.message}")
    return 1


def examples(kind: str) -> list[Path]:
    return sorted(HERE.glob(f"{kind}.example*.json"))


def main() -> int:
    kinds = KINDS
    if len(sys.argv) >= 2:
        kind = sys.argv[1]
        if kind not in KINDS:
            print(f"종류는 {', '.join(KINDS)} 중 하나예요")
            return 2
        if len(sys.argv) >= 3:
            return check(kind, Path(sys.argv[2]))
        kinds = (kind,)
    return max(check(k, p) for k in kinds for p in examples(k))


if __name__ == "__main__":
    sys.exit(main())
