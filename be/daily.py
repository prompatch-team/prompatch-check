"""매일 한 번 도는 정리 작업 (로컬 명령). 저장소 맨 위 폴더에서:

    python -m be.daily

- 만료된 세션을 지워요 (처리방침: 로그인 쿠키 30일).
- 1년이 지난 체험 흔적을 지워요 (처리방침: 탈퇴한 날부터 1년, be/plan.py의 TRIAL_KEEP_DAYS).
- 기간이 끝난 구독을 무료로 돌리고, 토스의 빌링키도 지워요 (자동 갱신 전이라).
- 대기 중인 결제(결제 직후 서버가 멈춘 것)를 주문 번호로 토스에 물어 맞춰요.
- 6개월이 지난 "결과가 이상해요" 기록을 지워요.
- 숫자만 출력해요 (지운 개수). 계정 번호나 글은 출력하지 않아요.
- 배포에서는 감자님의 매일 작업(EventBridge Scheduler 등)이 이 명령을 부르게 해요. TODO(카티): 감자님 답 (kartee-todo 2번)
"""
from __future__ import annotations

import json

from . import auth, billing, db, server


def run() -> dict:
    now = auth.stamp(auth.now())
    with db.get().tx() as q:
        sessions = len(q("DELETE FROM sessions WHERE expires_at <= ? RETURNING token_hash", (now,)))
        marks = len(q("DELETE FROM trial_marks WHERE keep_until <= ? RETURNING subject_hmac", (now,)))
        ended = q("SELECT a.id, a.plan FROM accounts a JOIN subscriptions s ON s.account_id = a.id "
                  "WHERE a.plan = 'pass' AND s.status IN ('active', 'canceled') AND s.current_period_end <= ?", (now,))
        waiting = [r[0] for r in q("SELECT DISTINCT account_id FROM payments WHERE status = 'pending' AND account_id IS NOT NULL")]
    expired = 0
    for account, plan_now in ended:                   # 읽을 때 맞추는 것과 같은 코드로 (빌링키는 토스에서도 지워요)
        with db.get().tx() as q:
            _, sealed = billing.settle_plan(q, account, plan_now)
        if sealed:
            billing.drop_later(sealed, account).join(timeout=30)
        expired += 1
    for account in waiting:
        billing.reconcile(account)
    server.drop_old_feedback()
    return {"sessions_dropped": sessions, "trial_marks_dropped": marks, "subscriptions_ended": expired, "payments_checked": len(waiting)}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
