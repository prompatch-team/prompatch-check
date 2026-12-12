"""서버: 화면(apps/web-legacy/)을 내보내고, 조건 뽑기와 점검을 이어 줘요.

실행 (저장소 맨 위 폴더에서): python -m uvicorn apps.api.server:app --port 8000
API 키 없이: PROMPATCH_AI_MODE=recorded (저장된 예시 응답만 써요. ai/ 코드가 없으면 늘 이 모드예요. apps/api/recorded.py)

주소
- POST /api/extract   {"guide": "..."}                        → {"conditions": 조건 목록, "dropped": 버린 목록}
- POST /api/check     {"conditions": 조건 목록, "request": 점검 요청} → 점검 결과 (정적 분석만, AI 안 부름)
- POST /api/judge     {"conditions": 조건 목록, "request": 점검 요청} → 점검 결과 (정성 조건만 AI 참고를 붙임. 상태는 늘 직접 볼 것)
- POST /api/draft     {"conditions": 조건 목록, "request": 초안 요청} → 초안 결과 (AI 말투 초안. 로그인 없이 IP 한도로만 막아요)
- POST /api/photos    사진 확인 요청(packages/contracts/photo-request) → 점검 결과에 덧붙일 조각(photo-result). 확장에서 AI 확인을 켰을 때만 와요
- POST /api/feedback  {"consent": true, "kind", "id", "label", "status"} → {"saved": true}
- POST /api/reader-step  {"action": "join"|"like", "stage"} → {"saved": true}  (단계별 확인 시험, 참가 열쇠일 때만)
- POST /api/key     {} → {"need": 거짓} (시험 기간이 아닐 때) 또는 {"need": 참, "role": "admin"|"tester"} (맞는 열쇠일 때)
  시험 기간(PROMPATCH_TEST_KEYS=1일 때만, 기본 꺼짐)에는 점검·AI 주소가 모두 X-PromPatch-Key 머리글의 열쇠를 봐요 (apps/api/testers.py)
- GET  /api/health  {"ok": true} (독자 엔진 스위치가 켜져 있으면 "reader": true를 더해요. 화면이 처음 열 때 한 번 물어요)
- GET  /extension.zip  크롬 확장 zip (apps/extension/make.py와 같은 방식으로 한 번 만들어 두고 내려줘요. 웹 화면의 "확장 프로그램 받기")

지키는 것 (.claude/claude-security-guidance.md)
- 서버가 밖으로 보내는 요청은 AI API 하나뿐이에요 (packages.extractor.client.call). 네이버나 체험단 플랫폼에 접속하지 않아요.
- 받은 가이드·원고 글은 점검에만 쓰고, 파일·DB·로그에 남기지 않아요. 오류가 나도 오류 종류만 남겨요.
- "판정이 틀렸어요"는 동의한 경우에만, 조건 이름과 판정만 저장해요.
- 사진 확인으로 받은 사진과 AI가 거기서 읽은 글자도 남기지 않아요. 기록은 사진 수, 오류 종류, 토큰 수, 걸린 시간뿐이에요.
- 주고받는 값은 packages/contracts/ 형식으로 확인해요. 길이 한도는 AI를 부르기 전에 확인해요.
- IP별 한도는 X-Forwarded-For를 그대로 믿지 않아요.
"""
from __future__ import annotations

import base64
import binascii
import functools
import itertools
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from jsonschema import Draft202012Validator

from packages.checker import engine, photo_rules as photos
from apps.api import recorded, testers
from .events import alarm, log_event, ms

ROOT = Path(__file__).resolve().parents[2]
# AI 코드(ai/)가 있을 때만 불러와요. 없으면 저장된 응답 모드로만 돌아요 (apps/api/recorded.py).
# 있는데 불러오다 실패하면 그대로 오류를 내요 (설치가 깨진 것을 숨기지 않아요).
AI_READY = (ROOT / "packages/extractor" / "extract.py").exists()
if AI_READY:
    from packages.extractor import client as ai_client
    from packages.draft import draft as ai_draft
    from packages.extractor import extract as ai_extract
    from packages.extractor import judge as ai_judge
    from packages.extractor import photos as ai_photos
    from packages.reader import promreader_names as ai_names
    from packages.reader import reader as ai_reader
    from packages.reader.subengines.click import checks as click_checks
FE = ROOT / "apps/web-legacy"
# 크롬 확장 폴더(apps/extension/)가 있을 때만 확장 zip을 내려줘요. 없는 서버에서는 그 주소가 404예요
EXT_READY = (ROOT / "apps/extension" / "make.py").exists() and (FE / "app.js").exists()
# 확장에 넣을 서버 주소. 배포 주소는 저장소에 적지 않고 서버의 환경 변수로만 받아요. 없으면 요청이 들어온 주소를 써요
PUBLIC_URL_ENV = "PROMPATCH_PUBLIC_URL"
MAX_ZIPS = 4               # 만들어 둔 확장 zip을 기억하는 주소 수 (요청의 주소는 보내는 쪽이 바꿀 수 있어서 주소별로 따로 기억해요)
EXT_FAILED = "확장 프로그램을 준비하지 못했어요. 잠시 뒤에 다시 해 주세요."
FEEDBACK_FILE = Path(__file__).resolve().parent / "data" / "feedback.jsonl"   # 저장소에 올라가지 않아요
# 화면에 필요한 파일만 내보내요 (테스트 파일, 만드는 스크립트, 자체 시험 파일은 내보내지 않아요)
STATIC = {
    "": ("index.html", "text/html; charset=utf-8"),
    "index.html": ("index.html", "text/html; charset=utf-8"),
    "style.css": ("style.css", "text/css; charset=utf-8"),
    "web.css": ("web.css", "text/css; charset=utf-8"),               # 웹 화면의 새 모양 (2026-12-01 시안. 확장 패널은 쓰지 않아요)
    "web.js": ("web.js", "text/javascript; charset=utf-8"),          # 웹 화면의 틀: 위쪽 탭, 왼쪽 메뉴, 보관함 목록
    "analyze.js": ("analyze.js", "text/javascript; charset=utf-8"),
    "mock-data.js": ("mock-data.js", "text/javascript; charset=utf-8"),
    "api.js": ("api.js", "text/javascript; charset=utf-8"),
    "reader.js": ("reader.js", "text/javascript; charset=utf-8"),
    "results.js": ("results.js", "text/javascript; charset=utf-8"),
    "calendar.js": ("calendar.js", "text/javascript; charset=utf-8"),      # 캘린더로 보내기
    "store.js": ("store.js", "text/javascript; charset=utf-8"),      # 이 기기 안 저장소. 서버로 보내는 코드가 없어요
    "vault.js": ("vault.js", "text/javascript; charset=utf-8"),      # 캠페인 보관함 (이 브라우저 안에만)
    "style.js": ("style.js", "text/javascript; charset=utf-8"),      # 말투 카드 만들기 (코드로만. 서버로 보내는 코드가 없어요)
    "voice.js": ("voice.js", "text/javascript; charset=utf-8"),      # 내 말투 카드 (이 브라우저 안에만)
    "draft.js": ("draft.js", "text/javascript; charset=utf-8"),      # 가이드 뼈대와 AI 말투 초안
    "app.js": ("app.js", "text/javascript; charset=utf-8"),
    "privacy.html": ("privacy.html", "text/html; charset=utf-8"),
    "404.html": ("404.html", "text/html; charset=utf-8"),
    "favicon.svg": ("favicon.svg", "image/svg+xml"),
    "favicon-16.png": ("favicon-16.png", "image/png"),
    "favicon-32.png": ("favicon-32.png", "image/png"),
    "og-image.png": ("og-image.png", "image/png"),
    "assets/landing-reference.png": ("assets/landing-reference.png", "image/png"),      # 랜딩 페이지의 편집기 미리보기 그림
    "fonts/Pretendard-Regular.subset.woff2": ("fonts/Pretendard-Regular.subset.woff2", "font/woff2"),
    "fonts/Pretendard-Bold.subset.woff2": ("fonts/Pretendard-Bold.subset.woff2", "font/woff2"),
    "fonts/OFL-Pretendard.txt": ("fonts/OFL-Pretendard.txt", "text/plain; charset=utf-8"),
    # PromReader 캐릭터 그림 16장 (2026-12-06 카티 결정). 네 글자 이름 그대로예요 (packages/reader/promreader_names.py의 글자와 같은지는 시험이 봐요)
    **{f"assets/promreader/{''.join(c)}.png": (f"assets/promreader/{''.join(c)}.png", "image/png") for c in itertools.product("QT", "GP", "VM", "JB")},
}

MAX_BODY = 400_000        # 요청 본문 바이트
# 사진 확인(/api/photos)만 본문이 커요. 사진은 확장이 줄여서 보내고, 여기서 장수와 크기를 한 번 더 막아요.
# ponytail: 사진의 가로세로는 보지 않고 바이트만 막아요. 일부러 큰 사진을 보내도 AI가 줄여 읽어서 토큰에는 위가 있고,
# 횟수는 한도로 막아요. 가로세로까지 막으려면 JPEG 머리를 읽으면 돼요.
PHOTO_PATH = "/api/photos"
MAX_PHOTO_BODY = 4_000_000
MAX_PHOTO_BYTES = {"find": 60_000, "show": 60_000, "read": 300_000}   # 사진 한 장의 바이트 (base64를 푼 뒤)
MAX_READ_PICTURES = 8     # 2차(read)로 다시 보는 사진 수
MAX_GUIDE = 20_000        # 가이드 글자 수 (AI에 보내는 한도는 PROMPATCH_AI_MAX_GUIDE)
MAX_DRAFT = 60_000        # 원고 글자 수
MAX_CONDITIONS = 80       # 조건 개수
MAX_ITEMS = 50            # 조건 하나의 키워드·태그·금지어 개수
MAX_ITEMS_TOTAL = 400     # 조건 전체의 키워드·태그·금지어 개수
MAX_ITEM_CHARS = 200      # 키워드·문구 하나의 글자 수
MAX_FEEDBACK_BYTES = 5_000_000
FEEDBACK_KEEP_DAYS = 183   # "판정이 틀렸어요" 기록은 6개월 동안만 둬요 (apps/web-legacy/privacy.html)
WINDOW = 600              # 한도를 세는 시간 (초)


def env_number(name: str, default: int, allow_zero: bool = False) -> int:
    """환경 변수의 숫자. 비어 있거나 숫자가 아니면 기본값을 써요."""
    value = os.environ.get(name, "").strip()
    if value.isdigit() and (int(value) > 0 or allow_zero):
        return int(value)
    return default


recorded.load_env()                                                  # .env를 먼저 읽고 나서 아래 값을 정해요
# AI를 부르는 주소는 돈이 들어서 횟수를 막아요.
# ponytail: 서버 한 대의 메모리에만 세요. 서버를 여러 대로 늘리면 공용 저장소(예: Redis)로 옮겨야 해요.
EXTRACT_PER_IP = env_number("PROMPATCH_EXTRACT_PER_IP", 10)          # IP 하나가 10분에
EXTRACT_PER_DAY = env_number("PROMPATCH_EXTRACT_PER_DAY", 500)       # 서버 전체가 하루에
# 서버 앞에 있는, 믿을 수 있는 프록시의 수. 0이면 X-Forwarded-For를 아예 보지 않아요.
# 이 헤더는 요청하는 쪽이 마음대로 적을 수 있어서, 믿는 프록시가 붙인 뒤쪽 값만 읽어요.
PROXY_HOPS = env_number("PROMPATCH_PROXY_HOPS", 0, allow_zero=True)
# AI에 보내는 글의 한도 (AI를 부르기 전에 확인). 정적 분석 한도(MAX_GUIDE, MAX_DRAFT)보다 클 수는 없어요.
AI_MAX_GUIDE = min(env_number("PROMPATCH_AI_MAX_GUIDE", MAX_GUIDE), MAX_GUIDE)
AI_MAX_DRAFT = min(env_number("PROMPATCH_AI_MAX_DRAFT", 20_000), MAX_DRAFT)
JUDGE_RETRY = "AI 확인은 잠시 뒤 다시 해 주세요"
# AI 말투 초안 (2026-12-01 되살림. 로그인·플랜 없이 IP 한도로만 막아요): 한 번에 드는 돈이 커서 따로, 더 좁게 막아요. 셋 다 설정값이에요.
DRAFT_PER_IP = env_number("PROMPATCH_DRAFT_PER_IP", 6)              # IP 하나가 10분에 (만들기와 고치기를 따로 세요)
DRAFT_PER_DAY = env_number("PROMPATCH_DRAFT_PER_DAY", 200)          # 서버 전체가 하루에
DRAFT_MAX_PREVIOUS = 12_000      # 고치기 요청에 실어 보내는 지난 초안과 고칠 것의 글자 수 (우리 기준. 초안 하나는 보통 1~3천 자예요)
DRAFT_RETRY = "AI 초안은 잠시 뒤 다시 해 주세요"
# 독자 엔진과 PromReader (2026-12-05 카티 결정): 기본은 켜짐이에요. 배포 사이트에서 써 볼 수 있게요 (docs/plan/2026-12-04-reader-engine-v0.md).
# 끄려면 PROMPATCH_READER=0이에요. 로컬과 배포가 같은 기본값이에요. 한도는 초안·추천 제목과 같은 값을 따로 세요
READER_ENV = "PROMPATCH_READER"
READER_RETRY = "독자 추천은 잠시 뒤 다시 받아 주세요"


def reader_on() -> bool:
    return os.environ.get(READER_ENV, "").strip() != "0"


def with_reader(got: dict) -> dict:
    """가이드 읽기·점검·health 답에 독자 엔진 스위치가 켜졌다는 표시를 붙여요 (#155). 화면은 이 표시가 있을 때만 추천 카드를 보여 줘요.
    꺼져 있으면 답이 지금과 바이트까지 같아요. 다시 연 캠페인은 가이드를 다시 읽지 않아서, 화면이 처음 열 때 health로 한 번 물어요
    (전에는 따로 묻는 요청을 두지 않았어요. 2026-12-05 카티 결정으로 바꿈. 새 주소를 만들지 않고 AI도 열쇠도 쓰지 않아요)."""
    return {**got, "reader": True} if reader_on() else got


def reader_names() -> dict | None:
    """PromReader 이름표 (2026-12-06 카티 결정): 화면이 이 기기에 저장된 옛 추천에 지금 이름을 다시 붙일 때 써요. AI를 부르지 않아요.
    축의 안쪽 값(skim, now …)마다 글자와 화면 이름, 유형마다 쉬운 이름이에요. 영어 이름은 싣지 않아요. 이름은 packages/reader/promreader_names.py 한 곳에서 읽어요."""
    if not AI_READY:
        return None
    axes = {axis: {"title": sides["title"], "sides": {side: {"letter": said[0], "label": said[1]} for side, said in sides.items() if side != "title"}}
            for axis, sides in ai_names.AXES.items()}
    return {"order": list(ai_names.ORDER), "axes": axes, "types": {".".join(key): name for key, (name, _english) in ai_names.TYPES.items()}}
AI_BANNED = "이 캠페인은 가이드가 AI 사용을 막고 있어요. 까닭을 보고 다시 눌러 주세요."      # 첫 문장은 apps/web-legacy/draft.js의 경고와 같아요. 경고를 확인하지 않은 요청에 돌려줘요
AI_BAN_UNKNOWN = "AI 사용 금지 여부를 확인하지 못했어요. 가이드를 다시 읽어 주세요."      # ai_ban 칸도 가이드 글도 안 왔을 때 (통과시키지 않아요)
# 개수만 세는 화면 일 (서버 기록의 ui). 여기 없는 이름은 받지 않아요
UI_EVENTS = ("skeleton_make", "draft_make", "draft_copy")
# 글 AI의 판단은 참고예요 (2026-12-01 카티 결정. 사진 확인과 같은 원칙): AI 답만으로 잘 지킨 것(kept)·고칠 것(missing)이 되지 않아요.
# 늘 직접 볼 것(hold)으로 두고, AI가 어떻게 봤는지는 설명에만 남겨요. 근거 문장의 자리(draft_spans)는 그대로 둬요
AI_LEANS = {"kept": "지킨 것 같아요", "missing": "빠진 것 같아요"}
LOOK_YOURSELF = "글을 보고 직접 확인해 주세요"
PHOTO_FAILED = "사진은 확인하지 못했어요"
# 서버에 AI 키가 없을 때 블로거에게 보여 주는 말. 키 이야기는 서버 기록의 이유 코드(AI_NO_KEY)에만 남겨요
# 화면이 이 말 뒤에 "먼저 읽은 결과는 그대로예요"를 붙여서, 코드로 센 결과 이야기는 여기서 하지 않아요
AI_OFF = "지금은 AI로 가이드를 읽을 수 없어요. 잠시 뒤 다시 해 주세요."


def _schema(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((ROOT / "packages/contracts" / f"{name}.schema.json").read_text(encoding="utf-8")))


SCHEMAS = {name: _schema(name) for name in ("conditions", "check-request", "check-result", "photo-request", "photo-result",
                                                 "draft-request", "draft-result", "title-request", "title-result",
                                                 "reader-request", "reader-result", "title-check-request", "title-check-result")}


class Problem(Exception):
    """화면에 보여 줄 오류. 메시지에 받은 글을 넣지 않아요."""

    def __init__(self, status: int, message: str, more: dict | None = None):
        self.status, self.message, self.more = status, message, more or {}      # more: 오류와 같이 돌려줄 칸 (지금은 ai_ban뿐이에요)


def shape_errors(kind: str, data) -> list[str]:
    """형식에 안 맞는 곳의 위치만 돌려줘요. 값(글)은 넣지 않아요."""
    return sorted({"/".join(str(p)[:40] for p in e.path) or "(맨 위)" for e in SCHEMAS[kind].iter_errors(data)})


def require_shape(kind: str, data, name: str) -> None:
    bad = shape_errors(kind, data)
    if bad:
        raise Problem(422, f"{name} 형식이 달라요: " + ", ".join(bad[:8]))


def require_small(conditions: dict) -> None:
    """조건 목록이 지나치게 크면 거절해요. 큰 입력으로 서버를 오래 붙잡는 것을 막아요."""
    total = 0
    if len(conditions["conditions"]) > MAX_CONDITIONS:
        raise Problem(413, "가이드 항목이 너무 많아요.")
    for cond in conditions["conditions"]:
        for value in cond["params"].values():
            items = value if isinstance(value, list) else [value]
            if len(items) > MAX_ITEMS:
                raise Problem(413, "가이드 항목 하나에 키워드가 너무 많아요.")
            total += len(items) if isinstance(value, list) else 0
            if any(isinstance(v, str) and len(v) > MAX_ITEM_CHARS for v in items):
                raise Problem(413, "키워드나 문구가 너무 길어요.")
            if any(isinstance(v, (dict, list)) for v in items):
                raise Problem(422, "조건 목록 형식이 달라요: params")
    if total > MAX_ITEMS_TOTAL:
        raise Problem(413, "가이드 항목에 든 키워드가 너무 많아요.")


class Limiter:
    """한 주소(IP)가 10분에 부를 수 있는 횟수와, 서버 전체가 하루에 받을 횟수를 막아요."""

    def __init__(self, per_ip, per_day):
        self.per_ip, self.per_day = per_ip, per_day      # 숫자, 또는 숫자를 돌려주는 함수
        self.lock = threading.Lock()
        self.by_ip: dict[str, list[float]] = {}
        self.day, self.count = "", 0

    def allow(self, ip: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        per_ip = self.per_ip() if callable(self.per_ip) else self.per_ip
        per_day = self.per_day() if callable(self.per_day) else self.per_day
        with self.lock:
            today = time.strftime("%Y-%m-%d", time.gmtime(now))
            if today != self.day:
                self.day, self.count = today, 0
            recent = [t for t in self.by_ip.get(ip, []) if now - t < WINDOW]
            if len(recent) >= per_ip or self.count >= per_day:
                self.by_ip[ip] = recent
                return False
            self.by_ip[ip] = recent + [now]
            self.count += 1
            if len(self.by_ip) > 5000:      # 오래된 IP 기록은 지워요
                self.by_ip = {k: v for k, v in self.by_ip.items() if v and now - v[-1] < WINDOW}
            return True


def new_limiters() -> dict[str, Limiter]:
    return {
        "extract": Limiter(lambda: EXTRACT_PER_IP, lambda: EXTRACT_PER_DAY),   # AI를 불러요 (돈이 들어요)
        "judge": Limiter(lambda: EXTRACT_PER_IP, lambda: EXTRACT_PER_DAY),     # AI를 불러요 (같은 한도)
        # 사진 확인은 점검 한 번에 AI를 세 번까지 불러요 (find, read, show). 그래서 가이드 읽기 한도의 세 배예요
        "photos": Limiter(lambda: EXTRACT_PER_IP * 3, lambda: EXTRACT_PER_DAY * 3),
        "check": Limiter(120, 50_000),                                         # AI는 안 부르지만 서버 일을 시켜요
        "feedback": Limiter(20, 2_000),                                        # 파일에 써요
        "timing": Limiter(120, 50_000),                                        # 걸린 시간 숫자만 기록해요
        "download": Limiter(20, 5_000),                                        # 확장 zip 받기 (파일이 커서 횟수를 막아요)
        "draft": Limiter(lambda: DRAFT_PER_IP, lambda: DRAFT_PER_DAY),         # AI 말투 초안 (가장 비싸요)
        "event": Limiter(120, 50_000),                                         # 화면 일의 개수만 기록해요
        "reader": Limiter(lambda: DRAFT_PER_IP, lambda: DRAFT_PER_DAY),        # 독자 엔진 (AI를 한 번, 검사에 걸리면 한 번 더). 초안·추천 제목과 같은 한도
        "key": Limiter(20, 50_000),                                            # 처음 보는 열쇠를 느린 셈으로 확인하는 횟수 (마구 대 보지 못하게)
    }


limiters = new_limiters()
app = FastAPI(title="PromPatch", docs_url=None, redoc_url=None, openapi_url=None)
# 열쇠를 켰는데 확인 파일이 없거나 깨졌으면 시작할 때 크게 알려요. 서버는 켜지지만 점검·AI 요청은 모두 거절돼요
if (_key_problem := testers.startup_problem()):
    alarm(_key_problem)


@app.middleware("http")
async def guard(request: Request, call_next):
    length = request.headers.get("content-length")
    # 서버 앞단이 주소 앞에 경로를 붙여 넘겨도(/prod/api/photos) 맞게, 주소의 끝으로 봐요
    if length and length.isdigit() and int(length) > (MAX_PHOTO_BODY if request.url.path.endswith(PHOTO_PATH) else MAX_BODY):
        return JSONResponse({"error": "보낸 내용이 너무 커요."}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    # 글꼴은 바뀌지 않는 파일이라 브라우저가 오래 들고 있게 해요 (약 540KB를 매번 받지 않게). 나머지는 저장하지 않아요.
    # 캐릭터 그림(/assets/)은 하루만 들고 있게 해요 (2026-12-06. 그림을 바꿀 수 있어서 글꼴처럼 길게 잡지 않아요)
    fixed = request.url.path.startswith("/fonts/") and response.status_code == 200
    daily = request.url.path.startswith("/assets/") and response.status_code == 200
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if fixed else "public, max-age=86400" if daily else "no-store"
    response.headers["X-Frame-Options"] = "DENY"                               # 다른 사이트가 이 화면을 틀 안에 넣지 못하게
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


@app.exception_handler(Problem)
async def on_problem(request: Request, why: Problem):
    return JSONResponse({"error": why.message, **why.more}, status_code=why.status)


@app.exception_handler(RequestValidationError)
async def on_bad_body(request: Request, why: RequestValidationError):
    return JSONResponse({"error": "보낸 내용을 읽지 못했어요."}, status_code=400)   # 받은 값을 되돌려 보내지 않아요


@app.exception_handler(Exception)
async def on_crash(request: Request, why: Exception):
    log_event("error", kind=type(why).__name__, path=request.url.path)        # 오류 종류와 주소만. 내용은 남기지 않아요
    return JSONResponse({"error": "서버에서 문제가 생겼어요. 잠시 뒤에 다시 해 주세요."}, status_code=500)


def quiet(handler):
    """주소 안에서 난 오류를 여기서 끝내요. 밖으로 새면 서버 프로그램(uvicorn)이 오류 내용까지 로그에 찍어요."""
    @functools.wraps(handler)
    async def wrapper(request: Request):
        try:
            return await handler(request)
        except Problem:
            raise
        except Exception as why:        # 오류 종류와 주소만 남겨요. 오류 문장에는 받은 글이 섞여 있을 수 있어요
            log_event("error", kind=type(why).__name__, path=request.url.path)
            return JSONResponse({"error": "서버에서 문제가 생겼어요. 잠시 뒤에 다시 해 주세요."}, status_code=500)
    return wrapper


async def body(request: Request, limit: int = MAX_BODY) -> dict:
    """JSON 본문을 읽어요. 한도를 넘으면 다 읽기 전에 그만 읽어요."""
    # JSON이라고 밝힌 요청만 받아요. 다른 사이트의 화면이 방문자 몰래 이 주소를 부르는 것을 브라우저가 막게 돼요.
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise Problem(415, "JSON으로 보내 주세요.")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise Problem(413, "보낸 내용이 너무 커요.")
        chunks.append(chunk)
    try:
        data = json.loads(b"".join(chunks))
    except ValueError:
        raise Problem(400, "보낸 내용을 읽지 못했어요.") from None
    if not isinstance(data, dict):
        raise Problem(400, "보낸 내용을 읽지 못했어요.")
    return data


def client_ip(request: Request) -> str:
    """한도를 셀 때 쓰는 주소. X-Forwarded-For는 요청하는 쪽이 지어낼 수 있어서 기본으로는 보지 않아요.

    PROMPATCH_PROXY_HOPS가 n이면 "믿는 프록시가 n개 있다"는 뜻이라, 헤더의 뒤에서 n번째 값을 써요.
    (프록시는 자기가 본 주소를 맨 뒤에 붙여요. 앞쪽 값은 요청하는 쪽이 적은 것일 수 있어요.)
    """
    peer = request.client.host if request.client else "unknown"
    if PROXY_HOPS <= 0:
        return peer
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    return hops[-PROXY_HOPS][:64] if len(hops) >= PROXY_HOPS else peer


# 시험 기간 이용 열쇠 (2026-12-05): 열쇠는 머리글로만 받아요 (주소와 기록에는 넣지 않아요)
KEY_HEADER = "x-prompatch-key"
KEY_NEEDED = "지금은 시험 기간이라 초대받은 분만 쓸 수 있어요. 받은 이용 열쇠를 넣어 주세요."


async def key_of(request: Request) -> dict | None:
    """점검·AI 주소의 맨 앞에서 불러요. 시험 기간이 아니면 None, 맞는 열쇠면 {"role", "n"}, 아니면 403.

    없는 열쇠·틀린 열쇠·끈 열쇠는 같은 말로 거절해요. 처음 보는 열쇠는 느린 셈을 하기 전에 IP 한도를 세요."""
    if not testers.keys_on():
        return None
    key = request.headers.get(KEY_HEADER, "")
    got = testers.known(key)
    if got is testers.MISS:
        if not limiters["key"].allow(client_ip(request)):
            raise Problem(429, "열쇠를 너무 자주 넣었어요. 10분쯤 뒤에 다시 해 주세요.")
        got = await _in_thread(testers.who, key)
    if got is None:
        raise Problem(403, KEY_NEEDED, {"key": True})
    return got


def allow(name: str, request: Request, me: dict | None) -> bool:
    """한도를 세요. 관리자 열쇠는 세지 않아요 (팀원 시험용, 2026-12-05)."""
    return bool(me and me["role"] == "admin") or limiters[name].allow(client_ip(request))


def tokens(usage) -> dict:
    """AI 사용량에서 기록할 숫자만. 비용은 토큰 수로 계산한 원 단위 어림값이에요 (packages/extractor/client.py의 PRICES, 환율 설정)."""
    usage = usage or {}
    return {"input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
            "cache_read_tokens": usage.get("cache_read_input_tokens"),
            "cache_write_tokens": usage.get("cache_creation_input_tokens"),
            "cost_krw": ai_client.cost_krw(usage, ai_extract.model_name())}


def condition_counts(conds: list) -> dict:
    """조건 수: 정적(코드가 세는 것), 정성(셀 수 없는 것), 원고 밖. 0개면 이상 징후로 표시해요."""
    out = {"conditions": len(conds),
           "conditions_static": sum(bool(c.get("countable")) for c in conds),
           "conditions_qualitative": sum(not c.get("countable") and c.get("type") != "outside_draft" for c in conds),
           "conditions_outside": sum(c.get("type") == "outside_draft" for c in conds)}
    if not conds:
        out["anomaly"] = "NO_CONDITIONS"
    return out


MANY_POSTS = "글이 여러 개 들어왔어요. 블로그 화면에서 점검할 글 하나만 열고 복사해 붙여 넣어 주세요."


def require_one_post(req: dict) -> None:
    """보기 화면에서 글 여러 개가 한꺼번에 복사됐으면 점검하지 않아요 (사진·글자 수가 섞여서 틀린 결과가 나와요)."""
    posts = engine.count_posts(req["draft_text"])
    if posts > 1:
        log_event("refused", code="MANY_POSTS", posts=posts)
        raise Problem(422, MANY_POSTS)


def judged_ban(conditions: dict, guide_text) -> dict | None:
    """가이드가 생성형 AI로 글 쓰는 것을 막는지 ({banned, quotes}). 알 수 없으면 None이에요 (2026-12-04 카티 결정).
    조건 목록의 ai_ban 칸과, 가이드 글을 같이 받았으면 그 글로 다시 판단한 것(packages/extractor/extract.py의 ai_ban. AI가 뽑은 항목도 봐요) 가운데
    하나라도 금지면 금지예요. 칸도 없고 가이드 글도 없으면 알 수 없어요: 옛 저장 캠페인도 가이드 글을 같이 보내야 같은 판단을 받아요.
    받은 가이드 글은 이 판단에만 써요. AI로 보내지 않고, 저장하거나 기록하지 않아요."""
    field = conditions.get("ai_ban") if isinstance(conditions.get("ai_ban"), dict) else None
    again = (ai_extract.ai_ban(guide_text, conditions["conditions"])
             if AI_READY and isinstance(guide_text, str) and guide_text.strip() else None)
    return next((b for b in (field, again) if b and b.get("banned") is True), field or again)


def require_ai_allowed(conditions: dict, req: dict, route: str) -> str | None:
    """AI 초안·추천 제목을 만들기 전에: 금지인데 경고를 확인하지 않았으면 422(금지로 본 까닭 ai_ban도 같이), 알 수 없으면 422.
    2026-12-04 밤 카티 결정: 금지여도 블로거가 화면의 경고를 보고 "알겠습니다"를 눌렀으면(ban_ack) 만들어요. 알 수 없을 때는 눌렀어도 만들지 않아요.
    가이드 글과 확인 칸은 요청에서 빼요 (AI 쪽으로 넘기지 않고, 저장하거나 기록하지 않아요).
    뺀 가이드 글과, 금지 캠페인을 확인하고 만드는지(참·거짓)를 돌려줘요. 가이드 글은 가이드가 제목을 정했는지 보는 데만 써요 (2026-12-10, 독자 엔진과 같은 답).
    금지 여부는 초안 결과의 ai_banned로 화면에 넘겨요: 화면이 "AI로 만든 초안이에요" 줄을 경고로 바꿔요 (2026-12-11 카티 결정)."""
    guide_text = req.pop("guide_text", None)
    ack = req.pop("ban_ack", None) is True
    if len(guide_text or "") > MAX_GUIDE:
        raise Problem(413, f"가이드가 너무 길어요. {MAX_GUIDE:,}자까지 돼요.")
    ban = judged_ban(conditions, guide_text)
    if ban is None or (ban["banned"] and not ack):
        log_event("refused", code="AI_BAN_UNKNOWN" if ban is None else "AI_BANNED", **({} if route == "draft" else {"route": route}))
        raise Problem(422, AI_BAN_UNKNOWN) if ban is None else Problem(422, AI_BANNED, {"ai_ban": ban})
    return guide_text, ban["banned"] is True


def checked(route: str, conditions: dict, req: dict) -> dict:
    """정적 분석(엔진)을 돌리고 시간과 개수를 기록해요."""
    started = time.perf_counter()
    ban = judged_ban(conditions, req.get("guide_text"))        # 원칙 점검 p7이 읽는 칸: 가이드 글을 같이 받았으면 다시 판단해요
    if ban is not None:
        conditions = {**conditions, "ai_ban": ban}
    result = engine.check(conditions, req)
    log_event("check", route=route, check_ms=ms(started), **condition_counts(conditions["conditions"]),
              **result["summary"], tips=len(result["tips"]))          # 팁은 개수만 남겨요
    return result


@app.get("/api/health")
def health():
    # 독자 엔진이 켜져 있을 때만 PromReader 이름표를 같이 줘요 (2026-12-06). 꺼져 있으면 답이 전과 바이트까지 같아요
    got = with_reader({"ok": True})
    names = reader_names() if got.get("reader") else None
    return {**got, "promreader": names} if names else got


@app.post("/api/extract")
@quiet
async def api_extract(request: Request):
    me = await key_of(request)
    data = await body(request)
    guide = data.get("guide")
    if not isinstance(guide, str) or not guide.strip():
        raise Problem(422, "가이드 글이 비어 있어요.")
    if len(guide) > MAX_GUIDE:                       # 길이 한도는 AI를 부르기 전에 확인해요
        raise Problem(413, f"가이드가 너무 길어요. {MAX_GUIDE:,}자까지 돼요.")
    if recorded.active(AI_READY):
        return recorded_extract(request, guide, me)
    no = ai_client.refuse(guide, AI_MAX_GUIDE)
    if no:
        log_event("ai_skipped", what="guide", code=no[0])
        raise Problem(413 if no[0] == ai_client.TOO_LONG else 422, f"가이드를 확인할 수 없어요. {no[1]}.")
    # form: 화면의 "바꾸기"로 고른 가이드 형식. 없으면 코드가 가이드 문장으로 알아봐요
    form = data.get("form") if data.get("form") in (*ai_extract.FORM_READERS, ai_extract.GENERAL) else None
    if data.get("ai") is False:
        # 나눠 보여 주기 1단계: AI 없이 코드가 고정 칸에서 읽은 조건만 바로 돌려줘요 (AI를 부르지 않아서 점검 한도로 세요)
        if not allow("check", request, me):
            log_event("limited", route="rules")
            raise Problem(429, "너무 자주 점검했어요. 잠시 뒤에 다시 해 주세요.")
        started = time.perf_counter()
        doc, dropped = ai_extract.build(guide, {"campaign_type": None, "conditions": []}, form=form)
        log_event("rules", rules_ms=ms(started), **condition_counts(doc["conditions"]))
        require_shape("conditions", doc, "조건 목록")
        return with_reader({"conditions": doc, "dropped": dropped, "form": shown_form(form, guide)})
    if not allow("extract", request, me):
        log_event("limited", route="extract")
        raise Problem(429, "가이드를 너무 자주 읽었어요. 10분쯤 뒤에 다시 해 주세요.")
    started = time.perf_counter()
    try:
        # 캐시 폴더 없이 불러요. 그래서 가이드 글이 파일에 남지 않아요.
        doc, dropped = await _in_thread(lambda: ai_extract.extract(guide, form=form))
    except ai_extract.ExtractError as why:
        log_event("ai_error", route="extract", code=why.code or "ExtractError", ai_ms=ms(started))
        if why.code == ai_client.AI_NO_KEY:
            raise Problem(503, AI_OFF) from None
        raise Problem(502, "가이드를 읽지 못했어요. 잠시 뒤에 다시 해 주세요.") from None
    # 숫자와 정해진 코드만 남겨요 (비용과, 조건을 왜 버렸는지 보려고). 가이드 글과 AI가 쓴 글은 남기지 않아요.
    log_event("extract", ai_ms=ms(started), **tokens(ai_extract.last_usage), **condition_counts(doc["conditions"]),
              dropped=ai_extract.drop_counts(dropped))
    require_shape("conditions", doc, "조건 목록")
    # form: 가이드 형식 코드(extract.FORM_MARKS의 키, 모르면 null). 화면이 "○○ 가이드로 읽었어요"처럼 보여 줘요
    return with_reader({"conditions": doc, "dropped": dropped, "form": shown_form(form, guide)})


def recorded_extract(request: Request, guide: str, me: dict | None) -> dict:
    """저장된 응답 모드: 예시 가이드의 조건 목록을 그대로 돌려줘요. AI를 부르지 않아서 점검 한도로 세요."""
    if not allow("check", request, me):
        log_event("limited", route="recorded")
        raise Problem(429, "너무 자주 점검했어요. 잠시 뒤에 다시 해 주세요.")
    doc = recorded.conditions(guide)
    if doc is None:
        log_event("refused", code="RECORDED_UNKNOWN_GUIDE")
        raise Problem(422, recorded.UNKNOWN)
    log_event("rules", mode="recorded", **condition_counts(doc["conditions"]))
    require_shape("conditions", doc, "조건 목록")
    return {"conditions": doc, "dropped": [], "form": doc.get("platform")}


def shown_form(form: str | None, guide: str) -> str | None:
    """화면에 적을 가이드 형식: 고른 형식, 없으면 알아본 형식. 일반 가이드는 None이에요."""
    if form == ai_extract.GENERAL:
        return None
    return form or ai_extract.detect_form(guide)


@app.post("/api/check")
@quiet
async def api_check(request: Request):
    me = await key_of(request)
    data = await body(request)
    if not allow("check", request, me):
        log_event("limited", route="check")
        raise Problem(429, "너무 자주 점검했어요. 조금 뒤에 다시 해 주세요.")
    conditions, req = data.get("conditions"), data.get("request")
    require_shape("conditions", conditions, "조건 목록")
    require_shape("check-request", req, "점검 요청")
    require_lengths(req)
    require_small(conditions)
    require_one_post(req)
    result = with_reader(checked("check", conditions, req))     # 스위치 표시 (#162): 보관함에서 다시 연 캠페인은 가이드를 다시 읽지 않아요
    require_shape("check-result", result, "점검 결과")
    return result


@app.post("/api/judge")
@quiet
async def api_judge(request: Request):
    """정성 조건(셀 수 없는 조건)만 AI로 판단해 점검 결과를 채워요. 정적 결과는 /api/check로 먼저 보여 줘요.

    AI가 실패하면 502와 "AI 확인은 잠시 뒤 다시 해 주세요"를 돌려줘요. 화면은 정적 결과를 그대로 둬요.
    """
    me = await key_of(request)
    data = await body(request)
    if not allow("check", request, me):      # 정적 분석도 서버 일이라 /api/check와 같은 한도를 먼저 세요
        log_event("limited", route="judge")
        raise Problem(429, "너무 자주 점검했어요. 조금 뒤에 다시 해 주세요.")
    conditions, req = data.get("conditions"), data.get("request")
    require_shape("conditions", conditions, "조건 목록")
    require_shape("check-request", req, "점검 요청")
    require_lengths(req)
    require_small(conditions)
    require_one_post(req)
    result = checked("judge", conditions, req)
    if recorded.active(AI_READY):
        return result                                   # 저장된 응답 모드: AI 없이 코드로 센 결과만
    if not ai_judge.qualitative(conditions):
        return result                                   # AI에게 물을 조건이 없으면 부르지 않아요
    no = ai_client.refuse(req["draft_text"], AI_MAX_DRAFT)
    if not no and ai_client.looks_like_guide(req["draft_text"], [c["guide_quote"]["text"] for c in conditions["conditions"]]):
        no = (ai_client.SAME_AS_GUIDE, "내 글 칸에 가이드를 넣은 것 같아요")
    if no:
        log_event("ai_skipped", what="draft", code=no[0])
        raise Problem(422, f"AI 확인을 하지 않았어요. {no[1]}.")
    if not allow("judge", request, me):
        log_event("limited", route="judge_ai")
        raise Problem(429, f"너무 자주 불렀어요. {JUDGE_RETRY}.")
    started = time.perf_counter()
    try:
        judged, info = await _in_thread(ai_judge.judge, conditions, req["draft_text"])
    except ai_client.AIError as why:
        log_event("ai_error", route="judge", code=why.code, ai_ms=ms(started))
        raise Problem(503 if why.code == ai_client.AI_NO_KEY else 502, f"{JUDGE_RETRY}.") from None
    # AI가 어느 쪽으로 봤는지는 숫자로만 남겨요 (화면에는 모두 직접 볼 것으로 나가요)
    log_event("judge", ai_ms=ms(started), **tokens(info.get("usage")), asked=info["asked"], judged=len(judged),
              unsupported=info["unsupported"], scope=info["scope"],
              lean_kept=sum(r["status"] == "kept" for r in judged), lean_missing=sum(r["status"] == "missing" for r in judged))
    by_id = {r["condition_id"]: as_reference(r) for r in judged}
    result["results"] = [by_id.get(r["condition_id"], r) for r in result["results"]]
    result["summary"] = engine.summarize(conditions["conditions"], result["results"])
    require_shape("check-result", result, "점검 결과")
    return result


def as_reference(item: dict) -> dict:
    """글 AI가 낸 결과 하나를 화면에 나갈 모양으로: 상태는 늘 hold, 설명은 "AI 참고: 지킨 것 같아요. (이유). 글을 보고 직접 확인해 주세요"."""
    lean = AI_LEANS.get(item["status"])
    if not lean:
        return item                                     # AI도 알 수 없다고 한 것, 근거 문장을 글에서 못 찾은 것은 그대로예요
    reason = item["note"].removeprefix(ai_judge.AI_NOTE).lstrip(": ").rstrip(". ")
    note = ". ".join(part for part in (f"{ai_judge.AI_NOTE}: {lean}", reason, LOOK_YOURSELF) if part)
    return {**item, "status": "hold", "note": note}


def require_lengths(req: dict) -> None:
    """점검 요청의 글 길이: 내 글과, 같이 보낸 가이드 글(없어도 돼요. 가이드 문장을 그대로 옮긴 곳을 찾고 생성형 AI 금지를 다시 판단하는 데만 써요)."""
    if len(req["draft_text"]) > MAX_DRAFT:
        raise Problem(413, f"글이 너무 길어요. {MAX_DRAFT:,}자까지 돼요.")
    if len(req.get("guide_text") or "") > MAX_GUIDE:
        raise Problem(413, f"가이드가 너무 길어요. {MAX_GUIDE:,}자까지 돼요.")


def photo_refused(stage, count, code: str, status: int, message: str = PHOTO_FAILED) -> Problem:
    """사진 확인을 하지 않는 이유를 코드로만 남겨요 (사진 수, 오류 종류). 받은 것은 적지 않아요."""
    log_event("photos_error", stage=stage if isinstance(stage, str) else None, pictures=count, code=code)
    return Problem(status, f"{message}.")


def require_pictures(stage: str, pictures: list) -> None:
    """번호가 겹치지 않는지, 사진마다 JPEG이고 정한 크기 안인지 봐요. AI를 부르기 전에 확인해요."""
    if len({p["n"] for p in pictures}) != len(pictures) or (stage == "read" and len(pictures) > MAX_READ_PICTURES):
        raise photo_refused(stage, len(pictures), "BAD_PICTURES", 422)
    for p in pictures:
        try:
            data = base64.b64decode(p["image"], validate=True)
        except (binascii.Error, ValueError):
            raise photo_refused(stage, len(pictures), "BAD_IMAGE", 422) from None
        if not data.startswith(b"\xff\xd8\xff"):
            raise photo_refused(stage, len(pictures), "BAD_IMAGE", 422)
        if len(data) > MAX_PHOTO_BYTES[stage]:
            raise photo_refused(stage, len(pictures), "IMAGE_TOO_BIG", 413)


@app.post("/api/draft")
@quiet
async def api_draft(request: Request):
    """AI 말투 초안. 가이드 항목 + 초안 요청(draft-request 0.5) → 초안 결과(draft-result 0.5).

    - 만들기와 고치기는 따로 불러요 (요청에 fix와 previous가 있으면 고치기). 한 요청에 AI는 한 번이에요 (거절하면 작은 모델로 한 번 더).
    - 메모로 다듬기 (2026-12-06 카티 결정): fix 없이 previous와 memo가 오면 지난 초안의 예시 문장을 메모의 경험으로 바꿔요. 한도는 만들기와 같이 써요.
    - 가이드가 생성형 AI를 막으면 만들지 않아요 (judged_ban). 화면도 버튼을 꺼 두지만 서버가 가이드 글로 다시 판단해서 막아요.
    - 받은 말투 카드·메모와 만든 초안은 저장하지 않아요. 메모는 없어도 돼요 (2026-12-02 저녁). 기록에는 메모 글자 수만 남겨요. 기록에는 숫자와 모델 이름만 남겨요.
    - 만든 초안은 코드로 점검해서(엔진) "가이드 항목 N개 중 M개 반영"에 쓸 숫자를 붙여요.
    - 로그인이 없어요. 사용량은 IP 한도(10분)와 서버 전체 한도(하루)로만 막아요. 시험 기간에는 열쇠도 봐요.
    """
    me = await key_of(request)
    data = await body(request)
    conditions, req = data.get("conditions"), data.get("request")
    require_shape("conditions", conditions, "조건 목록")
    require_shape("draft-request", req, "초안 요청")
    require_small(conditions)
    previous = req.get("previous") or {}
    sent = (len(previous.get("title") or "") + sum(len(p.get("text") or "") for b in previous.get("blocks") or [] for p in b.get("parts") or [])
            + sum(len(f["label"]) + len(f["note"]) for f in req.get("fix") or []))
    if sent > DRAFT_MAX_PREVIOUS:                                    # 지난 초안도 AI로 가는 글이라 한도를 둬요
        raise Problem(413, "고칠 초안이 너무 길어요.")
    guide_text, banned = require_ai_allowed(conditions, req, "draft")
    if recorded.active(AI_READY):
        raise Problem(503, "지금은 AI 초안을 만들 수 없어요.")       # 저장된 응답 모드에는 AI가 없어요
    growing = bool(req.get("grow") and req.get("previous"))                    # "더 길게 쓰기" (2026-12-11): 지난 초안에 새 문단만 더해요
    fixing = bool(not growing and req.get("fix") and req.get("previous"))
    rewriting = bool(not growing and not fixing and req.get("previous") and (req.get("memo") or "").strip())      # 메모로 다듬기
    size = req.get("size")                                                      # 가이드에 글자 수가 없을 때만 쓰는 고른 길이 (2026-12-11)
    if not allow("draft", request, me):
        log_event("limited", route="draft")
        raise Problem(429, f"초안을 너무 자주 만들었어요. {DRAFT_RETRY}.")
    started = time.perf_counter()
    try:
        if growing:
            # 지난 초안의 문장·제목·표시는 그대로 두고, 목표 글자 수까지 모자란 만큼 새 문단만 마무리 문단 앞에 넣어요 (packages/draft grow)
            sent = ai_draft.count({"version": ai_draft.VERSION, "title": previous["title"], "blocks": previous["blocks"]})
            made = await _in_thread(ai_draft.grow, conditions, req.get("style_card"), sent, req.get("memo"), req.get("product_name"), guide_text, size,
                                    req.get("reader") if reader_on() else None)
            made["model"] = made.get("model") or ai_draft.last_model or ai_draft.model_name(None)
        else:
            made = await _in_thread(ai_draft.make, conditions, req.get("style_card"),
                                    req.get("fix") if fixing else None, req.get("previous") if fixing or rewriting else None, None, req.get("memo"),
                                    req.get("product_name"),         # 블로거가 확인한 제품 이름 (#142). 기록에 남기지 않아요
                                    req.get("reader") if reader_on() else None,      # 받은 글 방향 추천 (#155). 스위치가 꺼져 있으면 보내지 않아요. 기록에 남기지 않아요
                                    guide_text=guide_text,           # 제목을 정했는지 보고 가게 정보 줄만 AI로 보내요 (가이드 글 전체는 보내지 않아요. 2026-12-11)
                                    chosen=size)
    except ai_client.AIError as why:
        log_event("ai_error", route="draft", code=why.code, ai_ms=ms(started))
        if why.code == ai_draft.MEMO_SHRUNK:              # 다듬은 초안의 문단·사진 자리나 키워드, 글자 수가 줄었어요. 화면은 지난 초안을 그대로 둬요 (2026-12-06)
            raise Problem(502, "다듬은 초안에서 문단·키워드·글자 수가 줄어서 쓰지 않았어요. 다시 눌러 주세요.") from None
        raise Problem(503 if why.code == ai_client.AI_NO_KEY else 502, f"{DRAFT_RETRY}.") from None
    # 초안도 "가이드 문장을 그대로 옮긴 곳"(p8)으로 점검해요. 가이드 글 전체는 받지 않아서, 항목에 딸린 가이드 문장으로 봐요 (AI로 더 보내는 것은 없어요)
    # 가이드의 이름 자리("제목에 매장명")는 블로거가 확인한 제품 이름으로 봐요. 이름이 없으면 직접 확인이에요 (2026-12-11 카티 결정)
    result = engine.check(ai_draft.named(conditions, req.get("product_name")), ai_draft.to_request(made, conditions=conditions), title_guide=guide_text)
    made["progress"] = ai_draft.progress(made, result, conditions)
    made["fix"] = [] if fixing or growing else ai_draft.fixable(result, made, conditions, req.get("memo"), req.get("style_card"), product=req.get("product_name"), guide_text=guide_text)       # 고치기는 한 번만 해요. 키워드를 정한 횟수보다 많이 쓴 것도 넣어요
    made["left"] = ai_draft.left(result, made, conditions, req.get("memo"), req.get("style_card"), product=req.get("product_name"), guide_text=guide_text)        # 점검기로 본 결과를 초안과 같이 보여 줘요 (잘 지킨 것은 개수로만)
    made["advice"] = ai_draft.advice(result)       # 조언 카드 (업계 조언. 판정이 아니에요. 2026-12-02 밤)
    made["ai_banned"] = banned                     # 금지 캠페인에서 경고를 확인하고 만든 초안인지 (0.7. 금지가 아니면 false)
    cost = ai_client.cost_krw(ai_draft.last_usage, ai_draft.last_model or "")
    # 비용은 초안을 만든 모델의 값으로 다시 계산해요 (tokens()는 조건 뽑기 모델의 값으로 계산해요)
    log_event("draft", ai_ms=ms(started), **{**tokens(ai_draft.last_usage), "cost_krw": cost}, model=made["model"], fixing=fixing, rewriting=rewriting, growing=growing,
              blocks=len(made["blocks"]), examples=made["examples"], memo_chars=len(req.get("memo") or ""),      # 메모는 글자 수만 (글은 남기지 않아요)
              items=made["progress"]["items"], kept=made["progress"]["kept"], fix=len(made["fix"]), left=len(made["left"]))
    require_shape("draft-result", made, "초안 결과")
    return made


@app.post("/api/title")
@quiet
async def api_title(request: Request):
    """점검 결과의 "추천 제목 받기" (2026-12-02 밤). 가이드 항목 + 제목 요청(title-request 0.1) → 제목 결과(title-result 0.2).

    - 블로거가 누를 때만 불러요. AI는 한 번이에요 (거절하면 작은 모델로 한 번 더). 초안과 같은 IP 한도·하루 한도를 같이 써요.
    - 가이드가 생성형 AI를 막으면 만들지 않아요 (judged_ban. 화면도 단추를 꺼요).
    - 받은 글과 만든 제목은 저장하지 않아요. 기록에는 숫자와 모델 이름, 제목을 줬는지만 남겨요.
    """
    me = await key_of(request)
    data = await body(request)
    conditions, req = data.get("conditions"), data.get("request")
    require_shape("conditions", conditions, "조건 목록")
    require_shape("title-request", req, "제목 요청")
    require_small(conditions)
    guide_text, _ = require_ai_allowed(conditions, req, "title")
    if recorded.active(AI_READY):
        raise Problem(503, "지금은 AI 제목을 만들 수 없어요.")
    if not allow("draft", request, me):
        log_event("limited", route="title")
        raise Problem(429, f"제목을 너무 자주 받았어요. {DRAFT_RETRY}.")
    started = time.perf_counter()
    try:
        # 받은 글 방향 추천 (#162): 스위치가 꺼져 있으면 AI로 보내지 않아요. 기록에 남기지 않아요
        made = await _in_thread(ai_draft.suggest_title, conditions, req if reader_on() else {k: v for k, v in req.items() if k != "reader"},
                                guide_text=guide_text)
    except ai_client.AIError as why:
        log_event("ai_error", route="title", code=why.code, ai_ms=ms(started))
        raise Problem(503 if why.code == ai_client.AI_NO_KEY else 502, f"{DRAFT_RETRY}.") from None
    cost = ai_client.cost_krw(ai_draft.last_usage, ai_draft.last_model or "")
    log_event("title", ai_ms=ms(started), **{**tokens(ai_draft.last_usage), "cost_krw": cost}, model=made["model"],
              text_chars=len(req.get("text") or ""), given=made["title"] is not None, why=made.get("why"))
    made.pop("why", None)
    require_shape("title-result", made, "제목 결과")
    return made


@app.post("/api/title-check")
@quiet
async def api_title_check(request: Request):
    """제목 다시 점검 (2026-12-06 밤 카티 결정). 가이드 항목 + 제목 다시 점검 요청(title-check-request 0.1) → 결과(title-check-result 0.1).

    - 블로거가 추천 제목의 둘째·셋째를 고르거나 제목을 직접 고쳤을 때, 그 제목 하나만 코드로 다시 봐요: 메인 키워드, 막는 말, 가이드의 금지어.
    - AI를 부르지 않아요. 받은 제목과 가이드 글은 저장하지 않고, 기록에는 걸린 개수만 남겨요. 점검과 같은 한도를 써요.
    """
    me = await key_of(request)
    data = await body(request)
    if not allow("check", request, me):
        log_event("limited", route="title_check")
        raise Problem(429, "너무 자주 점검했어요. 조금 뒤에 다시 해 주세요.")
    conditions, req = data.get("conditions"), data.get("request")
    require_shape("conditions", conditions, "조건 목록")
    require_shape("title-check-request", req, "제목 점검 요청")
    require_small(conditions)
    out = {"version": "0.1", "items": click_checks.recheck(req["title"], ai_reader.Ctx(conditions, req))}
    log_event("title_check", items=len(out["items"]))
    require_shape("title-check-result", out, "제목 점검 결과")
    return out


@app.post("/api/reader")
@quiet
async def api_reader(request: Request):
    """독자 엔진 (2026-12-04, PromReader 2026-12-05). 가이드 항목 + 독자 엔진 요청(reader-request 0.1) → 독자 엔진 결과(reader-result 0.2).

    - 스위치(PROMPATCH_READER)를 0으로 끄면 없는 주소처럼 404예요. 기본은 켜짐이에요.
    - AI는 한 번이에요. 코드 검사에 걸리면 까닭을 붙여 한 번만 더 불러요. 생성형 AI 금지 캠페인은 추천 제목과 같은 규칙이에요(경고 확인).
    - 받은 가이드와 결과는 저장하지 않아요. 기록에는 숫자와 모델 이름, 등급, 다시 불렀는지만 남겨요.
    """
    if not reader_on():
        raise Problem(404, "없는 주소예요.")
    me = await key_of(request)
    data = await body(request)
    conditions, req = data.get("conditions"), data.get("request")
    require_shape("conditions", conditions, "조건 목록")
    require_shape("reader-request", req, "독자 엔진 요청")
    require_small(conditions)
    guide_text = req["guide_text"]
    if len(guide_text) > AI_MAX_GUIDE:
        raise Problem(413, f"가이드가 너무 길어요. {AI_MAX_GUIDE:,}자까지 돼요.")
    require_ai_allowed(conditions, req, "reader")             # 가이드 글과 확인 칸을 요청에서 빼요
    if recorded.active(AI_READY):
        raise Problem(503, "지금은 독자 추천을 받을 수 없어요.")
    redo, again = req.pop("redo", None), again_job(req.pop("again", None), me)
    if redo and again:
        raise Problem(422, "보낸 내용을 읽지 못했어요.")
    if not allow("reader", request, me):
        log_event("limited", route="reader")
        raise Problem(429, f"독자 추천을 너무 자주 받았어요. {READER_RETRY}.")
    job = redo_job(redo, me)
    started = time.perf_counter()
    try:
        if job:
            made = await _in_thread(ai_reader.redo, conditions, {**req, "guide_text": guide_text}, job["keep"], job["stage"], job["reason"])
        elif again:
            made = await _in_thread(ai_reader.again, conditions, {**req, "guide_text": guide_text, **again["facts"]}, again["keep"], again["stages"])
        else:
            made = await _in_thread(ai_reader.make, conditions, {**req, "guide_text": guide_text})
    except ai_client.AIError as why:
        log_event("ai_error", route="reader", code=why.code, ai_ms=ms(started))
        raise Problem(503 if why.code == ai_client.AI_NO_KEY else 502, f"{READER_RETRY}.") from None
    cost = ai_client.cost_krw(ai_reader.last_usage, ai_reader.last_model or "")
    log_event("reader", ai_ms=ms(started), **{**tokens(ai_reader.last_usage), "cost_krw": cost}, model=made["model"],
              tries=ai_reader.last_tries, grade=made["hypothesis"]["grade"], failed=made["failed"] is not None,
              guide_chars=len(guide_text), readers=len(made["readers"]), reasons=len(made["reasons"]), **({"redo": job["stage"]} if job else {}),
              **({"again": len(again["stages"]), **{f"{k}_chars": len(v) for k, v in again["facts"].items()}} if again else {}))      # 적은 글은 글자 수만 (2026-12-12)
    require_shape("reader-result", made, "독자 엔진 결과")
    if job and job["n"] is not None:                 # 관리자 열쇠는 세지도 기록하지도 않아요
        with _redo_lock:
            _redos[job["key"]] = _redos.get(job["key"], 0) + 1
        testers.write(job["n"], job["stage"], "regen", job["reason"])
    return made


# 단계 다시 만들기 (2026-12-05, 단계별 확인 시험): 열쇠가 있을 때만. 참가 열쇠는 카드 하나의 단계마다 다섯 번까지, 관리자 열쇠는 제한이 없어요
# ponytail: 횟수는 서버 메모리에만 세요. 서버를 다시 켜면 0부터예요 (시험 기간에는 충분해요). 오래 쓰려면 기록 파일로 세요
_redos: dict[tuple, int] = {}
_redo_lock = threading.Lock()
# 좋아요를 누른 (참가 번호, 단계, 카드): 그 단계는 다시 만들지 않아요 (2026-12-11 카티 결정). 카드 값은 화면이 만든 임의 값이에요 (기록하지 않아요).
# ponytail: 횟수처럼 서버 메모리에만 둬요. 서버를 다시 켜면 비어요
_liked: set[tuple] = set()
CARD = re.compile(r"[0-9a-z]{8,32}")                 # reader-request의 redo.card와 같은 꼴


def again_job(again, me: dict | None) -> dict | None:
    """메모 반영해서 다시 보기 (2026-12-12): 블로거가 준 사실로 읽을 사람과 고를 이유만 다시 받아요. 시험 열쇠가 없어도 되고, 다시 만들기 횟수와 기록에는 들어가지 않아요."""
    if again is None:
        return None
    require_shape("reader-result", again["keep"], "앞 추천")
    if again["keep"]["version"] != ai_reader.VERSION:
        raise Problem(422, "예전 추천이에요. 추천을 새로 받아 주세요.")
    facts = {k: again[k] for k in ("said", "memo", "post") if k in again}
    if not any(ai_reader.usp_own.lines(v) for v in facts.values()):      # 대가를 부정하는 줄, 예시 문장, 빈칸뿐이에요
        raise Problem(422, "추천에 쓸 수 있는 내용이 없어요. 다른 말로 적어 주세요.")
    n = me["n"] if me and me["role"] == "tester" else None
    with _redo_lock:
        if me and any((n, s, again.get("card")) in _liked for s in again["stages"]):
            raise Problem(409, "좋아요를 누른 단계는 다시 만들 수 없어요.")
    return {"keep": again["keep"], "stages": again["stages"], "facts": facts}


def redo_job(redo, me: dict | None) -> dict | None:
    if redo is None:
        return None
    if me is None:
        raise Problem(403, "단계별 확인 시험 기간에만 다시 만들 수 있어요.")
    n = me["n"] if me["role"] == "tester" else None
    if redo["stage"] not in ai_reader.STAGES:
        raise Problem(422, "이 단계는 다시 만들 수 없어요.")
    # 표에 있는 까닭 코드면 단계에 안 맞아도 받아요 (2026-12-11: 배포 직전에 열어 둔 옛 화면이 첫 화면에 plain을 보내도 막지 않게). 모르는 코드만 422
    if redo["reason"] not in testers.REASONS:
        raise Problem(422, "모르는 까닭이에요.")
    require_shape("reader-result", redo["keep"], "앞 추천")
    if redo["keep"]["version"] != ai_reader.VERSION:
        raise Problem(422, "예전 추천이에요. 추천을 새로 받아 주세요.")
    key = (n, redo["stage"], redo["card"])
    with _redo_lock:
        if key in _liked:
            raise Problem(409, "좋아요를 누른 단계는 다시 만들 수 없어요.")
        if n is not None and _redos.get(key, 0) >= ai_reader.REDO_MAX:
            raise Problem(429, f"이 단계는 {ai_reader.REDO_MAX}번까지 다시 만들 수 있어요.")
    return {"n": n, "key": key, "stage": redo["stage"], "reason": redo["reason"], "keep": redo["keep"]}


@app.post("/api/key")
@quiet
async def api_key(request: Request):
    """화면이 처음에 불러요: 시험 기간인지, 넣은 열쇠가 맞는지. 맞으면 종류만 알려 줘요 (번호는 알려 주지 않아요)."""
    me = await key_of(request)
    return {"need": False} if me is None else {"need": True, "role": me["role"]}


@app.post("/api/reader-step")
@quiet
async def api_reader_step(request: Request):
    """단계별 확인 시험의 기록: 동의(join)와 좋아요(like). 참가 번호·단계·한 일만 남겨요. 글·열쇠·IP는 남기지 않아요.
    관리자 열쇠는 받기만 하고 남기지 않아요 ({"saved": false})."""
    me = await key_of(request)
    data = await body(request)
    if set(data) - {"action", "stage", "card"} or data.get("action") not in ("join", "like") \
            or (data["action"] == "like") != (data.get("stage") in testers.STAGES) or (data["action"] == "join" and ("stage" in data or "card" in data)) \
            or ("card" in data and not (isinstance(data["card"], str) and CARD.fullmatch(data["card"]))):
        raise Problem(422, "보낸 내용을 읽지 못했어요.")
    if me is None:
        raise Problem(403, "단계별 확인 시험 기간이 아니에요.")
    if data["action"] == "like" and "card" in data:            # 같은 카드의 이 단계는 이제 다시 만들지 않아요 (redo_job이 봐요)
        with _redo_lock:
            _liked.add((me["n"] if me["role"] == "tester" else None, data["stage"], data["card"]))
    if me["role"] == "admin":
        return {"saved": False}
    if not limiters["feedback"].allow(client_ip(request)):
        raise Problem(429, "너무 자주 보냈어요. 조금 뒤에 다시 해 주세요.")
    if not testers.write(me["n"], data.get("stage"), data["action"]):
        log_event("error", kind="STEPS_FULL", path="/api/reader-step")
        raise Problem(503, "지금은 받을 수 없어요. 나중에 다시 해 주세요.")
    return {"saved": True}


@app.post("/api/event")
@quiet
async def api_event(request: Request):
    """화면에서 일어난 일을 개수로만 세요 (이름 하나). 글, 이메일, 누구인지는 받지 않아요.
    정해진 이름만 받아요: 뼈대·초안을 만든 수와 복사한 수."""
    data = await body(request)
    name = data.get("name")
    if name not in UI_EVENTS or set(data) - {"name"}:
        raise Problem(422, "보낸 내용을 읽지 못했어요.")
    if not limiters["event"].allow(client_ip(request)):
        raise Problem(429, "너무 자주 보냈어요.")
    log_event("ui", what=name)
    return {"ok": True}


@app.post(PHOTO_PATH)
@quiet
async def api_photos(request: Request):
    """사진 확인 (2026-12-01): 확장이 찍어 보낸 사진을 AI로 보고, 점검 결과에 덧붙일 조각을 돌려줘요.

    블로거가 "AI로 확인하기"를 켠 점검에서만 와요. 다른 주소(/api/check, /api/judge)의 결과는 바꾸지 않아요.
    받은 사진과 AI가 읽은 글자는 저장하지도 기록하지도 않아요. 기록은 사진 수, 오류 종류, 토큰 수, 걸린 시간뿐이에요.
    실패하면 "사진은 확인하지 못했어요"만 돌려줘요. 화면은 코드로 센 결과를 그대로 둬요.
    """
    me = await key_of(request)
    data = await body(request, MAX_PHOTO_BODY)
    if not allow("check", request, me):
        raise photo_refused(data.get("stage"), None, "LIMITED", 429)
    require_shape("photo-request", data, "사진 확인 요청")
    stage, pictures = data["stage"], data["pictures"]
    count = len(pictures)
    require_pictures(stage, pictures)
    conditions, req = data.get("conditions"), data.get("request")
    if stage != "find":
        require_shape("conditions", conditions, "조건 목록")
        require_shape("check-request", req, "점검 요청")
        require_lengths(req)
        require_small(conditions)
    if recorded.active(AI_READY):
        raise photo_refused(stage, count, "RECORDED", 503)          # 저장된 응답 모드에는 사진 확인이 없어요
    asked = ai_photos.subjects(conditions) if stage == "show" else []
    out = {"version": engine.VERSION, "stage": stage, "flagged": [], "principles": [], "results": [], "tips": []}
    if stage == "show" and not asked:
        return out                                                  # 물을 사진 내용 항목이 없으면 AI를 부르지 않아요
    if not allow("photos", request, me):
        raise photo_refused(stage, count, "LIMITED", 429)
    started = time.perf_counter()
    try:
        if stage == "find":
            found, info = await _in_thread(ai_photos.find, pictures)
            out["flagged"], out["tips"] = photos.flagged(found, pictures, MAX_READ_PICTURES), photos.tips(found)
        elif stage == "read":
            readings, info = await _in_thread(ai_photos.read, pictures)
            out["principles"], out["results"] = photos.disclosure_patch(conditions, req, pictures, readings)
        else:
            found, info = await _in_thread(ai_photos.show, pictures, conditions)
            out["results"] = photos.subject_patch(asked, found)
    except ai_client.AIError as why:
        log_event("photos_error", stage=stage, pictures=count, code=why.code, ai_ms=ms(started))
        raise Problem(503 if why.code == ai_client.AI_NO_KEY else 502, f"{PHOTO_FAILED}.") from None
    usage = info.get("usage") or {}
    log_event("photos", stage=stage, pictures=count, ai_ms=ms(started),
              input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"))
    require_shape("photo-result", out, "사진 확인 결과")
    return out


@app.post("/api/timing")
@quiet
async def api_timing(request: Request):
    """화면이 잰 시간(숫자만): 점검하기를 누르고 첫 결과(코드가 읽은 결과)까지, 전체 결과(가이드의 나머지까지)까지.
    가이드·원고 글은 받지 않아요. 숫자가 아니면 받지 않아요."""
    data = await body(request)
    def millis(key):
        v = data.get(key)
        if v is None and key == "full_ms":
            return None
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 600_000:
            raise Problem(422, "보낸 내용을 읽지 못했어요.")
        return v
    first, full = millis("first_ms"), millis("full_ms")
    if data.get("ai") not in ("done", "failed"):
        raise Problem(422, "보낸 내용을 읽지 못했어요.")
    if not limiters["timing"].allow(client_ip(request)):
        raise Problem(429, "너무 자주 보냈어요.")
    log_event("timing", first_ms=first, full_ms=full, ai=data["ai"])
    return {"ok": True}


@app.post("/api/feedback")
@quiet
async def api_feedback(request: Request):
    """동의한 경우에만, 조건 이름과 판정만 저장해요. 원고 글과 note는 받지도 저장하지도 않아요."""
    data = await body(request)
    if data.get("consent") is not True:
        raise Problem(422, "동의가 있어야 보낼 수 있어요.")
    if data.get("kind") not in ("condition", "principle") or data.get("status") not in ("kept", "missing", "hold"):
        raise Problem(422, "보낸 내용을 읽지 못했어요.")
    if not limiters["feedback"].allow(client_ip(request)):
        raise Problem(429, "너무 자주 보냈어요. 조금 뒤에 다시 해 주세요.")
    if FEEDBACK_FILE.exists() and FEEDBACK_FILE.stat().st_size > MAX_FEEDBACK_BYTES:
        log_event("error", kind="FEEDBACK_FULL", path="/api/feedback")
        raise Problem(503, "지금은 받을 수 없어요. 나중에 다시 해 주세요.")
    record = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "kind": data["kind"],
        "id": str(data.get("id", ""))[:20],
        "type": str(data.get("type", ""))[:30],
        "label": str(data.get("label", ""))[:120],
        "status": data["status"],
    }
    FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
    drop_old_feedback()
    with FEEDBACK_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"saved": True}


def drop_old_feedback(now: float | None = None) -> None:
    """6개월이 지난 기록을 지워요. 새 기록을 쓸 때마다 한 번 봐요."""
    if not FEEDBACK_FILE.exists():
        return
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((time.time() if now is None else now) - FEEDBACK_KEEP_DAYS * 86400))
    lines = FEEDBACK_FILE.read_text(encoding="utf-8").splitlines()
    def recent(line: str) -> bool:
        try:
            return str(json.loads(line).get("at", "")) >= cutoff
        except ValueError:
            return False                      # 읽을 수 없는 줄은 지워요
    kept = [line for line in lines if recent(line)]
    if len(kept) != len(lines):
        FEEDBACK_FILE.write_text("".join(line + "\n" for line in kept), encoding="utf-8")


_zips: dict[str, bytes] = {}          # 서버 주소 → 만들어 둔 확장 zip. 메모리에만 둬요
_zip_lock = threading.Lock()


def public_server(request: Request) -> str:
    """확장이 부를 서버 주소: 환경 변수(PROMPATCH_PUBLIC_URL)가 있으면 그 값, 없으면 요청이 들어온 주소."""
    return os.environ.get(PUBLIC_URL_ENV, "").strip() or f"{request.url.scheme}://{request.url.netloc}"


def extension_zip(server_url: str) -> bytes:
    """그 서버 주소가 들어간 확장 zip. 주소마다 처음 한 번만 만들어요 (손으로 만드는 apps/extension/make.py의 build와 같은 코드).

    - 주소가 https가 아니면(내 PC의 127.0.0.1, localhost는 http도 돼요) ValueError예요. make.py가 정한 규칙 그대로예요.
    - 임시 폴더에서 만들고 지워요. 저장소 폴더에는 아무것도 쓰지 않아요.
    - 기억하는 주소는 MAX_ZIPS개까지. 넘으면 가장 먼저 만든 것부터 버려요 (지어낸 주소로 메모리를 채우지 못하게).
    """
    from apps.extension import make
    base, _ = make.server_parts(server_url)
    with _zip_lock:
        if base not in _zips:
            while len(_zips) >= MAX_ZIPS:
                _zips.pop(next(iter(_zips)))
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                _zips[base] = make.build(base, Path(tmp)).read_bytes()
        return _zips[base]


@app.get("/extension.zip")
def extension_download(request: Request):
    """웹 화면의 "확장 프로그램 받기". 이 서버 주소가 미리 들어간 확장 zip을 내려줘요. 받는 사람의 정보는 받지도 남기지도 않아요."""
    if not EXT_READY:
        raise Problem(404, "없는 주소예요.")
    if not limiters["download"].allow(client_ip(request)):
        log_event("limited", route="extension")
        raise Problem(429, "너무 자주 받았어요. 조금 뒤에 다시 해 주세요.")
    try:
        data = extension_zip(public_server(request))
    except ValueError:                  # 주소가 https가 아니거나 모양이 이상해요. 주소 글자는 기록하지 않아요
        log_event("extension_error", code="BAD_ADDRESS")
        raise Problem(503, EXT_FAILED) from None
    log_event("extension", size=len(data))
    return Response(data, media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="prompatch-extension.zip"'})


@app.get("/{name:path}")
def static(name: str):
    file, kind = STATIC.get(name, (None, None))
    if file is None or not (FE / file).exists():          # 화면 파일이 아직 없는 저장소(FE PR 전)에서도 404로 답해요
        if name.startswith("api/") or not (FE / "404.html").exists():
            return JSONResponse({"error": "없는 주소예요."}, status_code=404)
        return FileResponse(FE / "404.html", media_type="text/html; charset=utf-8", status_code=404)
    return FileResponse(FE / file, media_type=kind)


async def _in_thread(fn, *args, **kw):
    import anyio
    return await anyio.to_thread.run_sync(lambda: fn(*args, **kw))
