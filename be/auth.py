"""로그인: 카카오·구글, 세션, 가입 동의, 로그아웃, 탈퇴.

지키는 선 (CLAUDE.md, docs/work/launch-product-plan-2026-11-29.md):
- 비밀번호를 다루지 않아요. 로그인은 카카오·구글이 하고, 우리는 회원 번호(OpenID의 sub)만 받아요.
  그 번호도 서버 비밀값으로 HMAC을 씌워 저장해요. 원래 번호는 DB에 없어요.
- 이름·이메일·프로필은 받지 않아요. 요청하는 범위는 openid 하나예요. 네이버 로그인은 쓰지 않아요 (서버가 네이버에 접속하게 돼요).
- 서버가 밖으로 나가는 곳은 카카오·구글의 토큰 주소뿐이에요 (허락 목록). id_token은 그 주소에서 TLS로 바로 받아서
  서명 대신 iss·aud·exp를 확인해요 (OpenID Connect Core 3.1.3.7의 6).
- 세션: 무작위 32바이트, DB에는 SHA-256 해시만. 쿠키는 HttpOnly, SameSite=Lax, https면 __Host- 이름과 Secure. 30일.
- CSRF: 계정 주소(POST)는 JSON으로만 받고, Origin이 우리 주소나 우리 확장일 때만 받아요. 로그인은 state(구글은 PKCE도).
- 탈퇴하면 계정·로그인 번호·세션·동의 기록을 바로 지워요.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from . import db, plan, recorded
from .events import log_event

router = APIRouter()
recorded.load_env()                 # 아래 값을 정하기 전에 .env를 읽어요 (server.py보다 먼저 불려요)

PUBLIC_URL = (os.environ.get("PROMPATCH_PUBLIC_URL", "").strip() or "http://127.0.0.1:8000").rstrip("/")
_url = urllib.parse.urlsplit(PUBLIC_URL)
ORIGIN = f"{_url.scheme}://{_url.netloc}"
LOCAL = _url.hostname in ("127.0.0.1", "localhost")
SECURE = _url.scheme == "https"
COOKIE = "__Host-pp_session" if SECURE else "pp_session"
FLOW = "__Host-pp_login" if SECURE else "pp_login"          # 로그인 도중의 state·PKCE (10분)
SIGNUP = "__Host-pp_signup" if SECURE else "pp_signup"      # 처음 온 사람의 동의 화면까지 (15분)
SESSION_DAYS = 30
# 확장 ID: 고정되면 적어요. TODO(카티): 크롬 웹스토어에 올린 뒤 ID를 PROMPATCH_EXTENSION_ID에 (kartee-todo 13번)
EXTENSION_IDS = [x.strip() for x in os.environ.get("PROMPATCH_EXTENSION_ID", "").split(",") if x.strip()]
# 관리자 계정 번호(쉼표로 여럿). 내 계정 화면에 계정 번호가 보여요. TODO(카티): 운영할 사람의 계정 번호를 넣어요
ADMIN_IDS = {x.strip() for x in os.environ.get("PROMPATCH_ADMIN_IDS", "").split(",") if x.strip()}
# 가입 때 동의하는 문서와 판. 문서를 고치면 판을 올려요
DOCS = {"terms": "2026-11-29-draft", "privacy": "2026-11-29-draft", "age14": "1"}


def required_docs() -> list[str]:
    """꼭 동의해야 하는 것. 이용약관은 법률 검토 전 초안이라, 유료 기능을 잠그기(PROMPATCH_ENFORCE) 전에는 묻지 않고 화면에서도 숨겨요.
    TODO(카티): 법률 검토가 끝나면 늘 묻게 바꿔요 (kartee-todo 12번)"""
    return ["privacy", "age14"] + (["terms"] if plan.enforce() else [])

PROVIDERS = {
    "kakao": {"auth": "https://kauth.kakao.com/oauth/authorize", "token": "https://kauth.kakao.com/oauth/token",
              "iss": ("https://kauth.kakao.com",), "env": "KAKAO", "pkce": False},
    "google": {"auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
               "iss": ("https://accounts.google.com", "accounts.google.com"), "env": "GOOGLE", "pkce": True},
}
FAILED = "/?login=failed"


def now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def client(provider: str) -> tuple[str, str]:
    env = PROVIDERS[provider]["env"]
    return os.environ.get(f"{env}_CLIENT_ID", "").strip(), os.environ.get(f"{env}_CLIENT_SECRET", "").strip()


def fake_ok() -> bool:
    """내 PC에서만 쓰는 가짜 로그인 (키가 없을 때 화면을 시험하려고). 배포 주소에서는 켜지지 않아요."""
    return LOCAL and os.environ.get("PROMPATCH_FAKE_LOGIN", "").strip() == "1"


def available() -> list[str]:
    # TODO(카티): 카카오·구글 키를 .env에 넣으면 버튼이 켜져요 (kartee-todo 4, 5번)
    got = [p for p in PROVIDERS if client(p)[0]]
    return got + (["fake"] if fake_ok() else [])


_secret_cache: bytes | None = None


def secret() -> bytes | None:
    """HMAC 비밀값. 배포에서는 PROMPATCH_HMAC_SECRET이 꼭 있어야 해요 (없으면 로그인을 막아요).
    내 PC에서는 없으면 be/data/dev-secret에 한 번 만들어 둬요 (저장소에 안 올라가요)."""
    global _secret_cache
    value = os.environ.get("PROMPATCH_HMAC_SECRET", "").strip()
    if value:
        return value.encode()
    if not LOCAL:
        return None
    if _secret_cache is None:
        path = Path(__file__).resolve().parent / "data" / "dev-secret"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(secrets.token_hex(32), encoding="utf-8")
        _secret_cache = path.read_text(encoding="utf-8").strip().encode()
    return _secret_cache


def subject_hmac(provider: str, sub: str) -> str:
    return hmac.new(secret(), f"{provider}:{sub}".encode(), hashlib.sha256).hexdigest()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ── 짧게 쓰는 서명 쿠키 (로그인 도중, 동의 화면까지) ──────────────────────────

def sign(data: dict, ttl: int) -> str:
    # "="를 빼요: 쿠키 값에 "="가 있으면 따옴표로 감싸여 돌아와서 서명이 맞지 않아요
    body = base64.urlsafe_b64encode(json.dumps({**data, "exp": int(time.time()) + ttl}).encode()).decode().rstrip("=")
    return body + "." + hmac.new(secret(), body.encode(), hashlib.sha256).hexdigest()


def unsign(value: str | None) -> dict | None:
    if not value or "." not in value or secret() is None:
        return None
    body, mac = value.rsplit(".", 1)
    if not hmac.compare_digest(mac, hmac.new(secret(), body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    return data if data.get("exp", 0) > time.time() else None


def put_cookie(response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, path="/", secure=SECURE, httponly=True, samesite="lax")


def drop_cookie(response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=SECURE, httponly=True, samesite="lax")


def safe_next(value: str | None) -> str:
    """돌아갈 곳은 우리 주소 안의 경로만 (다른 사이트로 보내는 데 쓰이지 않게)."""
    v = value or "/"
    return v if v.startswith("/") and not v.startswith("//") and "\\" not in v else "/"


# ── 확인 ──────────────────────────────────────────────────────────────────

def origin_ok(request: Request) -> bool:
    origin = request.headers.get("origin", "")
    if origin == ORIGIN:
        return True
    if origin.startswith("chrome-extension://"):
        ext = origin.removeprefix("chrome-extension://")
        return ext in EXTENSION_IDS or (LOCAL and not EXTENSION_IDS)     # 내 PC에서 ID를 아직 안 정했으면 확장은 다 받아요
    return False


def refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def account_body(request: Request) -> dict | JSONResponse:
    """계정 주소의 요청: 우리 화면에서 온 JSON만 받아요."""
    if not origin_ok(request):
        return refuse(403, "이 화면에서는 할 수 없어요.")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return refuse(415, "JSON으로 보내 주세요.")
    raw = await request.body()
    if len(raw) > 2000:
        return refuse(413, "보낸 내용이 너무 커요.")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        return refuse(400, "보낸 내용을 읽지 못했어요.")
    return data if isinstance(data, dict) else refuse(400, "보낸 내용을 읽지 못했어요.")


def current(request: Request) -> tuple[str, str] | None:
    """로그인한 계정 → (계정 번호, 플랜). 아니면 None"""
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    with db.get().tx() as q:
        rows = q("SELECT s.account_id, s.expires_at, a.plan FROM sessions s JOIN accounts a ON a.id = s.account_id WHERE s.token_hash = ?",
                 (token_hash(token),))
        if not rows:
            return None
        account, expires, plan = rows[0]
        if expires <= stamp(now()):
            q("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
            return None
        from . import billing                       # 구독 기간이 끝났으면 무료로 (읽을 때 맞춰요)
        plan, expired_key = billing.settle_plan(q, account, plan)
    if expired_key:
        billing.drop_later(expired_key, account)    # 토스의 빌링키는 tx 밖에서, 따로 지워요
    return account, plan


def new_session(q, account: str, kind: str = "web") -> str:
    token = secrets.token_urlsafe(32)
    q("INSERT INTO sessions (token_hash, account_id, kind, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
      (token_hash(token), account, kind, stamp(now()), stamp(now() + timedelta(days=SESSION_DAYS))))
    return token


# ── 카카오·구글 ────────────────────────────────────────────────────────────

def check_id_token(provider: str, id_token: str, client_id: str) -> str:
    """토큰 주소에서 바로 받은 id_token → sub. iss·aud·exp가 맞지 않으면 ValueError"""
    try:
        part = id_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (IndexError, ValueError) as why:
        raise ValueError("bad_token") from why
    aud = claims.get("aud")
    if claims.get("iss") not in PROVIDERS[provider]["iss"] or (client_id not in aud if isinstance(aud, list) else aud != client_id):
        raise ValueError("bad_claims")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < time.time() or not claims.get("sub"):
        raise ValueError("expired")
    return str(claims["sub"])


def fetch_subject(provider: str, code: str, verifier: str | None) -> str:
    """인가 코드 → 회원 번호(sub). 시험에서는 이 함수를 바꿔 끼워요 (밖으로 나가지 않게)."""
    if provider == "fake":
        return code.removeprefix("fake:")
    cid, csecret = client(provider)
    form = {"grant_type": "authorization_code", "client_id": cid, "client_secret": csecret, "code": code,
            "redirect_uri": f"{PUBLIC_URL}/auth/{provider}/callback"}
    if verifier:
        form["code_verifier"] = verifier
    req = urllib.request.Request(PROVIDERS[provider]["token"], data=urllib.parse.urlencode(form).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"})
    with urllib.request.urlopen(req, timeout=10) as res:            # 허락 목록: 카카오·구글 토큰 주소
        got = json.loads(res.read())
    return check_id_token(provider, got.get("id_token", ""), cid)


@router.get("/auth/{provider}/start")
def login_start(provider: str, next: str = "/", user: str = "dev"):
    if provider not in available() or secret() is None:
        return RedirectResponse("/?login=unavailable", status_code=303)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48) if provider in PROVIDERS and PROVIDERS[provider]["pkce"] else None
    if provider == "fake":
        url = f"/auth/fake/callback?code=fake:{urllib.parse.quote(user[:20])}&state={state}"      # 가짜: 이름으로 사람을 나눠요
    else:
        params = {"client_id": client(provider)[0], "redirect_uri": f"{PUBLIC_URL}/auth/{provider}/callback",
                  "response_type": "code", "scope": "openid", "state": state}
        if verifier:
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            params.update(code_challenge=challenge, code_challenge_method="S256")
        url = PROVIDERS[provider]["auth"] + "?" + urllib.parse.urlencode(params)
    response = RedirectResponse(url, status_code=303)
    put_cookie(response, FLOW, sign({"p": provider, "s": state, "v": verifier, "n": safe_next(next)}, 600), 600)
    return response


@router.get("/auth/{provider}/callback")
def login_callback(request: Request, provider: str, code: str = "", state: str = ""):
    flow = unsign(request.cookies.get(FLOW))
    if not flow or flow.get("p") != provider or not code or not hmac.compare_digest(str(flow.get("s", "")), state):
        log_event("login_failed", code="STATE", provider=provider if provider in PROVIDERS or provider == "fake" else "?")
        return RedirectResponse(FAILED, status_code=303)
    try:
        sub = fetch_subject(provider, code, flow.get("v"))
    except Exception as why:                       # 응답 내용은 남기지 않고 종류만
        log_event("login_failed", code=type(why).__name__, provider=provider)
        return RedirectResponse(FAILED, status_code=303)
    mark = subject_hmac(provider, sub)
    with db.get().tx() as q:
        rows = q("SELECT account_id FROM identities WHERE provider = ? AND subject_hmac = ?", (provider, mark))
        token = new_session(q, rows[0][0]) if rows else None
    if token:
        response = RedirectResponse(flow["n"], status_code=303)
        put_cookie(response, COOKIE, token, SESSION_DAYS * 86400)
        log_event("login", provider=provider)
    else:                                          # 처음 온 사람: 동의 화면으로
        response = RedirectResponse("/signup.html", status_code=303)
        put_cookie(response, SIGNUP, sign({"p": provider, "h": mark, "n": flow["n"]}, 900), 900)
    drop_cookie(response, FLOW)
    return response


# ── 가입 동의, 내 계정, 로그아웃, 탈퇴 ───────────────────────────────────────

@router.post("/api/consent")
async def consent(request: Request):
    data = await account_body(request)
    if isinstance(data, JSONResponse):
        return data
    pending = unsign(request.cookies.get(SIGNUP))
    if not pending:
        return refuse(401, "로그인부터 다시 해 주세요.")
    if not all(data.get(doc) is True for doc in required_docs()):
        return refuse(400, "필수 항목에 모두 동의해 주세요.")
    with db.get().tx() as q:
        rows = q("SELECT account_id FROM identities WHERE provider = ? AND subject_hmac = ?", (pending["p"], pending["h"]))
        if rows:                                   # 두 번 눌렀을 때
            account = rows[0][0]
        else:
            account = secrets.token_hex(16)
            q("INSERT INTO accounts (id, plan, created_at) VALUES (?, 'free', ?)", (account, stamp(now())))
            q("INSERT INTO identities (provider, subject_hmac, account_id) VALUES (?, ?, ?)", (pending["p"], pending["h"], account))
            for doc, version in DOCS.items():
                if data.get(doc) is True:                   # 동의한 것만 적어요 (약관은 잠금 전에는 묻지 않아요)
                    q("INSERT INTO consents (account_id, doc, version, agreed_at) VALUES (?, ?, ?, ?)", (account, doc, version, stamp(now())))
            plan.restore_trial(q, account, pending["h"], stamp(now()))      # 탈퇴했다 다시 오면 체험 횟수를 이어서 세요
        token = new_session(q, account)
    response = JSONResponse({"ok": True, "next": pending["n"]})
    put_cookie(response, COOKIE, token, SESSION_DAYS * 86400)
    drop_cookie(response, SIGNUP)
    log_event("signup", provider=pending["p"])
    return response


@router.post("/api/me")
async def me(request: Request):
    """내 계정 (contracts/account-me.schema.json). 로그인 전에도 불러요: 켜진 로그인 방법을 알려 줘요."""
    data = await account_body(request)
    if isinstance(data, JSONResponse):
        return data
    who = current(request)
    from . import notice
    out = {"version": "0.3", "logged_in": bool(who), "providers": available(), "notice": notice.current()}
    if who:
        out.update(plan=who[1], account=who[0], admin=who[0] in ADMIN_IDS)
    with db.get().tx() as q:
        out.update(plan.me_fields(q, who and who[0], who and who[1]))
    return out


@router.post("/api/logout")
async def logout(request: Request):
    data = await account_body(request)
    if isinstance(data, JSONResponse):
        return data
    token = request.cookies.get(COOKIE)
    if token:
        with db.get().tx() as q:
            q("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
    response = JSONResponse({"ok": True})
    drop_cookie(response, COOKIE)
    return response


def delete_account(q, account: str) -> None:
    """탈퇴: 그 계정의 줄을 모두 바로 지워요. 체험 흔적(HMAC 값과 횟수)만 계정과 끊어 남겨요 (be/plan.py)."""
    plan.keep_trial(q, account, now(), stamp)
    from . import billing
    billing.detach(q, account)                      # 결제 기록은 연결만 끊어 남기고, 구독 줄은 지워요
    for table in db.ACCOUNT_TABLES:
        q(f"DELETE FROM {table} WHERE account_id = ?", (account,))
    q("DELETE FROM accounts WHERE id = ?", (account,))


@router.post("/api/account/delete")
async def account_delete(request: Request):
    data = await account_body(request)
    if isinstance(data, JSONResponse):
        return data
    who = current(request)
    if not who:
        return refuse(401, "로그인한 뒤에 할 수 있어요.")
    if data.get("confirm") is not True:
        return refuse(400, "탈퇴를 한 번 더 확인해 주세요.")
    from . import billing
    await asyncio.to_thread(billing.forget_card, who[0])     # 토스의 빌링키부터 지워요 (tx 밖에서, 다른 요청을 막지 않게)
    with db.get().tx() as q:
        delete_account(q, who[0])
    response = JSONResponse({"ok": True})
    drop_cookie(response, COOKIE)
    log_event("account_deleted")
    return response


@router.post("/api/admin/stats")
async def admin_stats(request: Request):
    """관리자 지표 (개수만). 관리자 계정만 볼 수 있어요."""
    data = await account_body(request)
    if isinstance(data, JSONResponse):
        return data
    who = current(request)
    if not who or who[0] not in ADMIN_IDS:
        return refuse(403, "관리자만 볼 수 있어요.")
    from . import stats
    return stats.report()
