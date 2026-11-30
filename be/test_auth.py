"""로그인 시험: 가입 → 동의 → 로그아웃 → 다시 로그인 → 탈퇴. 카카오·구글에는 나가지 않아요 (fetch_subject를 바꿔 끼워요).

저장소 맨 위 폴더에서: python -m unittest be.test_auth
"""
from __future__ import annotations

import base64
import json
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from be import auth, db, server

SUB = "kakao-subject-12345"           # 지어낸 회원 번호
ORIGIN = {"Origin": auth.ORIGIN}


def id_token(claims: dict) -> str:
    part = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"e30.{part}.sig"


class Login(unittest.TestCase):
    def setUp(self):
        self.db = db.reset(":memory:")
        env = mock.patch.dict("os.environ", {"KAKAO_CLIENT_ID": "test-kakao", "GOOGLE_CLIENT_ID": "test-google",
                                             "PROMPATCH_HMAC_SECRET": "test-secret", "PROMPATCH_FAKE_LOGIN": "",
                                             "PROMPATCH_ENFORCE": "", "PROMPATCH_PLAN_FILE": "", "PROMPATCH_NOTICE_FILE": ""})
        env.start()
        self.addCleanup(env.stop)
        self.subject = SUB
        swap = mock.patch.object(auth, "fetch_subject", lambda provider, code, verifier: self.subject)
        swap.start()
        self.addCleanup(swap.stop)
        self.client = TestClient(server.app, follow_redirects=False)

    def post(self, path, body=None, headers=ORIGIN):
        return self.client.post(path, json=body or {}, headers=headers)

    def login(self, provider="kakao", next_path="/"):
        start = self.client.get(f"/auth/{provider}/start", params={"next": next_path})
        self.assertEqual(start.status_code, 303)
        state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
        return self.client.get(f"/auth/{provider}/callback", params={"code": "c", "state": state})

    def rows(self):
        with self.db.tx() as q:
            return {t: q(f"SELECT * FROM {t}") for t in ("accounts", "identities", "sessions", "consents", "usage")}

    def test_signup_logout_login_delete(self):
        self.assertEqual(self.post("/api/me").json(), {"version": "0.3", "logged_in": False, "providers": ["kakao", "google"], "notice": None,
                                                       "enforce": False, "free_ai_drafts": None, "price_krw": None})
        first = self.login(next_path="/?from=draft")
        self.assertEqual(first.headers["location"], "/signup.html")          # 처음 온 사람은 동의 화면으로
        self.assertEqual(self.rows()["accounts"], [])                         # 동의 전에는 계정을 만들지 않아요
        self.assertEqual(self.post("/api/consent", {"terms": True, "privacy": True}).status_code, 400)
        made = self.post("/api/consent", {"terms": True, "privacy": True, "age14": True})
        self.assertEqual(made.json(), {"ok": True, "next": "/?from=draft"})
        self.assertEqual(self.post("/api/me").json()["logged_in"], True)
        self.assertEqual(self.post("/api/me").json()["plan"], "free")
        for body in (self.post("/api/me").json(), {"version": "0.3", "logged_in": False, "providers": [], "notice": None}):
            self.assertEqual(server.shape_errors("account-me", body), [])     # contracts/account-me.schema.json
        saved = json.dumps(self.rows())
        self.assertNotIn(SUB, saved)                                          # 원래 회원 번호는 DB에 없어요 (HMAC 값만)
        self.assertEqual(sorted(r[1] for r in self.rows()["consents"]), ["age14", "privacy", "terms"])
        self.assertEqual(self.post("/api/logout").json(), {"ok": True})
        self.assertEqual(self.post("/api/me").json()["logged_in"], False)
        self.assertEqual(self.rows()["sessions"], [])
        again = self.login()                                                  # 다시 오면 동의 없이 바로 로그인
        self.assertEqual(again.headers["location"], "/")
        self.assertEqual(len(self.rows()["accounts"]), 1)
        self.assertEqual(self.post("/api/account/delete", {}).status_code, 400)     # 한 번 더 확인
        self.assertEqual(self.post("/api/account/delete", {"confirm": True}).json(), {"ok": True})
        self.assertEqual(self.rows(), {"accounts": [], "identities": [], "sessions": [], "consents": [], "usage": []})
        self.assertEqual(self.post("/api/me").json()["logged_in"], False)

    def test_terms_are_asked_only_when_paid_features_are_locked(self):
        """이용약관은 법률 검토 전 초안이라, 잠금(PROMPATCH_ENFORCE)이 꺼져 있으면 묻지 않아요. 켜면 꼭 동의해야 해요."""
        self.login()
        self.assertEqual(self.post("/api/consent", {"privacy": True, "age14": True}).json()["ok"], True)
        self.assertEqual(sorted(r[1] for r in self.rows()["consents"]), ["age14", "privacy"])
        self.post("/api/account/delete", {"confirm": True})
        with mock.patch.dict("os.environ", {"PROMPATCH_ENFORCE": "1"}):
            self.login()
            self.assertEqual(self.post("/api/consent", {"privacy": True, "age14": True}).status_code, 400)
            self.assertEqual(self.post("/api/consent", {"terms": True, "privacy": True, "age14": True}).json()["ok"], True)

    def test_same_person_on_two_providers_is_two_accounts_and_nothing_else_is_shared(self):
        self.login("kakao")
        self.post("/api/consent", {"terms": True, "privacy": True, "age14": True})
        self.post("/api/logout")
        self.assertEqual(self.login("google").headers["location"], "/signup.html")

    def test_state_must_match(self):
        self.client.get("/auth/kakao/start")
        bad = self.client.get("/auth/kakao/callback", params={"code": "c", "state": "other"})
        self.assertEqual(bad.headers["location"], auth.FAILED)
        self.assertEqual(self.rows()["identities"], [])

    def test_google_uses_pkce_and_asks_for_openid_only(self):
        start = self.client.get("/auth/google/start")
        q = parse_qs(urlsplit(start.headers["location"]).query)
        self.assertEqual(q["scope"], ["openid"])
        self.assertEqual(q["code_challenge_method"], ["S256"])
        kakao = parse_qs(urlsplit(self.client.get("/auth/kakao/start").headers["location"]).query)
        self.assertEqual(kakao["scope"], ["openid"])

    def test_account_requests_need_our_origin_and_json(self):
        self.assertEqual(self.post("/api/me", headers={}).status_code, 403)
        self.assertEqual(self.post("/api/me", headers={"Origin": "https://evil.example"}).status_code, 403)
        form = self.client.post("/api/logout", content="x=1", headers={**ORIGIN, "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(form.status_code, 415)
        self.assertEqual(self.post("/api/consent", {"terms": True, "privacy": True, "age14": True}).status_code, 401)   # 로그인 없이 가입 못 해요

    def test_next_stays_on_our_site(self):
        for bad in ("https://evil.example", "//evil.example", "/\\evil.example"):
            self.assertEqual(auth.safe_next(bad), "/")
        self.assertEqual(auth.safe_next("/?from=draft"), "/?from=draft")

    def test_unconfigured_provider_and_fake_login_are_off(self):
        with mock.patch.dict("os.environ", {"KAKAO_CLIENT_ID": ""}):
            self.assertEqual(self.client.get("/auth/kakao/start").headers["location"], "/?login=unavailable")
        self.assertEqual(self.client.get("/auth/fake/start").headers["location"], "/?login=unavailable")
        self.assertEqual(self.client.get("/auth/naver/start").headers["location"], "/?login=unavailable")

    def test_expired_session_is_dropped(self):
        self.login()
        self.post("/api/consent", {"terms": True, "privacy": True, "age14": True})
        with self.db.tx() as q:
            q("UPDATE sessions SET expires_at = ?", ("2000-01-01T00:00:00Z",))
        self.assertEqual(self.post("/api/me").json()["logged_in"], False)
        self.assertEqual(self.rows()["sessions"], [])


class Notice(unittest.TestCase):
    """서비스 공지: 저장소 밖 설정 파일에서 읽고, 모양이 틀리거나 기간이 지나면 보이지 않아요."""

    def check(self, raw, today="2026-12-01"):
        import tempfile
        from pathlib import Path
        from be import notice
        path = Path(tempfile.mkdtemp()) / "notice.json"
        path.write_text(raw if isinstance(raw, str) else json.dumps(raw), encoding="utf-8")
        with mock.patch.dict("os.environ", {"PROMPATCH_NOTICE_FILE": str(path)}):
            return notice.current(today)

    def test_reads_checks_and_expires(self):
        good = {"id": "maint-1", "text": "  오늘 밤 10분 점검해요. ", "level": "warn", "until": "2026-12-01"}
        self.assertEqual(self.check(good), {"id": "maint-1", "text": "오늘 밤 10분 점검해요.", "level": "warn"})
        self.assertIsNone(self.check(good, today="2026-12-02"))                   # 기간이 지나면 안 보여요
        for bad in ({**good, "level": "red"}, {**good, "text": "가" * 121}, {**good, "id": "a b"}, {**good, "until": "12/1"}, "{깨짐"):
            self.assertIsNone(self.check(bad), bad)
        with mock.patch.dict("os.environ", {"PROMPATCH_NOTICE_FILE": ""}):
            from be import notice
            self.assertIsNone(notice.current())


class IdToken(unittest.TestCase):
    def test_checks_issuer_audience_and_expiry(self):
        good = {"iss": "https://kauth.kakao.com", "aud": "app", "sub": "42", "exp": time.time() + 60}
        self.assertEqual(auth.check_id_token("kakao", id_token(good), "app"), "42")
        for bad in ({**good, "aud": "other"}, {**good, "iss": "https://evil.example"}, {**good, "exp": time.time() - 1}, {**good, "sub": ""}):
            with self.assertRaises(ValueError):
                auth.check_id_token("kakao", id_token(bad), "app")
        with self.assertRaises(ValueError):
            auth.check_id_token("kakao", "not-a-token", "app")


if __name__ == "__main__":
    unittest.main()
