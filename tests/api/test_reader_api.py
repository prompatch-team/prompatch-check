"""독자 엔진 주소(/api/reader) 테스트. 실행: python -m unittest tests.api.test_reader_api

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게 이름은 전부 지어낸 것이에요.
"""
import json
import unittest
from pathlib import Path
from unittest import mock

from packages.extractor import client as ai_client
from packages.reader import reader as ai_reader
from tests.reader.test_reader import answer, conds
from tests.api.test_server import ServerCase, captured, load, needs_server, server

ROOT = Path(__file__).resolve().parents[2]
SECRET = "솔바람골목비밀메모"                    # 기록에 새면 안 되는 표시 글자
DOC = conds("시장 백반 맛집")
REQUEST = load("packages/contracts", "reader-request.example.json")
REAL_SWITCH = server.reader_on              # 시험 틀이 켜 두기 전의 진짜 스위치


@needs_server
class ReaderApi(ServerCase):
    def setUp(self):
        super().setUp()
        self.calls = []

        def fake(request):
            self.calls.append(request)
            return answer(), {"input_tokens": 2000, "output_tokens": 500, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}

        for target, value in ((ai_reader, ("call_llm", fake)), (server, ("reader_on", lambda: True))):
            patcher = mock.patch.object(target, *value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def ask(self, conditions=None, **more):
        return self.post("/api/reader", {"conditions": conditions or DOC, "request": {**REQUEST, **more}})

    def test_on_by_default_and_off_with_zero(self):
        with mock.patch.dict("os.environ", {server.READER_ENV: "0"}), mock.patch.object(server, "reader_on", REAL_SWITCH):
            self.assertEqual(self.ask().status_code, 404)
        self.assertEqual(self.calls, [])
        with mock.patch.dict("os.environ", {}, clear=False), mock.patch.object(server, "reader_on", REAL_SWITCH):
            import os
            os.environ.pop(server.READER_ENV, None)
            r = self.ask()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("promreader", r.json())
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        for name in ("PROMPATCH_READER", "PROMPATCH_READER_MODEL"):
            self.assertIn(name + "=\n", env + "\n")

    def test_returns_the_reader_contract_and_logs_numbers_only(self):
        with captured() as logs:
            r = self.ask(guide_text=REQUEST["guide_text"] + "\n" + SECRET, product_name="노을빛백반")
        self.assertEqual(r.status_code, 200, r.text)
        got = r.json()
        self.assertEqual(server.shape_errors("reader-result", got), [])
        self.assertEqual((got["model"], len(self.calls)), ("claude-haiku-5-5", 1))
        self.assertIn(SECRET, self.calls[0]["messages"][0]["content"])                # 가이드는 AI로 가요 (가이드 읽기와 같아요)
        event = next(e for e in logs.events if e["event"] == "reader")
        self.assertEqual((event["tries"], event["grade"], event["failed"]), (1, got["hypothesis"]["grade"], False))
        text = "\n".join(logs.output)
        for secret in (SECRET, "노을빛백반", got["readers"][0]["who"]):                 # 가이드·이름·결과 글은 기록에 남지 않아요
            self.assertNotIn(secret, text)

    def test_ai_ban_needs_the_warning_first(self):
        banned = json.loads(json.dumps(DOC))
        banned["ai_ban"] = {"banned": True, "quotes": [{"text": "생성형 AI 이용 불가", "start": 0, "end": 11}]}
        self.assertEqual(self.ask(banned).status_code, 422)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.ask(banned, ban_ack=True).status_code, 200)

    def test_bad_shapes_limits_and_failures(self):
        for bad in ({"guide_text": ""}, {"keywords": ["가"] * 11}, {"extra": 1}):
            self.assertEqual(self.ask(**bad).status_code, 422, bad)                   # 모양이 다르면 AI를 부르기 전에 거절
        self.assertEqual(self.calls, [])
        with mock.patch.object(server, "DRAFT_PER_IP", 1), mock.patch.object(server, "limiters", server.new_limiters()):
            self.assertEqual([self.ask().status_code for _ in range(2)], [200, 429])     # 초안·추천 제목과 같은 한도예요

        def broken(request):
            raise ai_client.AIError(ai_client.AI_TIMEOUT, "시간 초과") from ValueError(SECRET)
        with mock.patch.object(ai_reader, "call_llm", broken), captured() as logs:
            r = self.ask(guide_text=REQUEST["guide_text"] + SECRET)
        self.assertEqual((r.status_code, r.json()), (502, {"error": f"{server.READER_RETRY}."}))
        self.assertNotIn(SECRET, "\n".join(logs.output))
        with mock.patch.object(server.recorded, "active", lambda ready: True):
            self.assertEqual(self.ask().status_code, 503)                             # 저장된 응답 모드에는 AI가 없어요


class Switch(unittest.TestCase):
    def test_the_switch_is_off_only_for_zero(self):
        for value, on in (("", True), ("0", False), (" 0 ", False), ("1", True)):
            with mock.patch.dict("os.environ", {server.READER_ENV: value}):
                self.assertEqual(server.reader_on(), on, value)


@needs_server
class TitleCheckApi(ServerCase):
    """제목 다시 점검 (2026-12-06 밤 카티 결정): 고르거나 고친 제목 하나를 코드로만 다시 봐요. AI를 부르지 않고 제목을 기록에 남기지 않아요."""

    def test_a_changed_title_is_checked_by_code_without_ai_and_nothing_is_logged(self):
        def no_ai(*a, **k):
            raise AssertionError("제목 다시 점검은 AI를 부르지 않아요")
        ask = lambda title, **more: self.post("/api/title-check", {"conditions": DOC, "request": {"version": "0.1", "title": title, **more}})
        with mock.patch.object(ai_reader, "call_llm", no_ai), mock.patch.object(ai_client, "call", no_ai, create=True), captured() as logs:
            fine = ask("시장 백반 맛집에서 반찬 여섯 가지 점심")
            lost = ask(SECRET + " 내돈내산 점심", guide_text=REQUEST["guide_text"], product_name="노을빛백반")
        self.assertEqual((fine.status_code, fine.json()), (200, {"version": "0.1", "items": []}))
        self.assertEqual([(x["code"], x["status"]) for x in lost.json()["items"]], [("keyword", "missing"), ("denial", "missing")])
        self.assertEqual([(e["event"], e["items"]) for e in logs.events if e["event"] == "title_check"], [("title_check", 0), ("title_check", 2)])
        for secret in (SECRET, "노을빛백반", "내돈내산"):                               # 제목·이름은 기록에 남지 않아요
            self.assertNotIn(secret, "\n".join(logs.output))
        self.assertEqual(ask("").status_code, 422)                                       # 빈 제목과 주소 칸 같은 모르는 칸은 받지 않아요
        self.assertEqual(ask("점심", url="x").status_code, 422)


if __name__ == "__main__":
    unittest.main()
