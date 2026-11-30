"""무료·유료 판정과 사용량, 관리자 지표 시험. 서버가 계정 기준으로 세고 잠가요 (화면에서만 막지 않아요).

AI와 카카오·구글은 부르지 않아요 (가짜 로그인과 가짜 AI 응답). 실행: python -m unittest be.test_plan
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ai import client as ai_client
from ai import draft as ai_draft
from be import auth, db, plan
from be.test_draft_api import DOC, REQUEST, answer
from be.test_server import ServerCase, needs_server

ORIGIN = {"Origin": auth.ORIGIN}
USAGE = {"input_tokens": 3000, "output_tokens": 800, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


@needs_server
class Plan(ServerCase):
    def setUp(self):
        super().setUp()
        self.conf = Path(tempfile.mkdtemp()) / "plan.private.json"
        self.env = mock.patch.dict("os.environ", {"PROMPATCH_FAKE_LOGIN": "1", "PROMPATCH_HMAC_SECRET": "test-secret",
                                                  "PROMPATCH_PLAN_FILE": str(self.conf), "PROMPATCH_ENFORCE": ""})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.fail_ai = False

        def fake(request):
            if self.fail_ai == "crash":
                raise RuntimeError("시험용 예상 못 한 실패")
            if self.fail_ai:
                raise ai_client.AIError("TIMEOUT", "시험용 실패")
            return answer(), USAGE

        patcher = mock.patch.object(ai_draft, "call_llm", fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def numbers(self, free=None, price=None):
        self.conf.write_text(json.dumps({"free_ai_drafts": free, "price_krw": price}), encoding="utf-8")

    def login(self, user="alice"):
        self.client.get(f"/auth/fake/start?user={user}")                           # 처음이면 동의 화면까지 가요
        r = self.client.post("/api/consent", json={"terms": True, "privacy": True, "age14": True}, headers=ORIGIN)
        return r

    def me(self):
        return self.client.post("/api/me", json={}, headers=ORIGIN).json()

    def draft(self, **more):
        return self.post("/api/draft", {"conditions": DOC, "request": {**REQUEST, **more}})

    def usage(self):
        with db.get().tx() as q:
            return q("SELECT feature, period, count FROM usage")

    def test_counts_but_does_not_lock_by_default(self):
        self.numbers(free=2)
        self.login()
        for _ in range(3):
            self.assertEqual(self.draft().status_code, 200)
        self.assertEqual(self.me()["trial_left"], 0)
        self.assertEqual(self.usage(), [("ai_draft", "trial", 3)])
        self.assertFalse(self.me()["enforce"])

    def test_enforce_needs_login_and_stops_at_the_trial(self):
        self.numbers(free=2)
        with mock.patch.dict("os.environ", {"PROMPATCH_ENFORCE": "1"}):
            r = self.draft()
            self.assertEqual((r.status_code, r.json()["error"]), (401, plan.LOGIN_FIRST))
            self.login()
            first = self.draft().json()
            self.assertEqual([self.draft().status_code for _ in range(2)], [200, 402])
            self.assertEqual(self.draft().json()["error"], plan.OVER["ai_draft"])
            polish = self.draft(fix=first["fix"], previous={"title": first["title"], "blocks": first["blocks"]})
            self.assertEqual(polish.status_code, 402)                                 # 더 다듬기는 점검 패스에서만
            self.assertEqual(self.me()["trial_left"], 0)

    def test_failed_ai_gives_the_count_back(self):
        self.numbers(free=1)
        with mock.patch.dict("os.environ", {"PROMPATCH_ENFORCE": "1"}):
            self.login()
            self.fail_ai = True
            self.assertEqual(self.draft().status_code, 502)
            self.assertEqual(self.me()["trial_left"], 1)
            self.fail_ai = "crash"                                                    # AI 말고 다른 데서 실패해도 되돌려요
            self.assertEqual(self.draft().status_code, 500)
            self.assertEqual(self.me()["trial_left"], 1)
            self.fail_ai = False
            self.assertEqual(self.draft().status_code, 200)
            self.assertEqual(self.me()["trial_left"], 0)

    def test_pass_plan_is_not_stopped(self):
        self.numbers(free=0)
        with mock.patch.dict("os.environ", {"PROMPATCH_ENFORCE": "1"}):
            self.login()
            self.assertEqual(self.draft().status_code, 402)
            with db.get().tx() as q:
                q("UPDATE accounts SET plan = 'pass'")
            self.assertEqual(self.draft().status_code, 200)
            self.assertIsNone(self.me()["trial_left"])

    def test_leaving_and_coming_back_keeps_only_the_trial_count(self):
        self.numbers(free=2)
        self.login()
        self.draft()
        self.draft()
        self.assertEqual(self.client.post("/api/account/delete", json={"confirm": True}, headers=ORIGIN).json(), {"ok": True})
        with db.get().tx() as q:
            marks = q("SELECT used, keep_until FROM trial_marks")
            self.assertEqual(q("SELECT COUNT(*) FROM accounts")[0][0], 0)
        self.assertEqual([m[0] for m in marks], [2])
        self.assertEqual(self.login().status_code, 200)                              # 같은 사람이 다시 가입
        self.assertEqual(self.me()["trial_left"], 0)
        with db.get().tx() as q:
            self.assertEqual(q("SELECT COUNT(*) FROM trial_marks")[0][0], 0)          # 이어 받은 흔적은 지워요
        self.login("bob")                                                             # 다른 사람은 처음부터
        self.assertEqual(self.me()["trial_left"], 2)

    def test_reserve_never_goes_over_the_limit(self):
        self.numbers(free=3)
        with mock.patch.dict("os.environ", {"PROMPATCH_ENFORCE": "1"}), db.get().tx() as q:
            q("INSERT INTO accounts (id, plan, created_at) VALUES ('a1', 'free', 'x')")
            got = []
            for _ in range(5):
                try:
                    got.append(plan.reserve(q, "a1", "free", "ai_draft", "2026-12-01"))
                except plan.Over:
                    got.append("over")
            self.assertEqual(got, ["trial", "trial", "trial", "over", "over"])
            with self.assertRaises(plan.Over):
                plan.reserve(q, "a1", "free", "ai_check", "2026-12-01")
            self.assertEqual(plan.reserve(q, "a1", "pass", "ai_check", "2026-12-01"), "2026-12")

    def test_bad_numbers_in_the_file_are_refused(self):
        for bad in ({"free_ai_drafts": -1}, {"free_ai_drafts": "2"}, {"price_krw": 0}, {"free_ai_drafts": True}):
            self.conf.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                plan.config()
        self.conf.unlink()
        self.assertEqual(plan.config(), {"free_ai_drafts": None, "price_krw": None})      # 파일이 없으면 제한 없음·가격 미정

    def test_stats_are_counts_only_and_for_admins_only(self):
        self.login()
        self.post("/api/event", {"name": "campaign_first"})
        self.post("/api/event", {"name": "campaign_second"})
        self.draft()
        self.assertEqual(self.client.post("/api/admin/stats", json={}, headers=ORIGIN).status_code, 403)
        with mock.patch.object(auth, "ADMIN_IDS", {self.me()["account"]}):
            got = self.client.post("/api/admin/stats", json={}, headers=ORIGIN).json()
            self.assertTrue(self.me()["admin"])
        self.assertEqual((got["total"]["ui:campaign_first"], got["total"]["draft"], got["total"]["signup"]), (1, 1, 1))
        self.assertEqual(got["ratios"]["reuse"], 1.0)
        with db.get().tx() as q:
            names = {r[0] for r in q("SELECT name FROM daily_counts")}
        self.assertTrue(all(set(n) <= set("abcdefghijklmnopqrstuvwxyz_:") for n in names), names)     # 정해진 이름뿐, 글은 없어요


if __name__ == "__main__":
    unittest.main()
