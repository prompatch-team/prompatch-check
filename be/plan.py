"""무료·유료 판정과 사용량. 서버가 계정 기준으로 세고 정해요 (화면은 /api/me로 받아 보여 주기만 해요).

- 숫자(무료 체험 횟수, 가격)는 저장소 밖 설정 파일에서 읽어요: PROMPATCH_PLAN_FILE (모양은 extension/plan.example.json).
  파일이 없거나 값이 비면 제한 없음·가격 미정이에요. TODO(카티): 설정 파일 채우기 (docs/work/kartee-todo.md 7번)
- PROMPATCH_ENFORCE: 1이면 잠가요(AI 기능은 로그인 필요, 체험을 다 쓰면 막음). 비우면 세기만 하고 막지 않아요 (시험 기간).
- 유료 기능: ai_draft(AI 말투 초안, 무료 체험 있음), ai_polish(더 다듬기), ai_check(AI로 확인하기).
- 횟수는 AI를 부르기 전에 한 줄 SQL로 올리고(한도 안일 때만), AI가 실패하면 되돌려요. 동시에 여러 번 눌러도 한도를 넘지 않아요.
- 탈퇴해도 체험 흔적(로그인 번호의 HMAC 값과 체험 횟수)은 TRIAL_KEEP_DAYS 동안 남겨요. 다시 가입해서 체험을 또 받는 것을 막으려고요.
"""
from __future__ import annotations

import json
import os
from datetime import timedelta
from pathlib import Path

PAID = ("ai_draft", "ai_polish", "ai_check")
TRIAL_KEEP_DAYS = 365          # 우리 기준. TODO(카티): 보관 기간 확정 (kartee-todo 6번). fe/privacy.html과 같아야 해요
OVER = {"ai_draft": "무료로 써 볼 수 있는 AI 초안을 다 썼어요.", "ai_polish": "더 다듬기는 점검 패스에서 쓸 수 있어요.",
        "ai_check": "AI로 확인하기는 점검 패스에서 쓸 수 있어요."}
LOGIN_FIRST = "AI 기능은 로그인한 뒤에 쓸 수 있어요."


class Over(Exception):
    def __init__(self, feature: str):
        super().__init__(OVER[feature])


def enforce() -> bool:
    return os.environ.get("PROMPATCH_ENFORCE", "").strip().lower() in ("1", "true")


def config() -> dict:
    """설정 파일 → {"free_ai_drafts": 정수 또는 None, "price_krw": 정수 또는 None}. 값이 이상하면 ValueError (서버를 켤 때 바로 알게)."""
    path = os.environ.get("PROMPATCH_PLAN_FILE", "").strip()
    raw = json.loads(Path(path).read_text(encoding="utf-8")) if path and Path(path).is_file() else {}
    out = {}
    for key, low in (("free_ai_drafts", 0), ("price_krw", 1)):
        v = raw.get(key)
        if v in (None, ""):
            out[key] = None
        elif isinstance(v, bool) or not isinstance(v, int) or v < low:
            raise ValueError(f"설정 파일의 {key}는 {low} 이상의 정수이거나 비어 있어야 해요")
        else:
            out[key] = v
    return out


def period(feature: str, plan: str, today: str) -> str:
    """무료 계정의 AI 초안은 체험(평생 한 묶음), 나머지는 달마다 세요 (통계와 나중의 공정 사용 한도용)."""
    return "trial" if plan == "free" and feature == "ai_draft" else today[:7]


def trial_used(q, account: str) -> int:
    rows = q("SELECT count FROM usage WHERE account_id = ? AND feature = 'ai_draft' AND period = 'trial'", (account,))
    return rows[0][0] if rows else 0


def reserve(q, account: str, plan: str, feature: str, today: str) -> str:
    """쓰기 전에 1을 올려요 → 되돌릴 때 쓸 기간. 잠글 때(ENFORCE)이고 한도를 넘으면 Over."""
    p = period(feature, plan, today)
    locked = enforce() and plan != "pass"
    if locked and feature != "ai_draft":
        raise Over(feature)
    limit = config()["free_ai_drafts"] if locked else None
    if limit == 0:
        raise Over(feature)
    if limit is None:
        q("INSERT INTO usage (account_id, feature, period, count) VALUES (?, ?, ?, 1) "
          "ON CONFLICT (account_id, feature, period) DO UPDATE SET count = usage.count + 1", (account, feature, p))
        return p
    rows = q("INSERT INTO usage (account_id, feature, period, count) VALUES (?, ?, ?, 1) "
             "ON CONFLICT (account_id, feature, period) DO UPDATE SET count = usage.count + 1 WHERE usage.count < ? RETURNING count",
             (account, feature, p, limit))
    if not rows:
        raise Over(feature)
    return p


def release(q, account: str, feature: str, p: str) -> None:
    """AI가 실패하면 올린 1을 되돌려요."""
    q("UPDATE usage SET count = count - 1 WHERE account_id = ? AND feature = ? AND period = ? AND count > 0", (account, feature, p))


def me_fields(q, account: str | None, plan: str | None) -> dict:
    """/api/me에 더하는 칸 (contracts/account-me 0.2)."""
    conf = config()
    out = {"enforce": enforce(), "free_ai_drafts": conf["free_ai_drafts"], "price_krw": conf["price_krw"]}
    if account:
        n = conf["free_ai_drafts"]
        out["trial_left"] = None if plan == "pass" or n is None else max(0, n - trial_used(q, account))
    return out


# ── 탈퇴와 다시 가입: 체험 흔적 ──────────────────────────────────────────

def keep_trial(q, account: str, now, stamp) -> None:
    """탈퇴할 때: 로그인 번호의 HMAC 값과 체험 횟수만 TRIAL_KEEP_DAYS 동안 남겨요 (계정과는 이어지지 않아요)."""
    used = trial_used(q, account)
    if not used:
        return
    until = stamp(now + timedelta(days=TRIAL_KEEP_DAYS))
    for (mark,) in q("SELECT subject_hmac FROM identities WHERE account_id = ?", (account,)):
        q("INSERT INTO trial_marks (subject_hmac, used, keep_until) VALUES (?, ?, ?) "
          "ON CONFLICT (subject_hmac) DO UPDATE SET used = excluded.used, keep_until = excluded.keep_until", (mark, used, until))


def restore_trial(q, account: str, mark: str, today_stamp: str) -> None:
    """다시 가입할 때: 남겨 둔 체험 횟수를 이어서 세요. 기간이 지난 흔적은 지워요."""
    q("DELETE FROM trial_marks WHERE keep_until <= ?", (today_stamp,))
    rows = q("SELECT used FROM trial_marks WHERE subject_hmac = ?", (mark,))
    if rows:
        q("INSERT INTO usage (account_id, feature, period, count) VALUES (?, 'ai_draft', 'trial', ?)", (account, rows[0][0]))
        q("DELETE FROM trial_marks WHERE subject_hmac = ?", (mark,))
