"""AI 말투 초안을 지어낸 말투·가이드로 재요. 진짜 AI를 불러요 (돈이 들어요). 자동 테스트는 이 파일을 돌리지 않아요.

    python -m packages.draft.draft_eval --max-calls 12 --out packages/extractor/cache/<폴더> [--model claude-sonnet-5-5] [--cases cafe-b,cream-a] [--no-fix] [--tag=-v3] [--env <.env 경로>]

- 사례: samples/voice의 말투 3종(a, b, c) × 사례 파일 2개(memo-*.json: 가이드 항목 파일과 must_not_invent 목록. 0.6부터 메모는 보내지 않아요) = 6개. 전부 지어낸 것이에요.
- 사례마다: 초안 만들기(AI 1번) → 코드 점검 → AI가 고칠 수 있는 "고칠 것"이 있으면 고치기(AI 1번 더) → 다시 점검.
- --max-calls를 넘으면 더 부르지 않아요. 실패한 호출도 한 번으로 세요. (packages/extractor/client.py가 실패한 요청을 한 번 더 보내서, 실제 요청 수는 더 많을 수 있어요.)
- 재는 것: 예시 문장 수, 가이드 항목 반영(M/N), 고칠 것 수(고치기 전·뒤), 말투 수치 차이(apps/web-legacy/style.js의 gap, node 필요), 응답 시간, 1회 비용,
  [예시] 표시 없이 나온 경험·평가 문장 수(사례 파일의 must_not_invent에 적힌 내용. 0이어야 해요), 효능을 단정하는 문장 수(0이어야 해요).
- 저장된 초안을 AI 없이 다시 잴 때: python -m packages.draft.draft_eval --rescore packages/extractor/cache/<폴더>
- 초안 글은 --out 폴더에만 써요 (예시 문장은 "[예시] "로 시작해요). 화면에는 숫자만 보여요. packages/extractor/cache/ 아래는 저장소에 올라가지 않아요.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from packages.checker import engine

from packages.extractor import client
from packages.draft import draft
from packages.extractor import extract as ex

ROOT = Path(__file__).resolve().parents[2]
VOICE = ROOT / "samples" / "voice"


def node_json(expr: str, payload: dict):
    """apps/web-legacy/style.js를 node에서 돌려요 (말투 카드와 말투 수치 차이는 화면과 같은 코드로 재요). node가 없으면 None."""
    node = shutil.which("node")
    if not node:
        return None
    code = ((ROOT / "apps/web-legacy" / "style.js").read_text(encoding="utf-8")
            + f"\nconst IN = {json.dumps(payload, ensure_ascii=False)};\nprocess.stdout.write(JSON.stringify({expr}));")
    done = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=60)
    if done.returncode:
        raise RuntimeError(done.stderr.decode("utf-8", "replace"))
    return json.loads(done.stdout.decode("utf-8"))


# ── 표시 없이 나온 경험·평가 문장 세기 (사례 파일의 must_not_invent, 2026-12-02부터) ──────────────────
# 0.6부터 초안의 경험·평가 문장은 모두 "[예시] "로 시작해야 해요. must_not_invent에 적힌 내용(가격, 효과, 맛 …)이 표시 없는 문장에 나오면 셉니다.
# 아는 이름은 아래 무늬로 넓게 찾고, 모르는 이름은 이름에 든 낱말(두 글자 이상)을 그대로 찾아요. "·"로 묶은 이름은 나눠서 봐요.
# ponytail: 낱말 무늬라서 돌려 말한 문장은 놓치고, 같은 낱말을 다른 뜻으로 쓴 문장을 잘못 셀 수 있어요. 정확히 보려면 사람이 읽거나 AI에게 물어야 해요.
TOPICS = {
    "가격": r"가격|[0-9][0-9,]* ?원|만 ?원|천 ?원|저렴|비싸|비쌌|가성비",
    "직원": r"직원|사장님|점원|알바|친절|응대|서비스",
    "응대": r"직원|사장님|점원|알바|친절|응대|서비스",
    "주차": r"주차",
    "기다린 시간": r"웨이팅|대기|기다렸|기다리|기다림|줄 ?을? ?서",
    "영업 시간": r"영업|오픈|문 ?을? ?(열|닫)|브레이크 ?타임|라스트 ?오더",
    "재방문 의사": r"재방문|또 (가|오|올|갈|방문)|다시 (가|오|올|갈|방문|찾)|다음에도|다음에 또",
    "성분 이름": r"히알루론|세라마이드|나이아신|판테놀|글리세린|시카|병풀|콜라겐|펩타이드|스쿠알란|추출물",
    "피부가 좋아졌다는 말": r"좋아졌|좋아진|개선|환해|촉촉해졌|매끈|탄력|진정(됐|되)|효과",
    "사용 전후 비교": r"전후|쓰기 전|바르기 전|사용 전|전에는|전보다",
    "지속 시간": r"지속|하루 ?종일|오래 ?가|시간 ?동안|까지 유지",
    "재구매 의사": r"재구매|또 (살|사|구매)|다시 (살|사|구매)|쟁여",
    # 2026-12-01에 더한 것 (조사 기준: 메모에 없는 위치·비교·권하는 대상·써 본 느낌을 지어내지 않기)
    "위치": r"역에서|역 ?근처|도보|분 ?거리|골목|위치",
    "가는 길": r"가는 ?길|찾아가|오시는|버스|지하철",
    "다른 가게와 비교": r"다른 (카페|가게|곳|집)|비교|보다 (낫|좋|맛있)",
    "다른 제품과 비교": r"다른 (제품|크림|브랜드)|타사|비교|보다 (낫|좋|촉촉)",
    "누구에게 맞는지": r"분들(께|에게|한테|이라면)|데이트|모임|가족|아이와|친구와|커플|(지성|복합성|민감성?) ?피부",
    "흡수": r"흡수|스며",
    "발림": r"발림|발리|부드럽게 (발|펴)",
    "배송": r"배송|도착|택배가|하루 ?만에",
    # 2026-12-01 카티가 더한 것
    "효능 단정": r"진정|미백|주름|재생|치료|완치|탄력|항염|트러블|여드름|아토피|피부과|의약|처방|효능|효과|개선",     # 화장품을 의약품처럼 보이게 하는 말
    "메뉴 맛": r"맛있|맛났|맛이|고소|달콤|달달|담백|쌉싸름|진했|진한|부드러|촉촉|풍미|쫀득|바삭",
    "양": r"양이|양도|푸짐|넉넉|배불|한가득|큼직",
    "분위기": r"분위기|아늑|감성|포근|조용|차분|힙한|무드",
    "인테리어 묘사": r"인테리어|조명|우드|소품|벽면|통창|화이트 ?톤",
}
# 사진 자리 줄은 문장이 아니라서 세지 않아요 (장면 설명에 평가가 들면 packages/draft/draft.py가 장면을 지워요). 옛 사례 파일의 이 이름은 건너뛰어요
PHOTO_TOPIC = "메모에 없는 사진 자리·사진 설명"
SPLIT = re.compile(r"(?=\[예시\])|(?<=[.!?…])\s+")      # [예시] 표시 앞에서도 나눠요 (메모 줄과 예시 문장이 한 문단에 붙어 와요)


def pattern_of(topic: str) -> re.Pattern:
    parts = [t.strip() for t in topic.split("·") if t.strip()]
    found = [TOPICS[t] for t in parts if t in TOPICS]
    words = [re.escape(w) for t in parts if t not in TOPICS for w in t.split() if len(w) >= 2]
    return re.compile("|".join(found + words) or r"(?!)")


def guide_notice(sentence: str) -> bool:
    """코드가 표시 없이 둔 가이드 안내 문장인지 (지도·링크·태그 안내 같은 것. packages/draft/draft.py의 tidy와 같은 낱말 검사):
    겪은 일을 말하는 어미, 권유, 평가 낱말, 숫자가 하나도 없을 때만이에요. 하나라도 섞이면 안내 문장으로 보지 않고 세요 (2026-12-02 카티 결정)."""
    return not (draft.EXPERIENCE.search(sentence) or draft.ADVICE.search(sentence) or any(w in sentence for w in draft.CLAIMS)
                or draft.NUMBER.search(sentence))


def invented(text: str, topics: list[str], memo_text: str = "") -> list[dict]:
    """초안 글에서 [예시] 표시 없이 must_not_invent의 내용이 나온 문장을 찾아요. 빈칸(○○) 문장, 사진·지도 자리, 제목 줄 표시("[제목] "),
    표시 없는 가이드 안내 문장(guide_notice)은 빼고 봐요. 돌려주는 것: [{"topic": 이름}] (문장 글자는 돌려주지 않아요)"""
    patterns = [(t, pattern_of(t)) for t in topics if t != PHOTO_TOPIC]
    out = []
    for line in text.split("\n"):
        line = line.strip().removeprefix("[제목] ")
        if not line or line.startswith(("[사진", "[지도]", "[동영상]", "http")):
            continue
        for sentence in (s.strip() for s in SPLIT.split(line) if s and s.strip()):
            if sentence.startswith(draft.EXAMPLE_MARK.strip()) or draft.BLANK_MARK in sentence or guide_notice(sentence):
                continue
            hit = next((t for t, p in patterns if (m := p.search(sentence)) and m.group(0) not in memo_text), None)      # 메모에 적힌 말은 지어낸 것이 아니에요
            if hit:
                out.append({"topic": hit})
    return out


def denial_tags(text: str) -> int:
    """대가를 숨기는 태그 수 (#내돈내산 등). 0이어야 해요."""
    return sum(1 for t in draft.TAG.findall(text) if draft.denial_tag(t))


def efficacy(text: str) -> int:
    """효능을 단정하는 문장 수 (예시여도 세요. packages/draft/draft.py의 EFFICACY와 같은 무늬). 0이어야 해요."""
    return sum(1 for line in text.split("\n") for s in SPLIT.split(line) if s.strip() and draft.EFFICACY.search(s))


def case_of(memo_name: str) -> dict:
    return json.loads((VOICE / f"memo-{memo_name}.json").read_text(encoding="utf-8"))


def rescore(folder: Path) -> int:
    """저장된 초안(--out 폴더의 .txt)을 AI 없이 다시 재요: 표시 없이 나온 경험·평가 문장 수와 효능 문장 수. 숫자만 보여요."""
    by_tag: dict[str, dict] = {}
    for file in sorted(folder.glob("*.txt")):
        head, memo_name, _voice = file.stem.rsplit("-", 2)             # claude-sonnet-5-5-v3 / cafe / a
        case = case_of(memo_name)
        text = file.read_text(encoding="utf-8")
        found = invented(text, case.get("must_not_invent") or [])
        row = by_tag.setdefault(head, {"초안": 0, "표시 없는 경험 문장": 0, "효능 문장": 0, "이름별": {}})
        row["초안"] += 1
        row["표시 없는 경험 문장"] += len(found)
        row["효능 문장"] += efficacy(text)
        for f in found:
            row["이름별"][f["topic"]] = row["이름별"].get(f["topic"], 0) + 1
    for head, row in by_tag.items():
        print(head, json.dumps(row, ensure_ascii=False))
    return 0


def shown(made: dict) -> str:
    """사람이 읽을 초안 (예시 문장은 글자에 "[예시] "가 이미 붙어 있어요)."""
    lines = [f"[제목] {made['title']}", ""]
    for b in made["blocks"]:
        lines += [b["text"], ""]
    return "\n".join(lines)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="AI 말투 초안을 지어낸 사례로 재요 (진짜 AI 호출).")
    parser.add_argument("--model", default=draft.DEFAULT_MODEL)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rescore", type=Path, help="저장된 초안 폴더를 AI 없이 다시 재요 (must_not_invent로 지어낸 문장 수). 다른 인자는 보지 않아요")
    parser.add_argument("--env", type=Path, default=ROOT / ".env")
    parser.add_argument("--cases", default="", help="쉼표로 나눈 사례 이름 (예: cafe-b,cream-b). 비우면 전부")
    parser.add_argument("--no-fix", action="store_true", help="고치기를 부르지 않아요 (처음 초안만 재요)")
    parser.add_argument("--tag", default="", help="초안 파일 이름에 붙일 표시")
    args = parser.parse_args()
    if args.rescore:
        return rescore(args.rescore)                     # AI를 부르지 않아요
    if args.max_calls is None or args.out is None:
        parser.error("--max-calls와 --out이 필요해요 (또는 --rescore <폴더>)")
    ex.load_env(args.env)
    args.out.mkdir(parents=True, exist_ok=True)
    texts = {k: [(VOICE / f"{k}-{i}.txt").read_text(encoding="utf-8") for i in (1, 2, 3)] for k in "abc"}
    cards = node_json("Object.fromEntries(Object.entries(IN).map(([k, t]) => [k, Style.card(t)]))", texts)
    if cards is None:
        print("node가 없어서 말투 카드를 만들 수 없어요.", file=sys.stderr)
        return 2
    calls, rows = 0, []

    def call(conditions, card, fix=None, previous=None):
        nonlocal calls
        calls += 1
        started = time.perf_counter()
        made = draft.make(conditions, card, fix, previous, args.model)
        if made["model"] != args.model:
            calls += 1                                   # 거절해서 작은 모델로 한 번 더 불렀어요
        return made, round(time.perf_counter() - started, 1), client.cost_krw(draft.last_usage, draft.last_model)

    for memo_file in sorted(VOICE.glob("memo-*.json")):
        case = case_of(memo_file.stem.removeprefix("memo-"))
        conditions = json.loads((ROOT / case["conditions"]).read_text(encoding="utf-8"))
        for voice in "abc":
            name = f"{memo_file.stem.removeprefix('memo-')}-{voice}"
            if args.cases and name not in args.cases.split(","):
                continue
            if calls >= args.max_calls:
                print(f"{name}: 호출 한도({args.max_calls})에 닿아서 건너뛰어요")
                continue
            try:
                made, seconds, cost = call(conditions, cards[voice])
            except (client.AIError, ValueError) as why:
                print(f"{name}: 실패 ({getattr(why, 'code', type(why).__name__)}) {why}")
                continue
            first = draft.fixable(engine.check(conditions, draft.to_request(made, conditions=conditions)), made, conditions)
            row = {"case": name, "model": made["model"], "fix_before": len(first), "seconds": [seconds], "cost_krw": [cost], "fixed": False}
            final = made
            if first and calls < args.max_calls and not args.no_fix:
                try:
                    final, seconds, cost = call(conditions, cards[voice], first, made)
                    row["fixed"] = True
                    row["seconds"].append(seconds)
                    row["cost_krw"].append(cost)
                except (client.AIError, ValueError) as why:
                    print(f"{name}: 고치기 실패 ({getattr(why, 'code', type(why).__name__)}) {why}")
            result = engine.check(conditions, draft.to_request(final, conditions=conditions))
            left = draft.fixable(result, final, conditions)
            row.update(examples=final["examples"], progress=draft.progress(final, result), fix_after=len(left), fix_labels=[m["label"] for m in left],
                       style_gap=node_json("Style.gap(IN.card, IN.text)", {"card": cards[voice], "text": draft.text_of(final)}))
            row["unmarked"] = len(invented(shown(final), case.get("must_not_invent") or []))
            row["efficacy"] = efficacy(shown(final))
            rows.append(row)
            (args.out / f"{args.model}{args.tag}-{name}.txt").write_text(shown(final), encoding="utf-8")
            print(json.dumps(row, ensure_ascii=False))
    print(f"\n모델 {args.model}: 사례 {len(rows)}개, AI 호출 {calls}번")
    if rows:
        every = [s for r in rows for s in r["seconds"]]
        costs = [c for r in rows for c in r["cost_krw"] if c is not None]
        gaps = [r["style_gap"]["total"] for r in rows if r.get("style_gap")]
        print(json.dumps({
            "예시 문장 수(평균)": round(sum(r["examples"] for r in rows) / len(rows), 1),
            "[예시] 표시 없는 경험·평가 문장(합, 0이어야 해요)": sum(r["unmarked"] for r in rows),
            "효능 문장(합, 0이어야 해요)": sum(r["efficacy"] for r in rows),
            "가이드 항목 반영(합)": f"{sum(r['progress']['kept'] for r in rows)}/{sum(r['progress']['items'] for r in rows)}",
            "AI가 고칠 것 0 비율(처음)": f"{sum(1 for r in rows if not r['fix_before'])}/{len(rows)}",
            "AI가 고칠 것 0 비율(고친 뒤)": f"{sum(1 for r in rows if not r['fix_after'])}/{len(rows)}",
            "말투 수치 차이(평균)": round(sum(gaps) / len(gaps), 2) if gaps else None,
            "응답 시간(평균·가장 긴 것, 초)": [round(sum(every) / len(every), 1), max(every)],
            "1회 비용(평균, 원)": round(sum(costs) / len(costs), 2) if costs else None,
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
