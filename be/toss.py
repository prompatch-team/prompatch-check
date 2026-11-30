"""토스페이먼츠 자동결제(빌링) 얇은 연결. 테스트 키만 받아요. 실제 결제 키는 쓰지 않아요.

- 근거: 토스페이먼츠 개발자센터 문서 (2026-11-29에 읽음): 빌링키 발급 POST /v1/billing/authorizations/issue,
  자동결제 승인 POST /v1/billing/{billingKey}, 빌링키 삭제 DELETE /v1/billing/{billingKey}, 주문 번호로 결제 조회 GET /v1/payments/orders/{orderId}.
  인증은 HTTP Basic (시크릿 키 + ":"를 base64). 자동결제 승인은 최대 60초 걸릴 수 있어요.
- TODO(카티): 진짜 토스 테스트 환경으로는 아직 한 번도 안 돌려 봤어요 (kartee-todo 3번). 자동 시험은 이 파일을 가짜로 바꿔 끼워요.
- 서버가 밖으로 나가는 곳: api.tosspayments.com 하나 (허락 목록).
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.tosspayments.com"


class TossError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def keys() -> tuple[str, str] | None:
    """(클라이언트 키, 시크릿 키). 테스트 키(test_ck…, test_sk…)일 때만. 실제 키(live_…)나 빈 값이면 None → 결제를 꺼요."""
    ck = os.environ.get("TOSS_CLIENT_KEY", "").strip()
    sk = os.environ.get("TOSS_SECRET_KEY", "").strip()
    return (ck, sk) if ck.startswith("test_ck") and sk.startswith("test_sk") else None


def _call(method: str, path: str, body: dict | None = None, timeout: int = 60) -> dict:
    got = keys()
    if not got:
        raise TossError("NO_TEST_KEY", "테스트 키가 없어요")
    auth = base64.b64encode(f"{got[1]}:".encode()).decode()
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
    except urllib.error.HTTPError as why:
        try:
            err = json.loads(why.read() or b"{}")
        except ValueError:
            err = {}
        raise TossError(str(err.get("code") or f"HTTP_{why.code}")) from None     # 응답 문장은 남기지 않아요 (코드만)
    except (urllib.error.URLError, TimeoutError) as why:
        raise TossError("NETWORK") from why
    return json.loads(raw) if raw else {}


def issue_billing_key(auth_key: str, customer_key: str) -> dict:
    """카드 등록창에서 받은 authKey → Billing 객체 (billingKey, card{issuerCode, number(가려진 번호)})"""
    return _call("POST", "/v1/billing/authorizations/issue", {"authKey": auth_key, "customerKey": customer_key})


def charge(billing_key: str, customer_key: str, amount: int, order_id: str, order_name: str) -> dict:
    """자동결제 승인 → Payment 객체 (paymentKey, orderId, status, approvedAt, totalAmount, receipt{url})"""
    return _call("POST", f"/v1/billing/{urllib.parse.quote(billing_key, safe='')}",
                 {"customerKey": customer_key, "amount": amount, "orderId": order_id, "orderName": order_name})


def delete_billing_key(billing_key: str) -> None:
    _call("DELETE", f"/v1/billing/{urllib.parse.quote(billing_key, safe='')}", timeout=20)


def payment_by_order(order_id: str) -> dict:
    """주문 번호로 결제 조회 → Payment 객체. 없으면 TossError(code="NOT_FOUND…")"""
    return _call("GET", f"/v1/payments/orders/{urllib.parse.quote(order_id, safe='')}", timeout=20)
