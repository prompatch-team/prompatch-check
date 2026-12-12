"""서버 테스트. 실행: python -m unittest tests.api.test_server

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요.
- 주소 세 개가 contracts 형식대로 주고받는지
- 받은 가이드·원고 글이 로그·파일에 남지 않는지, 밖으로 나가는 연결이 없는지
- 크롬이 있으면 화면까지 붙여서 끝까지 눌러 봐요 (없으면 그 시험만 건너뛰어요)
"""
import contextlib
import functools
import html
import io
import json
import os
import logging
import re
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import uvicorn
    from fastapi.testclient import TestClient
except ImportError:            # 서버 패키지(apps/api/requirements.txt)가 없는 컴퓨터: 서버 시험은 건너뛰어요
    uvicorn = TestClient = None

from packages.extractor import client as ai_client
from packages.extractor import extract as ai_extract
from packages.extractor import judge as ai_judge
from packages.reader import reader as ai_reader
from tests.extractor.test_extract import as_llm_output, said
from packages.checker import engine
from apps.api import events

server = None
if TestClient is not None:
    from apps.api import server

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "apps/web-legacy" / "index.html"


def needs_screen(test):
    """화면(apps/web-legacy/)을 쓰는 시험이에요. 화면 파일을 못 찾으면 건너뛰지 않고 실패해요
    (2026-12-08. 폴더 자리가 바뀌면 바로 알게요. 전에는 조용히 건너뛰었어요)."""
    @functools.wraps(test)
    def run(self, *args, **kwargs):
        self.assertTrue(SCREEN.exists(), f"화면 파일을 못 찾았어요: {SCREEN}")
        return test(self, *args, **kwargs)
    return run


needs_server = unittest.skipIf(server is None, "서버 패키지가 없어요 (pip install -r apps/api/requirements.txt)")


def keys_off():
    """시험 기간 열쇠 스위치를 끈 채로 (기본도 꺼짐이지만 내 PC의 환경 값과 상관없게). 서버를 띄우는 시험이 이것을 써요. 열쇠는 tests/api/test_reader_steps.py가 따로 봐요."""
    return mock.patch.dict(os.environ, {"PROMPATCH_TEST_KEYS": "0"})


@contextlib.contextmanager
def captured():
    """서버 기록(apps/api/events.py, 표준 출력 JSON 한 줄씩)을 모아요. output은 줄 목록이에요."""
    out, box = io.StringIO(), type("Box", (), {})()
    box.output = []
    with contextlib.redirect_stdout(out):
        yield box
    box.output = out.getvalue().splitlines()
    box.events = [json.loads(line) for line in box.output]


SECRET_GUIDE = "솔바람찻집비밀가이드"       # 로그에 새면 안 되는 표시 글자
SECRET_DRAFT = "아무도몰라야하는원고문장"
REAL_CALL_LLM = ai_extract.call_llm      # 시험 틀이 가짜로 바꾸기 전의 진짜 함수 (키가 없을 때의 길을 끝까지 보려고)
ANY_GUIDE = "본문에 키워드를 3회 이상 넣고, 사진은 15장 이상 올려 주세요."   # AI를 부르기 전 막기(의미 없는 글)를 지나는 짧은 가이드


def load(*parts) -> dict:
    return json.loads(ROOT.joinpath(*parts).read_text(encoding="utf-8"))


def text(*parts) -> str:
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def fake_llm(guide: str) -> dict:
    """가이드 글을 보고 그 예시의 조건을 "AI가 뽑은 것처럼" 돌려줘요."""
    fake_llm.calls += 1
    for guide_file, example in (("guide-sample.md", "conditions.example.json"), ("guide-sample-2.md", "conditions.example-2.json")):
        if guide.strip() == text("samples", guide_file).strip():
            return as_llm_output(load("packages/contracts", example))
    return {"campaign_type": "모름", "conditions": []}


fake_llm.calls = 0


def fake_judge(request: dict):
    """정성 판단 자리의 가짜 AI. 받은 조건마다 "지킴"을 돌려줘요 (근거 문장 없음). fake_judge.status로 바꿀 수 있어요."""
    fake_judge.calls += 1
    ids = re.findall(r'"id": "([^"]+)"', request["messages"][0]["content"])
    return {"results": [{"id": i, "status": fake_judge.status, "quote": "", "reason": "가짜 판단이에요"} for i in ids]},         {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 80}


fake_judge.calls = 0
fake_judge.status = "kept"


def fake_reader(request: dict):
    """독자 엔진 자리의 가짜 AI (지어낸 답). 서버를 띄우는 시험이 써요: 점검하면 글 방향 추천을 자동으로 받아서,
    가짜로 바꾸지 않으면 AI 키가 있는 PC에서 진짜 AI를 불러요 (2026-12-07).
    예시 가이드 1(모래알 카페)은 제목이 자유라 추천 제목 셋이 나오고, 예시 가이드 2(바다숲 녹차)는 가이드가 제목을 정해서 나오지 않아요."""
    fake_reader.calls += 1
    cafe = "모래알 카페" in request["messages"][0]["content"]
    who, line, photo, reason, quote, title, more = (
        ("산책하다 쉬어 가는 사람", "좌석이 넉넉해서 오래 앉아 있기 좋았어요.", "매장 외관이 보이는 장면", "오래 앉기 편한 좌석",
         "매장 분위기와 좌석에 대한 솔직한 느낌을 적어 주세요.", "전포동 카페 좌석과 분위기 살펴보기",
         ["전포동 카페 매장 외관부터 좌석까지", "전포동 카페 고를 때 볼 좌석과 지도", "전포동 카페 매장 외관은 어떤 모습일까요?"]) if cafe else
        ("자리에서 차를 마시는 직장인", "사무실 책상에서 바로 타 마시기 좋은 차예요.", "사무실 책상 위에 놓인 제품", "책상에서 바로 타는 차",
         "사무실 책상 위에서 찍은 제품 사진을 1장 이상 넣어주세요.", "", []))
    return {
        "meet": "visit" if cafe else "ship",
        "readers": [{"who": who, "situation": "오후가 긴", "when": "평일 오후에", "wants": "앉기 편한지" if cafe else "타기 쉬운지",
                     "alternative": "근처 다른 곳" if cafe else "다른 티백 차", "quote": ""},
                    *({"who": w, "situation": "", "when": "주말 낮에", "wants": "편한지", "alternative": "다른 곳" if cafe else "다른 차", "quote": ""}
                      for w in ("노트북으로 일하는 사람", "친구와 약속을 잡은 사람"))],
        "reasons": [{"text": reason, "quote": quote}],
        "title": title, "more_titles": more, "sub_keywords": [], "guesses": [],
        "first_lines": [line, "둘째 줄은 협찬 줄 때문에 쓰지 않아요."], "cover_photo": photo,
        "order": [{"part": "처음 본 모습", "why": "무엇인지 먼저 궁금해해요"}, {"part": "써 본 차례", "why": "고를 이유를 보여 줘요"},
                  {"part": "마지막 느낌", "why": "끝까지 읽을 까닭이에요"}],
        "problem_ok": True, "problem_why": "쉴 곳을 찾는 것은 흔한 일이에요", "versus_ok": True, "versus_why": "준비가 짧아요",
        "to_check": [], "shape": "story", "shape_quote": "", "time": "now", "time_quote": "",
    }, {"input_tokens": 1000, "output_tokens": 300}


fake_reader.calls = 0


def no_real_ai(request: dict):
    """진짜 AI로 나가는 한 곳(packages/extractor/client.py의 call) 자리. 서버를 띄우는 시험에서 가짜로 바꾸지 않은 AI 길은 키가 있는 PC에서도
    키가 없을 때처럼 멈추고, 몇 번 왔는지 세요. 시험 끝에 0인지 봐요 (자동 시험은 AI를 부르지 않아요)."""
    no_real_ai.calls += 1
    raise ai_client.AIError(ai_client.AI_NO_KEY, "시험에서는 AI를 부르지 않아요")


no_real_ai.calls = 0


@contextlib.contextmanager
def reader_faked():
    """서버를 띄우는 시험이 같이 써요 (여기와 tests/extension/test_extension.py). 독자 엔진은 가짜 답으로 바꾸고, 그 밖에 가짜로 바꾸지 않은
    AI 길은 진짜 AI 대신 no_real_ai로 보내요. 독자 엔진 스위치는 내 PC의 환경 값과 상관없이 켜요. 끝날 때 no_real_ai에 온 요청이 있으면 실패예요."""
    fake_reader.calls = no_real_ai.calls = 0
    with mock.patch.object(ai_reader, "call_llm", fake_reader), mock.patch.object(ai_client, "call", no_real_ai), \
            mock.patch.dict(os.environ, {server.READER_ENV: "1"}):
        yield
    if no_real_ai.calls:
        raise AssertionError(f"가짜로 바꾸지 않은 AI 요청이 {no_real_ai.calls}번 있었어요. 자동 시험은 AI를 부르지 않아요")


@needs_server
class ServerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.feedback = Path(self.tmp.name) / "data" / "feedback.jsonl"
        fake_llm.calls = fake_judge.calls = 0
        fake_judge.status = "kept"
        for target, value in ((ai_extract, ("call_llm", fake_llm)), (ai_judge, ("call_llm", fake_judge)),
                              (server, ("FEEDBACK_FILE", self.feedback)),
                              (server, ("limiters", server.new_limiters()))):
            patcher = mock.patch.object(target, *value)
            patcher.start()
            self.addCleanup(patcher.stop)
        keys = keys_off()
        keys.start()
        self.addCleanup(keys.stop)
        self.addCleanup(self.tmp.cleanup)
        self.client = TestClient(server.app, raise_server_exceptions=False)

    def post(self, path, payload, **kw):
        return self.client.post(path, json=payload, **kw)


class Api(ServerCase):
    def test_extract_returns_the_conditions_contract(self):
        r = self.post("/api/extract", {"guide": text("samples", "guide-sample-2.md")})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["conditions"]["conditions"], load("packages/contracts", "conditions.example-2.json")["conditions"])
        self.assertEqual((r.json()["dropped"], fake_llm.calls), ([], 1))

    def test_dropped_conditions_are_logged_as_codes_only_and_shown_as_a_notice(self):
        """AI가 낸 조건을 버리면: 서버 기록에는 이유 코드·종류·개수만, 조건표에는 "직접 봐 주세요" 안내가 남아요."""
        guide = "솔바람 찻집 체험단 안내\n사진은 12장 이상 올려 주세요.\n"
        bad = said("length", "사진은 12장 이상 올려 주세요.", "AI가 쓴 비밀 라벨")           # 숫자 없는 글자 수 조건
        with mock.patch.object(ai_extract, "call_llm", lambda g: {"campaign_type": "모름", "conditions": [bad]}), \
                captured() as logs:
            r = self.post("/api/extract", {"guide": guide})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([d["code"] for d in r.json()["dropped"]], ["SCHEMA_INVALID"])
        (notice,) = r.json()["conditions"]["conditions"]
        self.assertEqual((notice["params"]["unverified"], notice["guide_quote"]["text"]), (True, "사진은 12장 이상 올려 주세요."))
        line = " ".join(logs.output)
        self.assertIn("SCHEMA_INVALID:length", line)
        for secret in ("사진은", "비밀 라벨", "솔바람"):
            self.assertNotIn(secret, line)

    def test_check_returns_what_the_engine_returns(self):
        conditions, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        r = self.post("/api/check", {"conditions": conditions, "request": request})
        # 독자 엔진은 기본으로 켜져 있어서 켜졌다는 표시만 더해요 (2026-12-05). 끄면(PROMPATCH_READER=0) 엔진 결과와 바이트까지 같아요
        self.assertEqual((r.status_code, r.json()), (200, {**engine.check(conditions, request), "reader": True}))
        self.assertEqual(r.json()["summary"], {"kept": 1, "missing": 4, "hold": 3})        # 정답지 1의 요약
        with mock.patch.dict("os.environ", {server.READER_ENV: "0"}):
            off = self.post("/api/check", {"conditions": conditions, "request": request})
        self.assertEqual(off.json(), engine.check(conditions, request))
        # 도움이 될 팁은 따로 오고(판정 없음), 있어도 요약 개수는 위와 같아요
        self.assertEqual([(t["kind"], "status" in t) for t in r.json()["tips"]], [("keyword_place", False), ("title_pick", False)])      # 제목 추천 틀 (2026-12-02 밤)
        again = [self.post("/api/check", {"conditions": conditions, "request": request}).json() for _ in range(3)]
        self.assertTrue(all(a == r.json() for a in again))                                   # 같은 원고를 3번 넣어도 같음
        self.assertEqual(fake_llm.calls, 0)                                                  # 점검은 AI를 부르지 않음

    def test_guide_to_result_end_to_end(self):
        doc = self.post("/api/extract", {"guide": text("samples", "guide-sample.md")}).json()["conditions"]
        result = self.post("/api/check", {"conditions": doc, "request": load("packages/contracts", "check-request.example.json")}).json()
        self.assertEqual(result["summary"], {"kept": 1, "missing": 4, "hold": 3})

    def test_wrong_shapes_are_refused_without_echoing_the_text(self):
        request = load("packages/contracts", "check-request.example.json")
        conditions = load("packages/contracts", "conditions.example.json")
        bad = [
            self.post("/api/extract", {"guide": ""}),
            self.post("/api/extract", {"guide": 123}),
            self.post("/api/check", {"conditions": conditions, "request": dict(request, counts_source="auto", draft_text=SECRET_DRAFT)}),
            self.post("/api/check", {"conditions": {"version": "0.1", "conditions": []}, "request": request}),
            self.post("/api/check", {"request": request}),
            self.client.post("/api/check", content=("{" + SECRET_DRAFT).encode(), headers={"content-type": "application/json"}),
            self.client.post("/api/check", content=b"[1, 2]", headers={"content-type": "application/json"}),
        ]
        self.assertEqual([r.status_code for r in bad], [422, 422, 422, 422, 422, 400, 400])
        for r in bad:
            self.assertIn("error", r.json())
            self.assertNotIn(SECRET_DRAFT, r.text)
        self.assertIn("counts_source", bad[2].json()["error"])        # 어디가 틀렸는지는 알려 줘요

    def test_size_limits(self):
        request = load("packages/contracts", "check-request.example.json")
        conditions = load("packages/contracts", "conditions.example.json")
        self.assertEqual(self.post("/api/extract", {"guide": "가" * (server.MAX_GUIDE + 1)}).status_code, 413)
        long = dict(request, draft_text="가" * (server.MAX_DRAFT + 1))
        self.assertEqual(self.post("/api/check", {"conditions": conditions, "request": long}).status_code, 413)
        self.assertEqual(self.client.post("/api/check", content=b"x" * (server.MAX_BODY + 1),
                                          headers={"content-type": "application/json"}).status_code, 413)
        self.assertEqual(fake_llm.calls, 0)

    def test_ai_calls_are_limited_per_address(self):
        with mock.patch.object(server, "EXTRACT_PER_IP", 2), mock.patch.object(server, "PROXY_HOPS", 1):
            codes = [self.post("/api/extract", {"guide": ANY_GUIDE}, headers={"x-forwarded-for": "203.0.113.5"}).status_code
                     for _ in range(3)]
            other = self.post("/api/extract", {"guide": ANY_GUIDE}, headers={"x-forwarded-for": "203.0.113.6"}).status_code
        self.assertEqual((codes, other, fake_llm.calls), ([200, 200, 429], 200, 3))

    def test_ai_failure_gives_a_plain_message(self):
        def broken(guide):
            raise ai_extract.ExtractError("API 키가 맞지 않아요") from ValueError(SECRET_GUIDE)
        with mock.patch.object(ai_extract, "call_llm", broken), captured() as logs:
            r = self.post("/api/extract", {"guide": SECRET_GUIDE + " " + ANY_GUIDE})
        self.assertEqual((r.status_code, r.json()), (502, {"error": "가이드를 읽지 못했어요. 잠시 뒤에 다시 해 주세요."}))
        self.assertNotIn(SECRET_GUIDE, "\n".join(logs.output))

    def test_no_ai_key_says_ai_is_off_and_logs_only_the_code(self):
        """서버에 AI 키가 없으면 503과 블로거용 문구를 줘요. 키 이야기는 서버 기록의 이유 코드에만 남아요."""
        env = {k: v for k, v in os.environ.items() if k not in ai_client.KEY_ENVS}
        # 진짜 길(조건 뽑기 → AI 호출 공통)을 그대로 타요. SDK를 막아 둬서, 부르기 전에 멈추지 않으면 시험이 깨져요
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.dict("sys.modules", {"anthropic": None}), \
                mock.patch.object(ai_extract, "call_llm", REAL_CALL_LLM), captured() as logs:
            r = self.post("/api/extract", {"guide": ANY_GUIDE})
            first = self.post("/api/extract", {"guide": ANY_GUIDE, "ai": False})      # 코드로 읽는 1단계는 그대로 돼요
        self.assertEqual((r.status_code, r.json()), (503, {"error": server.AI_OFF}))
        self.assertEqual(server.AI_OFF, "지금은 AI로 가이드를 읽을 수 없어요. 잠시 뒤 다시 해 주세요.")
        self.assertNotIn("키", r.text.replace("키워드", ""))
        self.assertEqual(first.status_code, 200)
        self.assertEqual([(e["route"], e["code"]) for e in logs.events if e["event"] == "ai_error"], [("extract", ai_client.AI_NO_KEY)])
        # AI 확인(정성 판단)도 같은 이유 코드면 503이에요. 문구는 전과 같아요
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")

        def no_key(req):
            raise ai_client.AIError(ai_client.AI_NO_KEY, "AI 키가 없어요")
        with mock.patch.object(ai_judge, "call_llm", no_key), captured() as logs:
            j = self.post("/api/judge", {"conditions": doc, "request": request})
        self.assertEqual(j.status_code, 503)
        self.assertIn(server.JUDGE_RETRY, j.json()["error"])
        self.assertIn(ai_client.AI_NO_KEY, "\n".join(logs.output))

    def test_feedback_needs_consent_and_stores_only_condition_and_status(self):
        base = {"kind": "condition", "id": "c3", "label": "본문 키워드 4번 이상", "status": "kept"}
        self.assertEqual(self.post("/api/feedback", base).status_code, 422)                          # 동의 없음
        self.assertEqual(self.post("/api/feedback", dict(base, consent="yes")).status_code, 422)      # true가 아님
        self.assertFalse(self.feedback.exists())
        extra = dict(base, consent=True, note=SECRET_DRAFT, draft_text=SECRET_DRAFT, label="가" * 500)
        self.assertEqual(self.post("/api/feedback", extra).json(), {"saved": True})
        saved = [json.loads(line) for line in self.feedback.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(saved), 1)
        self.assertEqual(sorted(saved[0]), ["at", "id", "kind", "label", "status", "type"])
        self.assertEqual((saved[0]["status"], len(saved[0]["label"])), ("kept", 120))
        self.assertNotIn(SECRET_DRAFT, self.feedback.read_text(encoding="utf-8"))
        self.assertEqual(self.post("/api/feedback", dict(base, consent=True, status="wrong")).status_code, 422)


class Privacy(ServerCase):
    def run_everything(self):
        guide = text("samples", "guide-sample.md") + "\n" + SECRET_GUIDE
        request = dict(load("packages/contracts", "check-request.example.json"))
        request["draft_text"] += "\n" + SECRET_DRAFT
        doc = self.post("/api/extract", {"guide": guide}).json()["conditions"]
        self.post("/api/check", {"conditions": doc, "request": request})
        self.post("/api/judge", {"conditions": doc, "request": request})
        self.post("/api/check", {"conditions": doc, "request": dict(request, input_mode="이상한 값")})      # 형식 오류
        self.post("/api/feedback", {"consent": True, "kind": "condition", "id": "c1", "label": "조건", "status": "missing"})
        with mock.patch.object(engine, "check", side_effect=RuntimeError(SECRET_DRAFT)):                   # 서버 안 오류
            crash = self.post("/api/check", {"conditions": doc, "request": request})
        self.assertEqual((crash.status_code, SECRET_DRAFT in crash.text), (500, False))
        self.client.get("/")

    def test_judge_fills_only_qualitative_conditions(self):
        """4단계: 정적 결과는 /api/check 그대로, 정성 조건에만 AI 참고가 붙어요. 상태는 늘 직접 볼 것이에요 (2026-12-01)."""
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        static = self.post("/api/check", {"conditions": doc, "request": request}).json()
        r = self.post("/api/judge", {"conditions": doc, "request": request})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(server.shape_errors("check-result", r.json()), [])
        asked = {c["id"] for c in ai_judge.qualitative(doc)}
        self.assertTrue(asked)
        for before, after in zip(static["results"], r.json()["results"]):
            if before["condition_id"] in asked:
                self.assertEqual(after["status"], "hold")
                self.assertEqual(after["note"], "AI 참고: 지킨 것 같아요. 가짜 판단이에요. 글을 보고 직접 확인해 주세요")
            else:
                self.assertEqual(after, before)
        self.assertEqual(r.json()["principles"], static["principles"])
        self.assertEqual(fake_judge.calls, 1)
        self.assertEqual(r.json()["summary"], static["summary"])            # 개수는 코드로 센 것 그대로예요 (AI가 고칠 것을 늘리지 않아요)

    def test_guide_text_in_the_check_request_is_used_and_not_logged(self):
        """점검 요청에 가이드 글을 같이 보내면 가이드 문장을 그대로 옮긴 곳(p8)이 나와요. 가이드 글은 기록에 남지 않아요."""
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        copied = "이 문장은 가이드와 내 글에 똑같이 들어 있는 지어낸 문장이에요 " + SECRET_GUIDE
        sent = dict(request, draft_text=request["draft_text"] + "\n\n" + copied, guide_text="가이드 안내\n" + copied + "\n")
        with captured() as logs:
            for path in ("/api/check", "/api/judge"):
                r = self.post(path, {"conditions": doc, "request": sent})
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(server.shape_errors("check-result", r.json()), [])
                p8 = [p for p in r.json()["principles"] if p["rule_id"] == "p8"]
                self.assertEqual([(p["status"], len(p["draft_spans"])) for p in p8], [("hold", 1)])
        self.assertNotIn(SECRET_GUIDE, "\n".join(logs.output))
        without = self.post("/api/check", {"conditions": doc, "request": request}).json()
        self.assertNotIn("p8", [p["rule_id"] for p in without["principles"]])       # 보내지 않으면 지금과 같아요
        long = self.post("/api/check", {"conditions": doc, "request": dict(request, guide_text="가" * (server.MAX_GUIDE + 1))})
        self.assertEqual((long.status_code, long.json()["error"]), (413, f"가이드가 너무 길어요. {server.MAX_GUIDE:,}자까지 돼요."))
        # 가이드 글은 AI로 가지 않아요: 글 AI에 보내는 것은 항목의 물음과 내 글뿐이에요
        self.assertNotIn("guide_text", (ROOT / "packages/extractor" / "judge.py").read_text(encoding="utf-8"))

    def test_ai_alone_never_makes_a_text_item_kept_or_missing(self):
        """글 AI가 지켰다고 하든 빠졌다고 하든 화면에는 직접 볼 것으로 나가요. AI가 본 판단은 설명에 남아요."""
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        static = self.post("/api/check", {"conditions": doc, "request": request}).json()
        asked = {c["id"] for c in ai_judge.qualitative(doc)}
        for status, start in (("kept", "AI 참고: 지킨 것 같아요. "), ("missing", "AI 참고: 빠진 것 같아요. "), ("hold", "AI 참고: 가짜 판단이에요")):
            fake_judge.status = status
            with captured() as logs:
                got = self.post("/api/judge", {"conditions": doc, "request": request}).json()
            judged = [r for r in got["results"] if r["condition_id"] in asked]
            self.assertEqual({r["status"] for r in judged}, {"hold"}, status)
            for r in judged:
                self.assertTrue(r["note"].startswith(start), r["note"])
            self.assertEqual(got["summary"]["missing"], static["summary"]["missing"], status)
            self.assertEqual(got["summary"]["kept"], static["summary"]["kept"], status)
            event = next(e for e in logs.events if e["event"] == "judge")
            self.assertEqual((event["lean_kept"], event["lean_missing"]),
                             (len(judged) if status == "kept" else 0, len(judged) if status == "missing" else 0))

    def test_reference_note_keeps_the_ai_lean_and_the_evidence(self):
        item = {"condition_id": "c1", "label": "분위기", "status": "missing", "expected": None, "actual": None, "unit": None,
                "note": "AI 참고: 분위기 이야기가 없어요.", "draft_spans": [{"start": 3, "end": 9}]}
        got = server.as_reference(item)
        self.assertEqual((got["status"], got["note"], got["draft_spans"]),
                         ("hold", "AI 참고: 빠진 것 같아요. 분위기 이야기가 없어요. 글을 보고 직접 확인해 주세요", [{"start": 3, "end": 9}]))
        bare = server.as_reference({**item, "status": "kept", "note": "AI 참고"})
        self.assertEqual(bare["note"], "AI 참고: 지킨 것 같아요. 글을 보고 직접 확인해 주세요")
        unsure = {**item, "status": "hold", "note": "AI 참고: 근거 문장을 내 글에서 못 찾았어요. 글을 보고 직접 확인해 주세요"}
        self.assertEqual(server.as_reference(unsure), unsure)                # AI의 판단을 붙이지 않아요

    def test_judge_failure_keeps_static_and_says_try_later(self):
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        for code in (ai_client.AI_TIMEOUT, ai_client.AI_5XX, ai_client.AI_4XX, ai_client.AI_TRUNCATED, ai_client.AI_NOT_JSON):
            def broken(req, code=code):
                raise ai_client.AIError(code, "실패") from ValueError(SECRET_DRAFT)
            with mock.patch.object(ai_judge, "call_llm", broken), captured() as logs:
                r = self.post("/api/judge", {"conditions": doc, "request": request})
            self.assertEqual(r.status_code, 502)
            self.assertIn(server.JUDGE_RETRY, r.json()["error"])
            self.assertIn(code, "\n".join(logs.output))
            self.assertNotIn(SECRET_DRAFT, "\n".join(logs.output) + r.text)

    def test_judge_is_not_called_for_bad_drafts(self):
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        quotes = "\n".join(c["guide_quote"]["text"] for c in doc["conditions"])
        for draft in ("ㅋㅋㅋㅋㅋㅋ", "가" * 500, quotes, "녹차 " * (server.AI_MAX_DRAFT // 3 + 1)):
            r = self.post("/api/judge", {"conditions": doc, "request": dict(request, draft_text=draft)})
            self.assertIn(r.status_code, (413, 422), draft[:10])
            self.assertIn("AI 확인을 하지 않았어요", r.json()["error"])
        self.assertEqual(fake_judge.calls, 0)
        only_static = {"version": "0.4", "conditions": [c for c in doc["conditions"] if c["countable"]]}
        self.assertEqual(self.post("/api/judge", {"conditions": only_static, "request": request}).status_code, 200)
        self.assertEqual(fake_judge.calls, 0)                       # 정성 조건이 없으면 AI를 부르지 않아요

    def test_judge_shares_the_ai_limit(self):
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        with mock.patch.object(server, "EXTRACT_PER_IP", 2):
            codes = [self.post("/api/judge", {"conditions": doc, "request": request}).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_guide_and_draft_never_reach_logs_or_files(self):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage() + " " + str(record.args) + " " + str(record.exc_info))
        root = logging.getLogger()
        root.addHandler(handler)
        old_level = root.level
        root.setLevel(logging.DEBUG)
        self.addCleanup(lambda: (root.removeHandler(handler), root.setLevel(old_level)))
        out, err = io.StringIO(), io.StringIO()
        before = {p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.run_everything()
        logged = "\n".join(records) + out.getvalue() + err.getvalue()
        self.assertIn('"kind": "RuntimeError"', out.getvalue())                    # 오류 종류는 남기고 (apps/api/events.py, 표준 출력)
        for secret in (SECRET_GUIDE, SECRET_DRAFT, "전포동 카페", "모래알"):         # 글은 남기지 않아요
            self.assertNotIn(secret, logged)
        after = {p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts}
        self.assertEqual(after, before)                                             # 저장소 폴더에 새 파일 없음
        written = "".join(p.read_text(encoding="utf-8") for p in Path(self.tmp.name).rglob("*") if p.is_file())
        self.assertNotIn(SECRET_GUIDE, written)
        self.assertNotIn(SECRET_DRAFT, written)

    def test_no_outgoing_connections_when_ai_is_faked(self):
        """AI 자리를 빼면 서버가 밖으로 여는 연결이 하나도 없어요. (밖으로 나가는 곳은 packages.extractor.extract.call_llm 하나뿐)"""
        opened = []
        real_connect = socket.socket.connect

        def spy(sock, address):
            opened.append(address)
            return real_connect(sock, address)
        with mock.patch.object(socket.socket, "connect", spy), mock.patch.object(socket, "create_connection",
                                                                              side_effect=lambda *a, **k: opened.append(a)):
            self.run_everything()
        # 자기 컴퓨터 안(127.0.0.1)의 연결은 파이썬이 안에서 쓰는 것이라 빼고 봐요
        outside = [a for a in opened if not (isinstance(a, tuple) and a and a[0] in ("127.0.0.1", "::1", "localhost"))]
        self.assertEqual(outside, [])

    def test_crash_under_the_real_server_program_logs_no_text(self):
        """진짜 서버 프로그램(uvicorn)으로 띄워서 오류를 내도, 오류 문장(받은 글이 섞일 수 있음)이 로그에 안 찍혀요."""
        import urllib.error
        import urllib.request
        records = []
        handler = logging.Handler()
        handler.emit = lambda r: records.append(r.getMessage() + " " + str(r.exc_info) + " " + str(getattr(r, "exc_text", "")))
        loggers = [logging.getLogger(n) for n in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "prompatch")]
        for lg in loggers:
            lg.addHandler(handler)
        self.addCleanup(lambda: [lg.removeHandler(handler) for lg in loggers])
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        live = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="debug"))
        thread = threading.Thread(target=live.run, daemon=True)
        err, out = io.StringIO(), io.StringIO()
        with mock.patch.object(engine, "check", side_effect=RuntimeError(SECRET_DRAFT)), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(out):
            thread.start()
            try:
                for _ in range(100):
                    if live.started:
                        break
                    time.sleep(0.05)
                payload = json.dumps({"conditions": load("packages/contracts", "conditions.example.json"),
                                      "request": load("packages/contracts", "check-request.example.json")}).encode()
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/check", data=payload,
                                             headers={"Content-Type": "application/json"})
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(req, timeout=10)
                status, reply = caught.exception.code, caught.exception.read().decode("utf-8")
            finally:
                live.should_exit = True
                thread.join(timeout=10)
        logged = "\n".join(records) + err.getvalue() + out.getvalue()
        self.assertEqual(status, 500)
        self.assertIn("RuntimeError", logged)                      # 오류 종류는 남고
        for secret in (SECRET_DRAFT, "전포동 카페"):                 # 글은 응답에도 로그에도 없어요
            self.assertNotIn(secret, logged)
            self.assertNotIn(secret, reply)

    def test_limits_come_from_env_and_blank_means_default(self):
        with mock.patch.dict("os.environ", {"PP_N": "3", "PP_BLANK": "", "PP_BAD": "많이", "PP_ZERO": "0"}):
            self.assertEqual([server.env_number(n, 10) for n in ("PP_N", "PP_BLANK", "PP_BAD", "PP_ZERO", "PP_NONE")],
                             [3, 10, 10, 10, 10])
        source = text("apps/api", "server.py")
        self.assertLess(source.index("recorded.load_env()"), source.index("EXTRACT_PER_IP = env_number"))

    def test_only_the_ai_module_talks_to_the_outside(self):
        for name in ("apps/api/server.py", "packages/checker/engine.py", "packages/checker/phrases.py", "packages/checker/__main__.py"):
            source = text(name)
            for lib in ("import requests", "urllib.request", "import httpx", "http.client", "import socket", "aiohttp", "anthropic"):
                self.assertFalse(lib in source, f"{name}에 {lib}")
        self.assertEqual(text("packages/extractor", "client.py").count("anthropic.Anthropic("), 1)
        self.assertNotIn("anthropic.Anthropic(", text("packages/extractor", "extract.py"))

    def test_rules_only_extract_is_instant_and_does_not_call_ai(self):
        """나눠 보여 주기 1단계: ai가 false면 코드가 읽은 조건만 돌려주고 AI를 부르지 않아요."""
        guide = text("samples", "guide-sample-2.md")
        before = fake_llm.calls
        with mock.patch.object(ai_extract, "call_llm", fake_llm):
            r = self.post("/api/extract", {"guide": guide, "ai": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(fake_llm.calls, before)
        self.assertTrue(r.json()["conditions"]["conditions"])
        self.assertTrue(all(c.get("source") == "rule" for c in r.json()["conditions"]["conditions"]))
        self.assertEqual(r.json()["form"], "reviewplace")
        general = self.post("/api/extract", {"guide": guide, "ai": False, "form": "general"}).json()   # "바꾸기"에서 일반 가이드
        self.assertIsNone(general["form"])
        # 고정 칸은 읽지 않아요. 협찬 표시와 글자 수 줄은 어느 가이드에서나 코드가 원문에서 메워요 (2026-12-03, AI를 부르지 않아요)
        self.assertEqual(sorted((c["type"], c["source"]) for c in general["conditions"]["conditions"]), [("disclosure", "rule"), ("length", "rule")])

    @needs_screen
    def test_pages_are_served_but_not_scripts_and_tests(self):
        for path, kind in (("/", "text/html"), ("/app.js", "text/javascript"), ("/style.css", "text/css"),
                           ("/api.js", "text/javascript"), ("/privacy.html", "text/html")):
            r = self.client.get(path)
            self.assertEqual((r.status_code, r.headers["content-type"].split(";")[0]), (200, kind), path)
            self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        for path, kind in (("/fonts/Pretendard-Regular.subset.woff2", "font/woff2"), ("/favicon.svg", "image/svg+xml"),
                           ("/og-image.png", "image/png"), ("/fonts/OFL-Pretendard.txt", "text/plain"),
                           ("/assets/landing-reference.png", "image/png")):      # 랜딩 페이지 그림 (리릭님 화면)
            r = self.client.get(path)
            self.assertEqual((r.status_code, r.headers["content-type"].split(";")[0]), (200, kind), path)
        # 화면 폴더에 있어도 화면이 쓰지 않는 파일(selftest.js)과 폴더 밖 파일은 내보내지 않아요
        for path in ("/selftest.js", "/../.env", "/.env", "/README.md", "/apps/api/server.py", "/api/nothing"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        # 화면 폴더에 목록에 없는 파일이 있어도 내보내지 않아요. 그런 파일을 임시 화면 폴더에 두고 봐요
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for name in ("index.html", "CLAUDE.md", "notes.md"):
                (Path(tmp) / name).write_text("x", encoding="utf-8")
            with mock.patch.object(server, "FE", Path(tmp)):
                self.assertEqual(self.client.get("/index.html").status_code, 200)
                for path in ("/CLAUDE.md", "/notes.md"):
                    self.assertEqual(self.client.get(path).status_code, 404, path)
        self.assertIn("max-age", self.client.get("/fonts/Pretendard-Bold.subset.woff2").headers["cache-control"])
        self.assertEqual(self.client.get("/").headers["cache-control"], "no-store")
        page = self.client.get("/없는-주소")                   # 화면 주소가 없으면 사람이 읽는 404 화면, /api/는 JSON
        self.assertEqual((page.status_code, page.headers["content-type"].split(";")[0]), (404, "text/html"))
        self.assertIn("없는 주소예요", page.text)
        self.assertEqual(self.client.get("/api/nothing").json(), {"error": "없는 주소예요."})
        # health는 독자 엔진 스위치가 켜져 있으면 표시만 더해요. 끄면 전과 바이트까지 같아요 (화면이 처음 열 때 한 번 물어요)
        # 켜져 있으면 PromReader 이름표도 같이 줘요 (2026-12-06 카티 결정): 화면이 저장된 옛 추천에 지금 이름을 다시 붙여요. AI를 부르지 않아요
        with mock.patch.dict("os.environ", {server.READER_ENV: "1"}):
            got = self.client.get("/api/health").json()
            self.assertEqual(sorted(got), ["ok", "promreader", "reader"] if server.AI_READY else ["ok", "reader"])
            self.assertEqual((got["ok"], got["reader"]), (True, True))
        if server.AI_READY:
            from packages.reader import promreader_names as names
            table = got["promreader"]
            self.assertEqual(table["order"], list(names.ORDER))
            self.assertEqual(table["axes"]["read"], {"title": names.AXES["read"]["title"], "sides": {
                side: {"letter": names.AXES["read"][side][0], "label": names.AXES["read"][side][1]} for side in ("skim", "full")}})
            self.assertEqual(table["types"], {".".join(key): name for key, (name, _english) in names.TYPES.items()})
            self.assertEqual(len(table["types"]), 16)
            for _name, english in names.TYPES.values():                        # 영어 이름은 싣지 않아요
                self.assertNotIn(english, json.dumps(table, ensure_ascii=False))
            # 캐릭터 그림 16장: 이름표의 네 글자마다 한 장씩 있고, 하루만 들고 있게 해요 (글꼴처럼 길게 잡지 않아요)
            codes = sorted("".join(names.AXES[axis][side][0] for axis, side in zip(names.ORDER, key)) for key in names.TYPES)
            self.assertEqual(sorted(k for k in server.STATIC if k.startswith("assets/")), ["assets/landing-reference.png"] + [f"assets/promreader/{c}.png" for c in codes])      # 랜딩 그림 하나 + 캐릭터 그림
            for code in codes:
                face = self.client.get(f"/assets/promreader/{code}.png")
                self.assertEqual((face.status_code, face.headers["content-type"], face.headers["cache-control"]), (200, "image/png", "public, max-age=86400"), code)
                self.assertEqual(face.content[:8], b"\x89PNG\r\n\x1a\n", code)
        self.assertEqual(self.client.get("/assets/promreader/GHWV.png").status_code, 404)      # 옛 글자나 목록 밖 이름은 없어요
        self.assertEqual(self.client.get("/assets/promreader/GHWV.png").headers["cache-control"], "no-store")
        with mock.patch.dict("os.environ", {server.READER_ENV: "0"}):
            self.assertEqual(self.client.get("/api/health").content, b'{"ok":true}')


@needs_server
class Browser(unittest.TestCase):
    """서버를 진짜로 띄우고(가짜 AI), 크롬에서 화면을 끝까지 눌러 봐요."""

    @needs_screen
    def test_screen_with_live_server(self):
        from tests.web_legacy.test_fe import find_chrome
        chrome = find_chrome()
        if not chrome:
            self.skipTest("크롬을 찾지 못했어요. CHROME 환경 변수에 경로를 넣으면 돌려요")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                mock.patch.object(ai_extract, "call_llm", fake_llm), \
                mock.patch.object(ai_judge, "call_llm", fake_judge), \
                mock.patch.object(server, "FEEDBACK_FILE", Path(tmp) / "feedback.jsonl"), \
                mock.patch.object(server, "limiters", server.new_limiters()), reader_faked(), \
                keys_off(), mock.patch.dict(server.STATIC, {"selftest.js": ("selftest.js", "text/javascript; charset=utf-8")}):
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            live = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning"))
            thread = threading.Thread(target=live.run, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if live.started:
                        break
                    time.sleep(0.05)
                self.assertTrue(live.started, "서버가 뜨지 않았어요")
                done = subprocess.run(
                    [chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}/chrome",
                     "--virtual-time-budget=20000", "--dump-dom", f"http://127.0.0.1:{port}/#selftest-server"],
                    capture_output=True, timeout=180)
                saved = (Path(tmp) / "feedback.jsonl").read_text(encoding="utf-8") if (Path(tmp) / "feedback.jsonl").exists() else ""
            finally:
                live.should_exit = True
                thread.join(timeout=10)
        dom = done.stdout.decode("utf-8", "replace")
        failed = [html.unescape(t) for good, t in re.findall(r'<li data-pass="(\w+)">(.*?)</li>', dom) if good != "true"]
        report = re.search(r'id="selftest"[^>]*>서버 자체 시험 (\d+)/(\d+) 통과<', dom)
        self.assertIsNotNone(report, "서버 자체 시험 결과가 화면에 나오지 않았어요")
        self.assertEqual(failed, [])
        self.assertGreaterEqual(int(report.group(2)), 17)                                      # 4단계 시험 7개 포함
        # 2026-12-07: 점검하면 글 방향 추천을 자동으로 받아요. 가짜 독자 엔진이 예시 가이드 1·2에 한 번씩 답했어요 (진짜 AI로는 가지 않아요: reader_faked)
        self.assertEqual(fake_reader.calls, 2)
        self.assertIn("추천 제목을 고르면 그 제목만 코드로 다시 보고 추천 카드 안에만 보여 줌", dom)
        # 2026-12-04: 점검하기를 누르면 먼저 묻고 기본은 켬 ("예시로 해 보기"는 뺐어요). 2026-12-05: 고르는 창에서 점검을 고르면 가운데 동의 창이 떠요
        self.assertIn('점검하기에서 점검을 고르면 가운데 동의 창이 뜨고, "세부 항목까지 함께 점검하기"가 기본으로 켜져 있음', dom)
        self.assertEqual([json.loads(line)["id"] for line in saved.splitlines()], ["c3"])    # 동의한 피드백 1건이 저장됨



class Events(ServerCase):
    """9단계: 서버 기록은 log_event 하나로, JSON 한 줄씩. 숫자·코드만 남고 글은 남지 않아요."""

    def test_log_event_writes_one_json_line_and_drops_text(self):
        with captured() as logs:
            events.log_event("check", check_ms=3, code="AI_TIMEOUT", note=SECRET_DRAFT, dropped={"SCHEMA_INVALID:length": 1},
                             nested={"a": {"b": 1}}, items=[1, 2], **{"한글키": 1})
        (line,) = logs.output
        record = json.loads(line)
        self.assertEqual((record["event"], record["check_ms"], record["code"]), ("check", 3, "AI_TIMEOUT"))
        self.assertEqual((record["note"], record["nested"], record["items"]), ("?", {"a": "?"}, "?"))
        self.assertEqual(record["dropped"], {"SCHEMA_INVALID:length": 1})
        self.assertNotIn("한글키", record)
        self.assertNotIn(SECRET_DRAFT, line)

    def test_check_records_time_counts_and_no_text(self):
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        with captured() as logs:
            self.post("/api/check", {"conditions": doc, "request": dict(request, draft_text=SECRET_DRAFT + request["draft_text"])})
        (record,) = [e for e in logs.events if e["event"] == "check"]
        self.assertEqual(record["route"], "check")
        self.assertIsInstance(record["check_ms"], int)
        self.assertEqual(record["conditions"], len(doc["conditions"]))
        self.assertEqual(record["conditions_static"] + record["conditions_qualitative"] + record["conditions_outside"],
                         len(doc["conditions"]))
        self.assertNotIn("anomaly", record)
        self.assertNotIn(SECRET_DRAFT, "\n".join(logs.output))

    def test_timing_records_only_numbers(self):
        """화면이 잰 첫 결과·전체 결과까지 시간(2026-11-27). 숫자만 받고 숫자만 남겨요."""
        with captured() as logs:
            ok = self.post("/api/timing", {"first_ms": 820, "full_ms": 5400, "ai": "done"})
            failed = self.post("/api/timing", {"first_ms": 700, "full_ms": None, "ai": "failed"})
            for bad in ({"first_ms": SECRET_DRAFT, "full_ms": 1, "ai": "done"}, {"first_ms": 1, "full_ms": 1, "ai": SECRET_DRAFT},
                        {"first_ms": -1, "full_ms": 1, "ai": "done"}, {"first_ms": True, "full_ms": 1, "ai": "done"}):
                self.assertEqual(self.post("/api/timing", bad).status_code, 422)
        self.assertEqual((ok.status_code, failed.status_code), (200, 200))
        timing = [e for e in logs.events if e["event"] == "timing"]
        self.assertEqual([(e["first_ms"], e["full_ms"], e["ai"]) for e in timing], [(820, 5400, "done"), (700, None, "failed")])
        self.assertNotIn(SECRET_DRAFT, "\n".join(logs.output))

    def test_ai_calls_log_cost_in_won(self):
        from packages.extractor import client as ai_client
        usage = {"input_tokens": 1500, "output_tokens": 1000, "cache_read_input_tokens": 4000, "cache_creation_input_tokens": 0}
        with mock.patch.dict(os.environ, {ai_client.KRW_ENV: "1400"}):
            won = ai_client.cost_krw(usage, "claude-haiku-5-5")
            self.assertEqual(won, round((1500 * 0.10 + 1000 * 0.50 + 4000 * 0.01) / 1e6 * 1400, 3))
            self.assertIsNone(ai_client.cost_krw(usage, "모르는-모델"))
            self.assertEqual(server.tokens(usage)["cost_krw"], won)

    def test_zero_conditions_is_flagged(self):
        request = load("packages/contracts", "check-request.example.json")
        with captured() as logs:
            self.post("/api/check", {"conditions": {"version": "0.4", "platform": None, "campaign_type": None, "conditions": []},
                                     "request": request})
        (record,) = [e for e in logs.events if e["event"] == "check"]
        self.assertEqual((record["conditions"], record["anomaly"]), (0, "NO_CONDITIONS"))

    def test_ai_calls_record_time_tokens_and_cache_reads(self):
        with captured() as logs:
            self.post("/api/extract", {"guide": text("samples", "guide-sample-2.md")})
        (record,) = [e for e in logs.events if e["event"] == "extract"]
        self.assertIsInstance(record["ai_ms"], int)
        for key in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "conditions_static",
                    "conditions_qualitative", "dropped"):
            self.assertIn(key, record)

    def test_output_place_is_decided_in_one_function(self):
        source = (Path(server.__file__).parent / "events.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("sys.stdout.write("), 1)
        self.assertIn("def _write(", source)
        for name in ("apps/api/server.py", "packages/checker/engine.py"):
            code = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("print(", code)
            self.assertNotIn("logging.getLogger", code)


class ManyPosts(ServerCase):
    def test_two_posts_in_one_paste_are_refused_before_checking(self):
        doc, request = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        two = "첫 글\n프로파일\n가나다 ・ 2026. 1. 2. 10:00\n본문\n\n둘째 글\n프로파일\n가나다 ・ 2026. 1. 3. 10:00\n본문"
        for path in ("/api/check", "/api/judge"):
            r = self.post(path, {"conditions": doc, "request": dict(request, draft_text=two)})
            self.assertEqual((r.status_code, r.json()["error"]), (422, server.MANY_POSTS))
        one = self.post("/api/check", {"conditions": doc, "request": dict(request, draft_text=two.split("\n\n")[0])})
        self.assertEqual(one.status_code, 200)


@needs_server
class Places(unittest.TestCase):
    """서버가 폴더 자리로 켜고 끄는 것 셋. 자리를 놓치면 오류 없이 꺼지기만 해서, 이 저장소에서는 켜져 있는지 따로 봐요 (2026-12-08)."""

    def test_ai_code_is_found(self):
        self.assertTrue(server.AI_READY, "AI 코드 자리를 못 찾았어요. 서버가 저장된 응답으로만 돌아요")

    def test_extension_is_found(self):
        self.assertTrue(server.EXT_READY, "확장 폴더나 화면 파일 자리를 못 찾았어요. 확장 zip 주소가 404가 돼요")

    def test_screen_folder_is_found(self):
        self.assertTrue((server.FE / "index.html").is_file(), f"화면 폴더를 못 찾았어요: {server.FE}. 모든 화면 주소가 404가 돼요")


if __name__ == "__main__":
    unittest.main()
