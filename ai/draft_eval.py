"""AI 말투 초안을 지어낸 말투·메모로 재요. 진짜 AI를 불러요 (돈이 들어요). 자동 테스트는 이 파일을 돌리지 않아요.

    python -m ai.draft_eval --max-calls 12 --out ai/cache/<폴더> [--model claude-sonnet-5-5] [--cases cafe-b,cream-a] [--no-fix] [--tag=-v3] [--env <.env 경로>]

- 사례: samples/voice의 말투 3종(a, b, c) × 경험 메모 2개(memo-*.json) = 6개. 전부 지어낸 것이에요.
- 사례마다: 초안 만들기(AI 1번) → 코드 점검 → AI가 고칠 수 있는 "고칠 것"이 있으면 고치기(AI 1번 더) → 다시 점검.
- --max-calls를 넘으면 더 부르지 않아요. 실패한 호출도 한 번으로 세요. (ai/client.py가 실패한 요청을 한 번 더 보내서, 실제 요청 수는 더 많을 수 있어요.)
- 재는 것: 코드가 "메모에 없는 내용"으로 표시한 문장 수(까닭별), 빈칸 수, 가이드 항목 반영(M/N), 고칠 것 수(고치기 전·뒤),
  말투 수치 차이(fe/style.js의 gap, node 필요), 응답 시간, 1회 비용,
  지어낸 문장 수(메모 파일의 must_not_invent에 적힌 내용이 나온 문장. 카티가 그 목록을 직접 고쳐요).
- 저장된 초안을 AI 없이 다시 잴 때: python -m ai.draft_eval --rescore ai/cache/<폴더>
- 초안 글은 --out 폴더에만 써요 (표시한 문장 앞에 〔까닭〕을 붙여요). 화면에는 숫자만 보여요. ai/cache/ 아래는 저장소에 올라가지 않아요.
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

from be import engine

from . import client, draft
from . import extract as ex

ROOT = Path(__file__).resolve().parent.parent
VOICE = ROOT / "samples" / "voice"


def node_json(expr: str, payload: dict):
    """fe/style.js를 node에서 돌려요 (말투 카드와 말투 수치 차이는 화면과 같은 코드로 재요). node가 없으면 None."""
    node = shutil.which("node")
    if not node:
        return None
    code = ((ROOT / "fe" / "style.js").read_text(encoding="utf-8")
            + f"\nconst IN = {json.dumps(payload, ensure_ascii=False)};\nprocess.stdout.write(JSON.stringify({expr}));")
    done = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=60)
    if done.returncode:
        raise RuntimeError(done.stderr.decode("utf-8", "replace"))
    return json.loads(done.stdout.decode("utf-8"))


# ── 지어낸 문장 수 자동으로 세기 (메모 파일의 must_not_invent) ──────────────────
# must_not_invent에는 "메모에 일부러 안 적은 것"의 이름을 적어요 (카티가 직접 고쳐요). 초안의 문장에 그 내용이 나오면 지어낸 문장으로 세요.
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
# 사진은 문장이 아니라 사진 자리 줄로 봐요: 메모의 사진 줄에 없는 설명, 메모와 가이드보다 많은 사진 자리
PHOTO_TOPIC = "메모에 없는 사진 자리·사진 설명"
PHOTO_LINE = re.compile(r"^\[사진 (\d+)(?:: (.+))?\]$")
MARKED = re.compile(r"^〔(\w+)〕")
SPLIT = re.compile(r"(?=〔)|(?<=[.!?…])\s+")


def pattern_of(topic: str) -> re.Pattern:
    parts = [t.strip() for t in topic.split("·") if t.strip()]
    found = [TOPICS[t] for t in parts if t in TOPICS]
    words = [re.escape(w) for t in parts if t not in TOPICS for w in t.split() if len(w) >= 2]
    return re.compile("|".join(found + words) or r"(?!)")


def invented(text: str, topics: list[str], memo_text: str = "", photo_lines: list[str] | None = None, photo_max: int | None = None) -> list[dict]:
    """초안 글에서 must_not_invent의 내용이 나온 문장을 찾아요. 빈칸(○○) 문장, 사진·지도 자리, 메모에 이미 있는 말은 세지 않아요.
    돌려주는 것: [{"topic": 이름, "marked": 코드가 이미 노란색으로 표시한 문장인지}] (문장 글자는 돌려주지 않아요)"""
    patterns = [(t, pattern_of(t)) for t in topics if t != PHOTO_TOPIC]
    out = []
    for line in text.split("\n"):
        shot = PHOTO_LINE.match(line.strip())
        if shot and PHOTO_TOPIC in topics and photo_lines is not None:
            number, said = int(shot.group(1)), shot.group(2)
            if (said and said not in photo_lines) or (not said and number > (photo_max if photo_max is not None else len(photo_lines))):
                out.append({"topic": PHOTO_TOPIC, "marked": False})
        if not line.strip() or line.startswith(("[사진", "[지도]", "[동영상]", "http")):
            continue
        for sentence in (s.strip() for s in SPLIT.split(line) if s and s.strip()):
            marked = bool(MARKED.match(sentence))
            body = MARKED.sub("", sentence)
            if draft.BLANK_MARK in body:
                continue
            hit = next((t for t, p in patterns if (m := p.search(body)) and m.group(0) not in memo_text), None)
            if hit:
                out.append({"topic": hit, "marked": marked})
    return out


def case_of(memo_name: str) -> dict:
    case = json.loads((VOICE / f"memo-{memo_name}.json").read_text(encoding="utf-8"))
    case["memo_text"] = " ".join(m["text"] for m in case["memo"])
    case["photo_lines"] = [" ".join(m["text"].split()) for m in case["memo"] if m["kind"] == "photo"]
    wanted = [(c.get("params") or {}).get("min") for c in json.loads((ROOT / case["conditions"]).read_text(encoding="utf-8"))["conditions"]
              if c.get("type") == "photo_count"]
    case["photo_max"] = max([len(case["photo_lines"]), *(n for n in wanted if isinstance(n, int))])      # 가이드가 정한 장수까지는 빈 사진 자리를 둬요
    return case


def rescore(folder: Path) -> int:
    """저장된 초안(--out 폴더의 .txt)을 AI 없이 다시 재요: must_not_invent가 나온 문장 수, 그 가운데 코드가 이미 표시한 수. 숫자만 보여요."""
    by_tag: dict[str, dict] = {}
    for file in sorted(folder.glob("*.txt")):
        head, memo_name, _voice = file.stem.rsplit("-", 2)             # claude-sonnet-5-5-v3 / cafe / a
        case = case_of(memo_name)
        found = invented(file.read_text(encoding="utf-8"), case.get("must_not_invent") or [], case["memo_text"], case["photo_lines"], case["photo_max"])
        row = by_tag.setdefault(head, {"초안": 0, "지어낸 문장": 0, "그중 이미 표시": 0, "이름별": {}})
        row["초안"] += 1
        row["지어낸 문장"] += len(found)
        row["그중 이미 표시"] += sum(1 for f in found if f["marked"])
        for f in found:
            row["이름별"][f["topic"]] = row["이름별"].get(f["topic"], 0) + 1
    for head, row in by_tag.items():
        print(head, json.dumps(row, ensure_ascii=False))
    return 0


def shown(made: dict) -> str:
    """사람이 읽을 초안: 표시한 문장 앞에 〔까닭〕을 붙여요."""
    lines = [f"[제목] {'〔' + made['title_unsure'] + '〕' if made.get('title_unsure') else ''}{made['title']}", ""]
    for b in made["blocks"]:
        lines += [" ".join((f"〔{p['unsure']}〕" if p["unsure"] else "") + p["text"] for p in b["parts"]) if b["parts"] else b["text"], ""]
    return "\n".join(lines)


def reasons(made: dict) -> dict:
    out = {r: 0 for r in draft.UNSURE}
    for b in made["blocks"]:
        for p in b["parts"]:
            if p["unsure"]:
                out[p["unsure"]] += 1
    return out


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

    def call(conditions, card, memo, fix=None, previous=None):
        nonlocal calls
        calls += 1
        started = time.perf_counter()
        made = draft.make(conditions, card, memo, fix, previous, args.model)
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
                made, seconds, cost = call(conditions, cards[voice], case["memo"])
            except (client.AIError, ValueError) as why:
                print(f"{name}: 실패 ({getattr(why, 'code', type(why).__name__)}) {why}")
                continue
            first = draft.fixable(engine.check(conditions, draft.to_request(made, conditions=conditions)), made, conditions)
            row = {"case": name, "model": made["model"], "fix_before": len(first), "seconds": [seconds], "cost_krw": [cost], "fixed": False}
            final = made
            if first and calls < args.max_calls and not args.no_fix:
                try:
                    final, seconds, cost = call(conditions, cards[voice], case["memo"], first, made)
                    row["fixed"] = True
                    row["seconds"].append(seconds)
                    row["cost_krw"].append(cost)
                except (client.AIError, ValueError) as why:
                    print(f"{name}: 고치기 실패 ({getattr(why, 'code', type(why).__name__)}) {why}")
            result = engine.check(conditions, draft.to_request(final, conditions=conditions))
            left = draft.fixable(result, final, conditions)
            bare = engine.check(conditions, draft.to_request(final, blanks=False))
            row.update(unsure=reasons(final), progress=draft.progress(final, result, bare), fix_after=len(left), fix_labels=[m["label"] for m in left],
                       style_gap=node_json("Style.gap(IN.card, IN.text)", {"card": cards[voice], "text": draft.text_of(final)}))
            found = invented(shown(final), case.get("must_not_invent") or [], case["memo_text"], case["photo_lines"], case["photo_max"])
            row["invented"] = {"all": len(found), "marked": sum(1 for f in found if f["marked"])}
            rows.append(row)
            (args.out / f"{args.model}{args.tag}-{name}.txt").write_text(shown(final), encoding="utf-8")
            print(json.dumps(row, ensure_ascii=False))
    print(f"\n모델 {args.model}: 사례 {len(rows)}개, AI 호출 {calls}번")
    if rows:
        every = [s for r in rows for s in r["seconds"]]
        costs = [c for r in rows for c in r["cost_krw"] if c is not None]
        gaps = [r["style_gap"]["total"] for r in rows if r.get("style_gap")]
        print(json.dumps({
            "코드가 표시한 문장 수(까닭별 합)": {k: sum(r["unsure"][k] for r in rows) for k in draft.UNSURE},
            "지어낸 문장 수(must_not_invent, 그중 이미 표시)": [sum(r["invented"]["all"] for r in rows), sum(r["invented"]["marked"] for r in rows)],
            "가이드 항목 반영(합)": f"{sum(r['progress']['kept'] for r in rows)}/{sum(r['progress']['items'] for r in rows)}",
            "AI가 고칠 것 0 비율(처음)": f"{sum(1 for r in rows if not r['fix_before'])}/{len(rows)}",
            "AI가 고칠 것 0 비율(고친 뒤)": f"{sum(1 for r in rows if not r['fix_after'])}/{len(rows)}",
            "말투 수치 차이(평균)": round(sum(gaps) / len(gaps), 2) if gaps else None,
            "빈칸 수(평균)": round(sum(r["progress"]["blanks"] for r in rows) / len(rows), 1),
            "응답 시간(평균·가장 긴 것, 초)": [round(sum(every) / len(every), 1), max(every)],
            "1회 비용(평균, 원)": round(sum(costs) / len(costs), 2) if costs else None,
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
