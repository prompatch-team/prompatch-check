"""단계별 확인 시험(be/testers.py, /api/reader-step, /api/reader의 redo) 테스트. 실행: python -m unittest be.test_reader_steps

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게 이름은 지어낸 것이에요. 비밀 값도 시험용으로 지어낸 것이에요.
"""
import json
import unittest
from pathlib import Path
from unittest import mock

from ai import reader as ai_reader
from ai.test_reader import answer, conds
from be import testers
from be.test_server import ServerCase, load, needs_server, server

ROOT = Path(__file__).resolve().parent.parent
FAKE_SECRET = "시험용-지어낸-비밀"
DOC = conds("시장 백반 맛집")
REQUEST = load("contracts", "reader-request.example.json")
SECRET_WORD = "솔바람골목비밀메모"              # 기록에 새면 안 되는 표시 글자


class Codes(unittest.TestCase):
    def test_codes_need_the_secret_and_the_right_tag(self):
        with mock.patch.dict("os.environ", {testers.SECRET_ENV: ""}):
            self.assertIsNone(testers.number(f"3-{testers.tag(3, '')}"))        # 비밀이 없으면 어떤 번호도 안 돼요
        with mock.patch.dict("os.environ", {testers.SECRET_ENV: FAKE_SECRET}):
            code = f"3-{testers.tag(3, FAKE_SECRET)}"
            self.assertEqual(testers.number(code), 3)
            self.assertIsNone(testers.number(f"4-{testers.tag(3, FAKE_SECRET)}"))
            self.assertIsNone(testers.number("3-zzzzzz"))
            self.assertIsNone(testers.number(None))
        self.assertIn(testers.SECRET_ENV + "=\n", (ROOT / ".env.example").read_text(encoding="utf-8") + "\n")

    def test_table_counts_numbers_only(self):
        rows = [{"p": 1, "stage": None, "action": "join", "reason": None}, {"p": 1, "stage": "who", "action": "like", "reason": None},
                {"p": 2, "stage": "who", "action": "regen", "reason": "plain"}, {"p": 2, "stage": "click", "action": "regen", "reason": "other"}]
        out = testers.table([json.dumps({"at": "2026-12-05T00:00:00Z", **r}) for r in rows])
        self.assertIn("참가 동의 1명", out)
        self.assertIn("| who | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 |", out)
        self.assertIn("| click | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 1 |", out)
        self.assertIn("| path | 0 | 0 | 0 |", out)


@needs_server
class StepsApi(ServerCase):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.steps = Path(self.tmp.name) / "data" / "reader-steps.jsonl"

        def fake(request):
            self.calls.append(request)
            return answer(title="시장 백반 맛집 반찬 여섯 가지"), {"input_tokens": 2000, "output_tokens": 500}

        for target, value in ((ai_reader, ("call_llm", fake)), (server, ("reader_on", lambda: True)), (testers, ("STEPS_FILE", self.steps)),
                              (server, ("_redos", {})), (server, ("DRAFT_PER_IP", 100))):   # 한도는 초안과 같은 값이라 시험에서만 넉넉히
            patcher = mock.patch.object(target, *value)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = mock.patch.dict("os.environ", {testers.SECRET_ENV: FAKE_SECRET})
        env.start()
        self.addCleanup(env.stop)
        self.code = f"7-{testers.tag(7, FAKE_SECRET)}"
        self.old = self.post("/api/reader", {"conditions": DOC, "request": REQUEST}).json()

    def again(self, stage="click", reason="other", code=None, keep=None, card="card0001"):
        redo = {"participant": code or self.code, "stage": stage, "reason": reason, "card": card, "keep": keep or self.old}
        return self.post("/api/reader", {"conditions": DOC, "request": {**REQUEST, "version": "0.2", "guide_text": REQUEST["guide_text"] + SECRET_WORD,
                                                                         "redo": redo}})

    def rows(self):
        return [json.loads(x) for x in self.steps.read_text(encoding="utf-8").splitlines()] if self.steps.exists() else []

    def test_join_and_like_keep_numbers_only(self):
        self.assertEqual(self.post("/api/reader-step", {"participant": self.code, "action": "join"}).status_code, 200)
        self.assertEqual(self.post("/api/reader-step", {"participant": self.code, "action": "like", "stage": "path"}).status_code, 200)
        self.assertEqual([(r["p"], r["stage"], r["action"], r["reason"]) for r in self.rows()], [(7, None, "join", None), (7, "path", "like", None)])
        self.assertEqual(set(self.rows()[0]), {"at", "p", "stage", "action", "reason"})
        for bad in ({"participant": self.code, "action": "like"}, {"participant": self.code, "action": "like", "stage": "who", "text": "글"},
                    {"participant": self.code, "action": "join", "stage": "who"}, {"participant": self.code, "action": "regen", "stage": "who"}):
            self.assertEqual(self.post("/api/reader-step", bad).status_code, 422, bad)
        self.assertEqual(self.post("/api/reader-step", {"participant": "7-000000", "action": "join"}).status_code, 403)
        with mock.patch.dict("os.environ", {testers.SECRET_ENV: ""}):
            self.assertEqual(self.post("/api/reader-step", {"participant": self.code, "action": "join"}).status_code, 403)
        self.assertEqual(len(self.rows()), 2)
        with mock.patch.object(server, "limiters", server.new_limiters()):
            for _ in range(20):
                self.post("/api/reader-step", {"participant": "7-000000", "action": "join"})
            self.assertEqual(self.post("/api/reader-step", {"participant": self.code, "action": "join"}).status_code, 429)   # 틀린 번호도 한도를 써요

    def test_redo_changes_one_stage_and_logs_a_number_row(self):
        r = self.again("click", "plain")
        self.assertEqual(r.status_code, 200, r.text)
        got = r.json()
        self.assertEqual(got["click"]["title"]["text"], "시장 백반 맛집 반찬 여섯 가지")
        self.assertEqual(got["readers"], self.old["readers"])
        self.assertIn("<keep>", self.calls[-1]["messages"][0]["content"])
        rows = self.rows()
        self.assertEqual([(x["p"], x["stage"], x["action"], x["reason"]) for x in rows], [(7, "click", "regen", "plain")])
        text = self.steps.read_text(encoding="utf-8")
        for leak in (SECRET_WORD, "card0001", "반찬", self.code):
            self.assertNotIn(leak, text)                                     # 글·카드 값·참가 태그는 남기지 않아요

    def test_redo_refuses_bad_codes_old_cards_and_the_path_stage(self):
        n = len(self.calls)
        self.assertEqual(self.again(code="7-000000").status_code, 403)
        self.assertEqual(self.again(stage="path").status_code, 422)
        old = json.loads(json.dumps(self.old))
        old["version"] = "0.1"
        self.assertEqual(self.again(keep=old).status_code, 422)
        self.assertEqual(self.again(keep={"version": "0.2"}).status_code, 422)
        self.assertEqual(len(self.calls), n)                                  # 거절한 요청은 AI를 부르지 않아요

    def test_five_per_stage_per_card(self):
        for _ in range(ai_reader.REDO_MAX):
            self.assertEqual(self.again().status_code, 200)
        r = self.again()
        self.assertEqual(r.status_code, 429)
        self.assertIn("5번까지", r.json()["error"])
        self.assertEqual(self.again(stage="order").status_code, 200)          # 다른 단계는 따로 세요
        self.assertEqual(self.again(card="card0002").status_code, 200)        # 새 카드도 따로 세요


if __name__ == "__main__":
    unittest.main()
