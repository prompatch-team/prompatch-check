"""월 정기결제 (토스페이먼츠 테스트 모드만): 구독 시작, 해지, 결제 내역. 12/28 전 범위예요.

- 테스트 키(test_ck…, test_sk…)일 때만 켜져요. 실제 결제 키는 쓰지 않아요 (be/toss.py).
- 금액은 서버 설정 파일의 price_krw만 써요 (화면이 보낸 금액은 안 믿어요). 가격이 없으면 결제를 꺼요.
- 흐름: 시작(동의 + customerKey 발급) → 토스 카드 등록창 → /billing/success에서 빌링키 발급 → 주문을 먼저 적고 → 첫 달 결제 → 결과 반영.
  결제 뒤에 서버가 멈추면 주문이 '대기'로 남고, reconcile이 주문 번호로 토스에 물어 맞춰요 (결제 화면, 돌아온 요청, 매일 정리).
  돌아온 요청은 로그인한 계정 + 우리가 만든 customerKey + 'pending' 상태일 때만 받아요. 새로고침해도 두 번 결제하지 않아요.
- 해지: 토스의 빌링키를 바로 지우고, 결제한 기간이 끝날 때까지는 점검 패스를 써요. 기간이 지나면 읽을 때 무료로 바꿔요.
- 빌링키는 AES-GCM으로 암호화해 둬요 (자동 갱신은 12/28 뒤에 만들어요). 카드는 토스가 준 가려진 번호와 카드사 코드만.
- 탈퇴: 빌링키를 먼저 지우고, 결제 기록은 계정과의 연결만 끊어 남겨요 (법정 보관, 기간은 법률 확인 필요).
- 아직 안 만든 것: 자동 갱신, 결제 실패 재시도, 환불, 웹훅 (12/28 뒤. docs/work/launch-product-plan-2026-11-29.md)
- ponytail: 빌링키를 받은 직후(주문을 적기 전)에 멈추면 토스에 빌링키가 남을 수 있어요. 다시 받을 수 없는 키라 지울 방법이 없어요 (아주 짧은 틈)
- 규칙: 토스로 나가는 요청은 db.tx() 밖에서 해요 (잠금을 쥔 채 기다리지 않게).
"""
from __future__ import annotations

import asyncio
import base64
import calendar
import os
import secrets
import threading
from datetime import datetime
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from . import auth, db, plan, toss
from .events import log_event

router = APIRouter()
ORDER_NAME = "프롬패치 점검 패스 1개월"
REFUND_VERSION = "2026-11-29-draft"         # 환불 규정(fe/refund.html)의 판. 결제를 시작할 때 동의받아요
PAGE = "/billing.html"
GRACE_SECONDS = 120          # 주문을 적은 지 이만큼 지나야 "결제 안 됨"으로 정리해요 (결제는 최대 60초 걸려요. 진행 중인 결제를 실패로 만들지 않게)
UNSURE_CODES = ("NETWORK",)  # 결제가 됐는지 모르는 실패. HTTP_5xx도 같아요 (toss.TossError.code)
GONE_STATUS = ("ABORTED", "EXPIRED", "CANCELED")


def unsure(code: str) -> bool:
    """결제가 됐는지 모르는 실패인지 (연결 끊김, 시간 초과, 토스 서버 오류)"""
    return code in UNSURE_CODES or code.startswith("HTTP_5")


def not_found(code: str) -> bool:
    """토스에 그 주문이 없다는 답인지. TODO(카티): 실제 코드 이름을 토스 테스트로 확인해요 (NOT_FOUND_PAYMENT로 짐작, HTTP_404도 같게)"""
    return code.startswith("NOT_FOUND") or code == "HTTP_404"


def add_month(t: datetime) -> datetime:
    y, m = (t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)
    return t.replace(year=y, month=m, day=min(t.day, calendar.monthrange(y, m)[1]))


def _key() -> bytes | None:
    """빌링키 암호화 열쇠 (32바이트, base64). 배포에서는 PROMPATCH_BILLING_KEY_SECRET이 꼭 있어야 해요.
    내 PC에서는 없으면 be/data/dev-billing-secret에 한 번 만들어요 (저장소에 안 올라가요)."""
    value = os.environ.get("PROMPATCH_BILLING_KEY_SECRET", "").strip()
    if not value and auth.LOCAL:
        path = Path(__file__).resolve().parent / "data" / "dev-billing-secret"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(base64.b64encode(secrets.token_bytes(32)).decode(), encoding="utf-8")
        value = path.read_text(encoding="utf-8").strip()
    try:
        raw = base64.b64decode(value) if value else b""
    except ValueError:
        return None
    return raw if len(raw) == 32 else None


def seal(billing_key: str, account: str) -> str:
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(_key()).encrypt(nonce, billing_key.encode(), account.encode())).decode()


def unseal(sealed: str, account: str) -> str:
    raw = base64.b64decode(sealed)
    return AESGCM(_key()).decrypt(raw[:12], raw[12:], account.encode()).decode()


def available() -> bool:
    return bool(toss.keys()) and plan.config()["price_krw"] is not None and _key() is not None


def subscription(q, account: str) -> dict | None:
    cols = ("status", "customer_key", "billing_key_enc", "card_hint", "current_period_end", "canceled_at", "charging_since")
    rows = q(f"SELECT {', '.join(cols)} FROM subscriptions WHERE account_id = ?", (account,))
    return dict(zip(cols, rows[0])) if rows else None


def settle_plan(q, account: str, plan_now: str) -> tuple[str, str | None]:
    """읽을 때 맞추기: 구독 기간이 끝났으면(자동 갱신 전이라) 무료로 바꿔요. 구독 없이 정한 플랜은 그대로 둬요.
    → (플랜, 토스에서 지울 빌링키(암호화된 것) 또는 None). 빌링키는 다시 받을 수 없어서, 우리 쪽에서 지우기 전에 토스에서도 지워야 해요.
    tx() 안에서 불려서 토스 요청은 여기서 하지 않아요 (drop_later)."""
    if plan_now != "pass":
        return plan_now, None
    sub = subscription(q, account)
    if sub and sub["status"] in ("active", "canceled") and (sub["current_period_end"] or "") <= auth.stamp(auth.now()):
        q("UPDATE accounts SET plan = 'free' WHERE id = ?", (account,))
        q("UPDATE subscriptions SET status = 'ended', billing_key_enc = NULL WHERE account_id = ?", (account,))
        return "free", sub["billing_key_enc"]
    return plan_now, None


def drop_later(sealed: str, account: str) -> threading.Thread:
    """토스의 빌링키를 따로 지워요 (요청을 기다리게 하지 않게).
    ponytail: 실패하면 로그만 남아요. 자동 갱신을 만들 때 매일 도는 작업에서 다시 지우게 해요."""
    def run():
        try:
            toss.delete_billing_key(unseal(sealed, account))
        except Exception as why:
            log_event("billing_error", code=getattr(why, "code", type(why).__name__), step="expire_key")
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def forget_card(account: str) -> None:
    """토스의 빌링키를 지워요 (해지·탈퇴). 실패해도 우리 쪽에서는 지우고, 자동 갱신은 우리 상태를 보고 하니 다시 결제되지 않아요."""
    with db.get().tx() as q:
        sub = subscription(q, account)
    if sub and sub["billing_key_enc"]:
        try:
            toss.delete_billing_key(unseal(sub["billing_key_enc"], account))
        except Exception as why:
            log_event("billing_error", code=getattr(why, "code", type(why).__name__), step="delete_key")


def detach(q, account: str) -> None:
    """탈퇴: 결제 기록은 계정과의 연결만 끊어 남기고, 구독 줄은 지워요."""
    q("UPDATE payments SET account_id = NULL WHERE account_id = ?", (account,))
    q("DELETE FROM subscriptions WHERE account_id = ?", (account,))


# ── 주소 ──────────────────────────────────────────────────────────────────

async def logged_in_body(request: Request):
    data = await auth.account_body(request)
    if isinstance(data, JSONResponse):
        return data, None
    who = auth.current(request)
    return data, who


@router.post("/api/billing/start")
async def start(request: Request):
    data, who = await logged_in_body(request)
    if isinstance(data, JSONResponse):
        return data
    if not who:
        return auth.refuse(401, "로그인한 뒤에 할 수 있어요.")
    if not available():
        return auth.refuse(503, "결제는 아직 준비 중이에요.")     # TODO(카티): 테스트 키와 가격 (kartee-todo 3, 7번)
    if data.get("agree") is not True:
        return auth.refuse(400, "결제·자동 갱신·환불 규정에 동의해 주세요.")
    customer = "ppc_" + secrets.token_hex(12)
    with db.get().tx() as q:
        if who[1] == "pass":
            return auth.refuse(409, "이미 점검 패스를 쓰고 있어요.")
        if q("SELECT 1 FROM payments WHERE account_id = ? AND status = 'pending'", (who[0],)):
            return auth.refuse(409, "앞의 결제를 확인하고 있어요. 잠시 뒤에 다시 해 주세요.")   # 저장한 빌링키를 지우지 않게
        q("INSERT INTO subscriptions (account_id, status, customer_key) VALUES (?, 'pending', ?) "
          "ON CONFLICT (account_id) DO UPDATE SET status = 'pending', customer_key = excluded.customer_key, billing_key_enc = NULL",
          (who[0], customer))
        q("INSERT INTO consents (account_id, doc, version, agreed_at) VALUES (?, 'refund', ?, ?) "
          "ON CONFLICT (account_id, doc) DO UPDATE SET version = excluded.version, agreed_at = excluded.agreed_at",
          (who[0], REFUND_VERSION, auth.stamp(auth.now())))
    return {"version": "0.1", "client_key": toss.keys()[0], "customer_key": customer, "amount": plan.config()["price_krw"],
            "order_name": ORDER_NAME, "success_url": f"{auth.PUBLIC_URL}/billing/success", "fail_url": f"{auth.PUBLIC_URL}/billing/fail"}


def back(result: str, code: str = "") -> RedirectResponse:
    safe = "".join(ch for ch in code if ch.isalnum() or ch == "_")[:40]
    return RedirectResponse(f"{PAGE}?result={result}" + (f"&code={safe}" if safe else ""), status_code=303)


# ── 결제 순서: 주문을 먼저 적고 → 결제 → 결과 반영. 중간에 서버가 멈춰도 주문 번호로 토스에 물어 맞춰요 ──

def record_order(account: str, order: str, amount: int, billing_key: str, hint: str) -> None:
    """결제를 부르기 전에: 주문(대기)과 빌링키(암호화)를 먼저 적어요. 결제 뒤에 멈춰도 무엇을 결제했는지 남아요."""
    with db.get().tx() as q:
        q("INSERT INTO payments (order_id, account_id, amount, status, kind, created_at) VALUES (?, ?, ?, 'pending', 'first', ?)",
          (order, account, amount, auth.stamp(auth.now())))
        q("UPDATE subscriptions SET billing_key_enc = ?, card_hint = ? WHERE account_id = ?", (seal(billing_key, account), hint, account))


def activate(account: str, order: str, paid: dict) -> bool:
    """결과 반영: 주문을 결제됨으로, 구독을 시작, 플랜을 점검 패스로. 같은 주문을 두 번 반영하지 않아요."""
    now = auth.now()
    with db.get().tx() as q:
        done = q("UPDATE payments SET status = 'paid', payment_key = ?, approved_at = ?, receipt_url = ? WHERE order_id = ? AND status = 'pending' "
                 "RETURNING order_id", (paid.get("paymentKey"), paid.get("approvedAt"), (paid.get("receipt") or {}).get("url"), order))
        if not done:
            return False
        q("UPDATE subscriptions SET status = 'active', started_at = ?, current_period_end = ?, canceled_at = NULL WHERE account_id = ?",
          (auth.stamp(now), auth.stamp(add_month(now)), account))
        q("UPDATE accounts SET plan = 'pass' WHERE id = ?", (account,))
    log_event("subscribed")
    return True


def give_up(account: str, order: str | None, code: str) -> None:
    """결제가 안 됐어요: 주문을 실패로, 구독은 다시 시작할 수 있게, 빌링키는 토스와 우리 쪽에서 지워요."""
    forget_card(account)
    with db.get().tx() as q:
        if order:
            q("UPDATE payments SET status = 'failed' WHERE order_id = ? AND status = 'pending'", (order,))
        q("UPDATE subscriptions SET status = 'pending', billing_key_enc = NULL WHERE account_id = ? AND status = 'charging'", (account,))
    log_event("billing_error", code=str(code)[:40], step="start")


def paid_ok(paid: dict | None, order: str, amount: int) -> bool:
    return bool(paid) and paid.get("status") == "DONE" and paid.get("totalAmount") == amount and paid.get("orderId") == order


def reconcile(account: str) -> None:
    """멈췄던 결제 맞추기: 대기 중인 주문을 주문 번호로 토스에 물어요.
    - 결제됐으면 반영해요.
    - 진행 중(READY, IN_PROGRESS 등)이면 그대로 둬요.
    - 토스에 없거나 끝난 상태(ABORTED, EXPIRED, CANCELED)면, 주문을 적은 지 GRACE_SECONDS가 지난 뒤에만 실패로 정리해요.
    - 토스에 닿지 못하면 그대로 두고 다음에 다시 물어요.
    결제 화면을 열 때, 돌아온 요청을 받을 때, 매일 정리 작업(python -m be.daily)에서 불러요."""
    cutoff = auth.stamp(datetime.fromtimestamp(auth.now().timestamp() - GRACE_SECONDS, tz=auth.now().tzinfo))
    with db.get().tx() as q:
        sub = subscription(q, account)
        waiting = q("SELECT order_id, amount, created_at FROM payments WHERE account_id = ? AND status = 'pending'", (account,))
    if not waiting:
        if sub and sub["status"] == "charging" and (sub["charging_since"] or "") <= cutoff:   # 주문을 적기 전에 멈췄어요
            give_up(account, None, "STOPPED_BEFORE_ORDER")
        return
    for order, amount, created in waiting:
        try:
            paid = toss.payment_by_order(order)
        except toss.TossError as why:
            if not not_found(why.code):
                return                                 # 토스에 못 닿았어요: 그대로 두고 다음에
            paid = None
        if paid_ok(paid, order, amount):
            activate(account, order, paid)
        elif created <= cutoff and (paid is None or paid.get("status") in GONE_STATUS):
            give_up(account, order, "NOT_PAID")
        # 그 밖(진행 중, 아직 어린 주문)은 그대로 둬요


@router.get("/billing/success")
def success(request: Request, authKey: str = "", customerKey: str = ""):
    who = auth.current(request)
    if not who:
        return back("login")
    reconcile(who[0])                                   # 전에 멈춘 결제가 있으면 먼저 맞춰요
    with db.get().tx() as q:
        sub = subscription(q, who[0])
        if sub and sub["status"] == "active":
            return back("ok")                                   # 새로고침: 이미 시작했어요
        if not sub or sub["status"] != "pending" or not secrets.compare_digest(sub["customer_key"] or "", customerKey) or not authKey:
            return back("fail", "BAD_RETURN")
        q("UPDATE subscriptions SET status = 'charging', charging_since = ? WHERE account_id = ? AND status = 'pending'",
          (auth.stamp(auth.now()), who[0]))   # 동시에 두 번 와도 한 번만
    amount = plan.config()["price_krw"]
    order = "pp" + secrets.token_hex(16)
    try:
        got = toss.issue_billing_key(authKey, customerKey)
    except Exception as why:
        give_up(who[0], None, getattr(why, "code", type(why).__name__))
        return back("fail", getattr(why, "code", "ISSUE_FAILED"))
    card = got.get("card") or {}
    # 1) 주문을 먼저 적어요 (빌링키도 암호화해서)
    record_order(who[0], order, amount, got["billingKey"], f"{card.get('issuerCode', '')} {card.get('number', '')}".strip()[:40])
    # 2) 결제
    try:
        paid = toss.charge(got["billingKey"], customerKey, amount, order, ORDER_NAME)
    except toss.TossError as why:
        if unsure(why.code):                            # 결제가 됐는지 몰라요: 주문은 대기로 두고 나중에 토스에 물어 맞춰요
            log_event("billing_error", code=why.code, step="charge_unsure")
            return back("checking")
        give_up(who[0], order, why.code)                # 토스가 분명히 거절했어요
        return back("fail", why.code)
    except Exception as why:                            # 예상 못 한 실패도 결제 여부를 몰라요
        log_event("billing_error", code=type(why).__name__, step="charge_unsure")
        return back("checking")
    if not paid_ok(paid, order, amount):
        if paid and paid.get("status") in GONE_STATUS:
            give_up(who[0], order, str(paid.get("status")))
            return back("fail", str(paid.get("status")))
        return back("checking")                         # 진행 중 등: 나중에 맞춰요
    # 3) 결과 반영 (여기서 멈춰도 주문이 남아 있어서 reconcile이 맞춰요)
    if activate(who[0], order, paid) or (auth.current(request) or who)[1] == "pass":
        return back("ok")
    return back("checking")


@router.get("/billing/fail")
def fail(code: str = ""):
    log_event("billing_error", code=code[:40] or "UNKNOWN", step="card")
    return back("fail", code)


@router.post("/api/billing/cancel")
async def cancel(request: Request):
    data, who = await logged_in_body(request)
    if isinstance(data, JSONResponse):
        return data
    if not who:
        return auth.refuse(401, "로그인한 뒤에 할 수 있어요.")
    with db.get().tx() as q:
        sub = subscription(q, who[0])
    if not sub or sub["status"] != "active":
        return auth.refuse(409, "해지할 구독이 없어요.")
    await asyncio.to_thread(forget_card, who[0])        # 토스 요청은 따로 (다른 요청을 막지 않게)
    with db.get().tx() as q:
        q("UPDATE subscriptions SET status = 'canceled', billing_key_enc = NULL, canceled_at = ? WHERE account_id = ?",
          (auth.stamp(auth.now()), who[0]))
    log_event("unsubscribed")
    return {"ok": True, "until": sub["current_period_end"]}


@router.post("/api/billing/history")
async def history(request: Request):
    """결제 내역 (contracts/billing-history.schema.json)."""
    data, who = await logged_in_body(request)
    if isinstance(data, JSONResponse):
        return data
    if not who:
        return auth.refuse(401, "로그인한 뒤에 볼 수 있어요.")
    await asyncio.to_thread(reconcile, who[0])          # 멈췄던 결제가 있으면 먼저 맞춰요 (토스 요청은 따로)
    who = auth.current(request) or who
    with db.get().tx() as q:
        sub = subscription(q, who[0])
        rows = q("SELECT order_id, amount, status, approved_at, receipt_url, created_at FROM payments WHERE account_id = ? ORDER BY created_at DESC",
                 (who[0],))
    return {"version": "0.1", "available": available(), "price_krw": plan.config()["price_krw"], "plan": who[1],
            "subscription": None if not sub or sub["status"] == "pending" else
            {k: sub[k] for k in ("status", "card_hint", "current_period_end", "canceled_at")},
            "payments": [dict(zip(("order_id", "amount", "status", "approved_at", "receipt_url", "created_at"), r)) for r in rows]}
