"""비공개 대조 측정: 고유 낱말 맞추기 규칙을 바꾸기 전(옛)과 지금(새)을 실제 원문으로 비교해요. 숫자만 출력해요.

실행 (저장소 맨 위 폴더에서):
  python -I tools/leak_measure.py

- 원문 폴더는 leak_check와 같아요 (.env의 PROMPATCH_PRIVATE_DATA). 글이나 낱말은 출력하지 않고, 걸린 수만 보여 줘요.
  holdout 폴더의 파일은 줄을 만드는 데 쓰지 않아요.
- 옛: 고유 낱말을 글 어디에 있든 글자 조각으로 찾았어요 (띄어 쓴 글과 공백을 뺀 글).
  새: 4글자 미만 낱말은 바로 앞 글자가 한글이 아닐 때만 걸려요 (2026-12-02 밤 카티 결정, C안. leak_check.word_hit).
- "놓치면 안 되는 것"이 옛보다 하나라도 줄면 종료 코드 1이에요. 맞추기 규칙을 또 바꿀 때 돌려 보세요.
- 이 파일은 표준 라이브러리만 써요.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import leak_check as L  # noqa: E402

TEXT_SUFFIX = (".py", ".js", ".md", ".json", ".html", ".css", ".txt")
# 고유 낱말을 실제 글처럼 쓴 모양 (이름 뒤 님·조사, 작성자 줄, 프로필 줄, 문장 속)
REAL_SHAPES = ("{w}", "{w}님", "{w}님이 쓴 글", "작성자 {w}", "{w} ・ 2026. 1. 2. 10:00", "[출처] 제목|작성자 {w}", "프로필\n{w}",
               "오늘 {w}님 글을 봤어요", "{w}의 블로그", "{w}가 추천한 곳", "({w})", "\"{w}\"", "{w}, 고마워요")


def old_scan(added: str, pieces: set[str], words: set[str], allow: set[str]) -> list[str]:
    """바꾸기 전 규칙: 낱말 길이와 상관없이 글자 조각으로 찾아요."""
    spaced, s = L.norm(added), L.strip_allowed(added, allow)
    return L.scan(added, pieces, set(), allow) + [f"낱말: {w}" for w in sorted(words - allow) if w in spaced or w in s]


def caught(scan, texts: list[str], pieces, words, allow, kind: str | None = None) -> int:
    return sum(1 for t in texts if any(kind is None or h.startswith(kind) for h in scan(t, pieces, words, allow)))


def committed_texts() -> list[str]:
    names = subprocess.run(["git", "-C", str(L.ROOT), "ls-files"], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
    files = [L.ROOT / n for n in names if "private" not in n and n.lower().endswith(TEXT_SUFFIX)]
    return [f.read_text(encoding="utf-8", errors="replace") for f in files if f.is_file()]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    private = L.private_dir()
    if private is None:
        print("원문 폴더가 없어서 잴 수 없어요 (.env의 PROMPATCH_PRIVATE_DATA)")
        return 0
    allow = L.allowed()
    pieces, words = L.collect(private, allow)
    short = [w for w in words if len(L.flat(w)) < L.SHORT_WORD]
    files = [f for f in L.source_files(private) if "holdout" not in f.relative_to(private).parts]
    lines = [x for f in files for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if len(L.flat(x)) >= 2]
    named = [x for x in lines if any(w in L.norm(x) for w in words)]
    shaped = [s.format(w=w) for w in words for s in REAL_SHAPES]
    glued = [f"{w}블로그 다녀왔어요" for w in short] + [f"{w[:1]} {w[1:]}님" for w in short]
    inside = [f"하{w}요" for w in short] + [f"오늘의 하{w[:1]} {w[1:]}운 하루" for w in short]      # 흔한 낱말 속 조각, 띄어 쓴 두 낱말이 붙은 조각
    gap = [f"오늘{w}님" for w in short]                                                               # 받아들인 빈틈 (앞 낱말에 붙여 쓴 짧은 이름)
    print(f"고유 낱말 {len(words)}개 (4글자 미만 {len(short)}개), 구절 조각 {len(pieces)}개, 원문 파일 {len(files)}개 줄 {len(lines)}개")
    rows = [("놓치면 안 되는 것", "비공개 원문 줄", lines, None), ("놓치면 안 되는 것", "고유 낱말이 든 원문 줄 (낱말로 걸림)", named, "낱말"),
            ("놓치면 안 되는 것", "고유 낱말을 실제처럼 쓴 글", shaped, "낱말"), ("놓치면 안 되는 것", "짧은 이름 뒤에 낱말이 붙거나 이름 사이를 띄운 글", glued, "낱말"),
            ("줄어야 하는 것", "흔한 낱말 속 조각과 두 낱말이 붙은 조각", inside, "낱말"), ("줄어야 하는 것", "커밋된 파일", committed_texts(), "낱말"),
            ("받아들인 빈틈", "앞 낱말에 붙여 쓴 짧은 이름", gap, "낱말")]
    weaker = False
    for group, name, texts, kind in rows:
        before, after = caught(old_scan, texts, pieces, words, allow, kind), caught(L.scan, texts, pieces, words, allow, kind)
        weaker |= group == "놓치면 안 되는 것" and after < before
        print(f"[{group}] {name} {len(texts)}개 중 걸린 수: 옛 {before} → 새 {after}")
    if weaker:
        print("놓치면 안 되는 것이 줄었어요. 검사가 약해졌어요")
        return 1
    print("놓치면 안 되는 것은 그대로예요")
    return 0


if __name__ == "__main__":
    sys.exit(main())
