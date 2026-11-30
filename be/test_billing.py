"""결제 시험 (토스 테스트 모드 흐름). 토스에는 나가지 않아요: be/toss.py의 세 함수를 가짜로 바꿔 끼워요.

실행: python -m unittest be.test_billing
"""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from be import auth, billing, db, toss
from be.test_server import ServerCase, needs_server

ORIGIN = {"Origin": auth.ORIGIN}
PRICE = 1234          # 지어낸 시험 금액 (실제 가격은 저장소 밖 설정 파일에만)


class FakeToss:
    def __init__(self):
        self.issued, self.charged, self.deleted, self.fail = [], [], [], None
        self.done = {}            # 주문 번호 → 토스에 남은 결제 (조회용)
        self.lookup_down = False  # True면 조회할 때 토스에 못 닿아요

    def issue(self, auth_key, customer_key):
        self.issued.append((auth_key, customer_key))
        return {"billingKey": f"bk_{len(self.issued)}", "customerKey": customer_key, "card": {"issuerCode": "61", "number": "43301234****123*"}}

    def charge(self, billing_key, customer_key, amount, order_id, order_name):
        self.charged.append((billing_key, amount, order_id))
        if self.fail == "LOST":                 # 결제는 됐는데 응답이 오지 않음 (진짜 연결 코드는 시간 초과를 NETWORK로 바꿔요)
            self.done[order_id] = self.paid(order_id, amount)
            raise toss.TossError("NETWORK")
        if self.fail == "NEVER":                # 결제가 토스에 닿지도 않음
            raise toss.TossError("NETWORK")
        if self.fail:
            raise toss.TossError(self.fail)
        self.done[order_id] = self.paid(order_id, amount)
        return self.done[order_id]

    @staticmethod
    def paid(order_id, amount):
        return {"paymentKey": f"pk_{order_id}", "orderId": order_id, "status": "DONE", "totalAmount": amount,
                "approvedAt": "2026-11-29T18:00:00+09:00", "receipt": {"url": "https://example.invalid/receipt"}}

    def by_order(self, order_id):
        if self.lookup_down:
            raise toss.TossError("NETWORK")
        if order_id not in self.done:
            raise toss.TossError("NOT_FOUND_PAYMENT")
        return self.done[order_id]

    def delete(self, billing_key):
        self.deleted.append(billing_key)


@needs_server
class Billing(ServerCase):
    def setUp(self):
        super().setUp()
        conf = Path(tempfile.mkdtemp()) / "plan.private.json"
        conf.write_text(json.dumps({"price_krw": PRICE}), encoding="utf-8")
        env = mock.patch.dict("os.environ", {"PROMPATCH_FAKE_LOGIN": "1", "PROMPATCH_HMAC_SECRET": "test-secret", "PROMPATCH_PLAN_FILE": str(conf),
                                             "PROMPATCH_ENFORCE": "", "TOSS_CLIENT_KEY": "test_ck_fake", "TOSS_SECRET_KEY": "test_sk_fake",
                                             "PROMPATCH_BILLING_KEY_SECRET": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="})
        env.start()
        self.addCleanup(env.stop)
        self.toss = FakeToss()
        for name, fn in (("issue_billing_key", self.toss.issue), ("charge", self.toss.charge), ("delete_billing_key", self.toss.delete),
                         ("payment_by_order", self.toss.by_order)):
            p = mock.patch.object(toss, name, fn)
            p.start()
            self.addCleanup(p.stop)
        self.client.follow_redirects = False

    def login(self, user="alice"):
        self.client.follow_redirects = True
        self.client.get(f"/auth/fake/start?user={user}")
        self.client.post("/api/consent", json={"terms": True, "privacy": True, "age14": True}, headers=ORIGIN)
        self.client.follow_redirects = False

    def call(self, path, body=None):
        return self.client.post(path, json=body or {}, headers=ORIGIN)

    def subscribe(self):
        start = self.call("/api/billing/start", {"agree": True}).json()
        r = self.client.get("/billing/success", params={"authKey": "ak_1", "customerKey": start["customer_key"]})
        return start, r

    def test_start_pay_history_cancel_and_end_of_period(self):
        self.login()
        self.assertEqual(self.call("/api/billing/start", {}).status_code, 400)                  # 규정 동의가 먼저
        start, r = self.subscribe()
        from be import server
        self.assertEqual(server.shape_errors("billing-start", start), [])
        self.assertEqual((start["amount"], r.headers["location"]), (PRICE, "/billing.html?result=ok"))
        self.assertEqual(self.toss.charged[0][1], PRICE)                                       # 금액은 서버 설정 파일에서
        self.assertEqual(self.call("/api/me").json()["plan"], "pass")
        hist = self.call("/api/billing/history").json()
        self.assertEqual(server.shape_errors("billing-history", hist), [])
        self.assertEqual((hist["subscription"]["status"], hist["subscription"]["card_hint"]), ("active", "61 43301234****123*"))
        self.assertEqual([p["status"] for p in hist["payments"]], ["paid"])
        self.assertNotIn("bk_1", json.dumps(hist))                                             # 빌링키는 화면에 안 보내요
        with db.get().tx() as q:
            sealed = q("SELECT billing_key_enc FROM subscriptions")[0][0]
            consent = q("SELECT doc FROM consents WHERE doc = 'refund'")
        self.assertNotIn("bk_1", sealed)                                                       # 암호화해서만 둬요
        self.assertEqual(consent, [("refund",)])
        # 새로고침해도 두 번 결제하지 않아요
        again = self.client.get("/billing/success", params={"authKey": "ak_1", "customerKey": start["customer_key"]})
        self.assertEqual((again.headers["location"], len(self.toss.charged)), ("/billing.html?result=ok", 1))
        self.assertEqual(self.call("/api/billing/start", {"agree": True}).status_code, 409)
        # 해지: 빌링키를 바로 지우고, 기간 끝까지는 점검 패스
        got = self.call("/api/billing/cancel").json()
        self.assertEqual((got["ok"], self.toss.deleted), (True, ["bk_1"]))
        self.assertEqual(self.call("/api/me").json()["plan"], "pass")
        with db.get().tx() as q:
            self.assertEqual(q("SELECT status, billing_key_enc FROM subscriptions"), [("canceled", None)])
            q("UPDATE subscriptions SET current_period_end = '2000-01-01T00:00:00Z'")
        self.assertEqual(self.call("/api/me").json()["plan"], "free")                         # 기간이 지나면 읽을 때 무료로
        self.assertEqual(self.call("/api/billing/history").json()["subscription"]["status"], "ended")

    def test_active_subscription_that_runs_out_also_drops_the_key_at_toss(self):
        self.login()
        self.subscribe()
        with db.get().tx() as q:
            q("UPDATE subscriptions SET current_period_end = '2000-01-01T00:00:00Z'")
        self.assertEqual(self.call("/api/me").json()["plan"], "free")
        for _ in range(100):                                                    # 따로 도는 삭제를 기다려요
            if self.toss.deleted:
                break
            time.sleep(0.01)
        self.assertEqual(self.toss.deleted, ["bk_1"])                            # 다시 받을 수 없는 키라 토스에서도 지워요
        with db.get().tx() as q:
            self.assertEqual(q("SELECT status, billing_key_enc FROM subscriptions"), [("ended", None)])

    def rows(self):
        with db.get().tx() as q:
            return (q("SELECT status FROM payments"), q("SELECT status FROM subscriptions"), q("SELECT plan FROM accounts"))

    def test_order_is_written_before_charging_and_a_crash_after_charging_is_fixed_later(self):
        """결제 직후 서버가 멈춤: 주문이 '대기'로 남고, 결제 화면을 열면 토스에 주문 번호로 물어 결과를 반영해요. 두 번 결제하지 않아요."""
        self.login()
        seen = {}
        real_charge = self.toss.charge

        def charge_and_look(billing_key, customer_key, amount, order_id, order_name):
            with db.get().tx() as q:                                              # 결제를 부르는 그 순간 주문이 이미 적혀 있어요
                seen["at_charge"] = q("SELECT order_id, status FROM payments")
            return real_charge(billing_key, customer_key, amount, order_id, order_name)

        with mock.patch.object(toss, "charge", charge_and_look), mock.patch.object(billing, "activate", side_effect=RuntimeError("멈춤")):
            start, r = self.subscribe()
        self.assertEqual(r.status_code, 500)                                     # 결과를 반영하기 전에 서버가 멈췄어요
        order = seen["at_charge"][0][0]
        self.assertEqual(seen["at_charge"], [(order, "pending")])
        self.assertEqual(self.rows(), ([("pending",)], [("charging",)], [("free",)]))
        hist = self.call("/api/billing/history").json()                          # 결제 화면을 열면 맞춰요
        self.assertEqual(([p["status"] for p in hist["payments"]], hist["plan"]), (["paid"], "pass"))
        again = self.client.get("/billing/success", params={"authKey": "ak_1", "customerKey": start["customer_key"]})
        self.assertEqual((again.headers["location"], len(self.toss.charged)), ("/billing.html?result=ok", 1))

    def age(self, seconds=600):
        """주문을 적은 지 오래된 것처럼 (정리 기다림 시간을 넘기려고)"""
        with db.get().tx() as q:
            q("UPDATE payments SET created_at = '2000-01-01T00:00:00Z'")
            q("UPDATE subscriptions SET charging_since = '2000-01-01T00:00:00Z'")

    def test_charge_that_times_out_is_not_called_a_failure(self):
        """시간 초과(NETWORK)는 결제가 됐을 수도 있어요: 실패로 만들지 않고 확인 중으로 두고, 토스에 물어 맞춰요."""
        self.login()
        self.toss.fail = "LOST"
        _, r = self.subscribe()
        self.assertEqual(r.headers["location"], "/billing.html?result=checking")
        self.assertEqual(self.rows(), ([("pending",)], [("charging",)], [("free",)]))
        self.assertEqual(self.toss.deleted, [])                                  # 빌링키를 지우지 않아요
        self.assertEqual(self.call("/api/billing/history").json()["plan"], "pass")      # 토스에 결제가 있으면 반영

    def test_charge_that_never_reached_toss_is_cleaned_up_only_after_waiting(self):
        self.login()
        self.toss.fail = "NEVER"
        _, r = self.subscribe()
        self.assertEqual(r.headers["location"], "/billing.html?result=checking")
        self.call("/api/billing/history")
        self.assertEqual(self.rows()[0], [("pending",)])                          # 갓 적은 주문은 진행 중일 수 있어 그대로
        self.assertEqual(self.call("/api/billing/start", {"agree": True}).status_code, 409)   # 확인 중에는 새로 시작하지 않아요
        self.age()
        self.call("/api/billing/history")
        self.assertEqual(self.rows(), ([("failed",)], [("pending",)], [("free",)]))
        self.assertEqual(self.toss.deleted, ["bk_1"])                            # 빌링키도 지워요
        self.toss.fail = None
        _, r = self.subscribe()                                                  # 다시 시작할 수 있어요
        self.assertEqual(r.headers["location"], "/billing.html?result=ok")

    def test_checking_during_a_charge_does_not_break_it(self):
        """결제가 도는 동안(최대 60초) 결제 화면을 열거나 매일 정리가 돌아도 그 주문을 실패로 만들지 않아요."""
        self.login()
        real_charge = self.toss.charge
        account = self.call("/api/me").json()["account"]

        def charge_while_someone_checks(billing_key, customer_key, amount, order_id, order_name):
            billing.reconcile(account)                                           # 이 순간 토스에는 아직 결제가 없어요
            return real_charge(billing_key, customer_key, amount, order_id, order_name)

        with mock.patch.object(toss, "charge", charge_while_someone_checks):
            _, r = self.subscribe()
        self.assertEqual(r.headers["location"], "/billing.html?result=ok")
        self.assertEqual(self.rows(), ([("paid",)], [("active",)], [("pass",)]))

    def test_toss_unreachable_keeps_the_order_waiting(self):
        self.login()
        with mock.patch.object(billing, "activate", side_effect=RuntimeError("멈춤")):
            self.subscribe()
        self.toss.lookup_down = True
        self.call("/api/billing/history")
        self.assertEqual(self.rows()[0], [("pending",)])                         # 모르면 지우지 않고 다음에 다시 물어요
        self.toss.lookup_down = False
        self.call("/api/billing/history")
        self.assertEqual(self.rows()[0], [("paid",)])

    def test_stopped_before_the_order_can_start_again(self):
        self.login()
        start = self.call("/api/billing/start", {"agree": True}).json()
        with db.get().tx() as q:
            q("UPDATE subscriptions SET status = 'charging'")                     # 빌링키를 받기 전에 멈춤
        self.call("/api/billing/history")
        self.assertEqual(self.rows()[1], [("pending",)])

    def test_daily_cleanup_drops_old_rows_ends_subscriptions_and_checks_waiting_payments(self):
        from be import daily
        self.login()
        with mock.patch.object(billing, "activate", side_effect=RuntimeError("멈춤")):
            self.subscribe()                                                   # 결제는 됐는데 반영 전에 멈춤
        with db.get().tx() as q:
            q("INSERT INTO sessions (token_hash, account_id, kind, created_at, expires_at) VALUES ('old', 'x', 'web', 'x', '2000-01-01T00:00:00Z')")
            q("INSERT INTO trial_marks (subject_hmac, used, keep_until) VALUES ('h', 1, '2000-01-01T00:00:00Z')")
        got = daily.run()
        self.assertEqual((got["sessions_dropped"], got["trial_marks_dropped"], got["payments_checked"]), (1, 1, 1))
        self.assertEqual(self.rows()[:2], ([("paid",)], [("active",)]))
        with db.get().tx() as q:
            q("UPDATE subscriptions SET current_period_end = '2000-01-01T00:00:00Z'")
        self.assertEqual(daily.run()["subscriptions_ended"], 1)
        self.assertEqual((self.rows()[2], self.toss.deleted), ([("free",)], ["bk_1"]))

    def test_return_must_match_our_customer_key_and_login(self):
        self.login()
        self.call("/api/billing/start", {"agree": True})
        bad = self.client.get("/billing/success", params={"authKey": "ak_1", "customerKey": "ppc_someone_else_000000"})
        self.assertEqual(bad.headers["location"], "/billing.html?result=fail&code=BAD_RETURN")
        self.assertEqual(self.toss.charged, [])
        self.call("/api/logout")
        self.assertEqual(self.client.get("/billing/success", params={"authKey": "a", "customerKey": "b"}).headers["location"],
                         "/billing.html?result=login")

    def test_failed_charge_keeps_the_plan_free_and_drops_the_key(self):
        self.login()
        self.toss.fail = "REJECT_CARD_COMPANY"
        _, r = self.subscribe()
        self.assertEqual(r.headers["location"], "/billing.html?result=fail&code=REJECT_CARD_COMPANY")
        self.assertEqual((self.call("/api/me").json()["plan"], self.toss.deleted), ("free", ["bk_1"]))
        self.assertEqual([p["status"] for p in self.call("/api/billing/history").json()["payments"]], ["failed"])

    def test_only_test_keys_and_a_price_turn_billing_on(self):
        self.login()
        for env in ({"TOSS_SECRET_KEY": "live_sk_real"}, {"TOSS_CLIENT_KEY": "live_ck_real"}, {"TOSS_SECRET_KEY": ""}):
            with mock.patch.dict("os.environ", env):
                self.assertIsNone(toss.keys())
                self.assertEqual(self.call("/api/billing/start", {"agree": True}).status_code, 503)
        with mock.patch.dict("os.environ", {"PROMPATCH_PLAN_FILE": ""}):                       # 가격이 없으면 꺼져요
            self.assertFalse(billing.available())

    def test_leaving_deletes_the_key_first_and_keeps_payments_without_the_account(self):
        self.login()
        self.subscribe()
        self.assertEqual(self.call("/api/account/delete", {"confirm": True}).json(), {"ok": True})
        self.assertEqual(self.toss.deleted, ["bk_1"])
        with db.get().tx() as q:
            self.assertEqual(q("SELECT account_id, amount, status FROM payments"), [(None, PRICE, "paid")])
            self.assertEqual(q("SELECT COUNT(*) FROM subscriptions")[0][0], 0)

    def test_seal_is_bound_to_the_account(self):
        sealed = billing.seal("bk_secret", "acct1")
        self.assertEqual(billing.unseal(sealed, "acct1"), "bk_secret")
        with self.assertRaises(Exception):
            billing.unseal(sealed, "acct2")

    def test_add_month_clamps_the_day(self):
        from datetime import datetime
        self.assertEqual(billing.add_month(datetime(2027, 1, 31)).day, 28)
        self.assertEqual(billing.add_month(datetime(2026, 12, 15)).strftime("%Y-%m-%d"), "2027-01-15")


if __name__ == "__main__":
    unittest.main()
