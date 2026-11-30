"""계정 DB (로그인부터). 운영은 Postgres, 내 PC와 자동 시험은 같은 SQL을 sqlite로 돌려요.

- 저장하는 것: 계정(무작위 번호, 플랜, 만든 날), 로그인 번호의 HMAC 값, 세션 토큰의 해시, 동의한 문서와 판.
  이름·이메일·블로그 주소는 없어요. 가이드·내 글·경험 메모·말투 카드는 여기에 넣지 않아요.
- PROMPATCH_DATABASE_URL: 비우면 be/data/accounts.sqlite3 (내 PC). "postgresql://…"이면 psycopg로 붙어요 (운영에서만 설치해요).
  TODO(카티): 감자님 답을 받으면 운영 DB를 맞춰요 (docs/work/kartee-todo.md 2번). 지금은 Postgres 기준이에요.
- SQL은 두 DB가 같이 읽는 것만 써요: TEXT·INTEGER, ON CONFLICT, 자리표 "?"(Postgres에서는 %s로 바꿔요).
"""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent / "data" / "accounts.sqlite3"

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, plan TEXT NOT NULL DEFAULT 'free', created_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS identities (provider TEXT NOT NULL, subject_hmac TEXT NOT NULL, account_id TEXT NOT NULL,"
    " PRIMARY KEY (provider, subject_hmac))",
    "CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL, kind TEXT NOT NULL,"
    " created_at TEXT NOT NULL, expires_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS consents (account_id TEXT NOT NULL, doc TEXT NOT NULL, version TEXT NOT NULL, agreed_at TEXT NOT NULL,"
    " PRIMARY KEY (account_id, doc))",
    # 유료 기능 사용 횟수 (be/plan.py). period는 'trial'(무료 체험) 또는 'YYYY-MM'
    "CREATE TABLE IF NOT EXISTS usage (account_id TEXT NOT NULL, feature TEXT NOT NULL, period TEXT NOT NULL, count INTEGER NOT NULL,"
    " PRIMARY KEY (account_id, feature, period))",
    # 탈퇴한 사람의 체험 흔적: 로그인 번호의 HMAC 값과 체험 횟수만. 계정과 이어지지 않아요 (be/plan.py의 TRIAL_KEEP_DAYS)
    "CREATE TABLE IF NOT EXISTS trial_marks (subject_hmac TEXT PRIMARY KEY, used INTEGER NOT NULL, keep_until TEXT NOT NULL)",
    # 구독 (be/billing.py). status: pending → charging → active → canceled(해지, 기간 끝까지) → ended. 빌링키는 암호화해서만
    "CREATE TABLE IF NOT EXISTS subscriptions (account_id TEXT PRIMARY KEY, status TEXT NOT NULL, customer_key TEXT, billing_key_enc TEXT,"
    " card_hint TEXT, started_at TEXT, current_period_end TEXT, canceled_at TEXT, charging_since TEXT)",
    # 결제 기록. 탈퇴하면 account_id만 비워 남겨요 (법정 보관)
    "CREATE TABLE IF NOT EXISTS payments (order_id TEXT PRIMARY KEY, account_id TEXT, amount INTEGER NOT NULL, status TEXT NOT NULL,"
    " payment_key TEXT, approved_at TEXT, receipt_url TEXT, kind TEXT NOT NULL, created_at TEXT NOT NULL)",
    # 관리자 지표: 날마다 이름별 개수만 (be/stats.py)
    "CREATE TABLE IF NOT EXISTS daily_counts (day TEXT NOT NULL, name TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY (day, name))",
)
# 탈퇴하면 이 표에서 그 계정의 줄을 모두 지워요 (auth.delete_account)
ACCOUNT_TABLES = ("identities", "sessions", "consents", "usage")


class DB:
    def __init__(self, target: str):
        self.pg = target.startswith(("postgres://", "postgresql://"))
        if self.pg:
            import psycopg                                   # 운영에서만 깔아요. TODO(카티): 감자님 배포 방식이 정해지면 설치 목록에 넣어요
            self.conn = psycopg.connect(target)
        else:
            if target != ":memory:":
                Path(target).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(target, check_same_thread=False, isolation_level=None)
        # ponytail: 연결 하나를 잠금으로 나눠 써요. 사람이 많아지면 연결 풀(psycopg_pool)로 바꿔요
        self.lock = threading.Lock()
        with self.tx() as q:
            for sql in SCHEMA:
                q(sql)

    @contextmanager
    def tx(self):
        """한 덩어리로 쓰기: with db.tx() as q: rows = q("SELECT … WHERE id = ?", (x,))

        규칙: tx() 안에서 log_event를 부르거나 tx()를 또 열지 마세요. 잠금이 한 번만 잡혀서(재진입 안 됨) 그 자리에서 멈춰요.
        log_event는 지표를 세려고 tx()를 열어요(be/stats.py). 기록은 with 블록이 끝난 뒤에 남겨요."""
        with self.lock:
            cur = self.conn.cursor()

            def q(sql: str, args: tuple = ()) -> list[tuple]:
                cur.execute(sql.replace("?", "%s") if self.pg else sql, args)
                return cur.fetchall() if cur.description else []

            if not self.pg:
                cur.execute("BEGIN IMMEDIATE")
            try:
                yield q
            except BaseException:
                self.conn.rollback() if self.pg else cur.execute("ROLLBACK")
                raise
            self.conn.commit() if self.pg else cur.execute("COMMIT")


_db: DB | None = None
_make = threading.Lock()


def get() -> DB:
    global _db
    with _make:
        if _db is None:
            _db = DB(os.environ.get("PROMPATCH_DATABASE_URL", "").strip() or str(DEFAULT))
        return _db


def reset(target: str = ":memory:") -> DB:
    """시험에서만 써요: 새 DB로 바꿔요."""
    global _db
    with _make:
        if _db is not None:
            _db.conn.close()
        _db = DB(target)
        return _db
