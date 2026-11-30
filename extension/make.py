"""크롬 확장을 만들어요: fe/의 화면 파일과 이 폴더의 확장 파일을 한 폴더와 zip으로 모아요.

    python extension/make.py                                  # 내 PC의 서버(http://127.0.0.1:8000)로
    python extension/make.py --server https://점검-서버-주소   # 배포한 서버로. 주소가 바뀌면 이 명령만 다시 돌려요

- 서버 주소는 여기 한 곳(--server)에서만 정해요. 권한(manifest), 요청을 보낼 수 있는 곳(CSP), 화면이 부르는 주소(config.js)에 한꺼번에 들어가요.
- 화면 파일은 fe/에서 그대로 가져와요. 저장소에는 사본을 두지 않아요 (extension/dist/는 .gitignore).
- 무료 체험 횟수 같은 숫자 값은 plan.private.json(저장소에 안 올라가요)에서 읽어 config.js에 넣어요. 없으면 제한 없음. 예시: plan.example.json
- 만든 것: extension/dist/prompatch-extension/ (크롬의 "압축해제된 확장 프로그램을 로드합니다"로 고르는 폴더)와 같은 내용의 zip.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
FE = HERE.parent / "fe"
DIST = HERE / "dist"
NAME = "prompatch-extension"
VERSION = "0.1.0"
DEFAULT_SERVER = "http://127.0.0.1:8000"
NAVER = "https://blog.naver.com/*"                      # 글쓰기 화면. 이 주소 밖의 페이지는 읽을 권한이 없어요
LOCAL = ("127.0.0.1", "localhost")
# fe/에서 그대로 가져오는 파일 (화면과 점검 요청 만들기). mock-data.js(예시 모드)와 selftest.js는 확장에 필요 없어요
SHARED = ("analyze.js", "api.js", "reader.js", "results.js", "calendar.js", "style.js", "draft.js", "store.js", "vault.js", "voice.js", "plan.js",
          "app.js", "account.js", "style.css", "favicon-16.png", "favicon-32.png",
          "fonts/Pretendard-Regular.subset.woff2", "fonts/Pretendard-Bold.subset.woff2", "fonts/OFL-Pretendard.txt")
OWN = ("background.js", "panel.html", "panel.js", "panel.css")
PLAN_FILE = HERE / "plan.private.json"                  # 무료 체험 횟수 같은 숫자 값. 저장소에 안 올라가요 (*.private.*). 예시: plan.example.json


def plan_config(path: Path = PLAN_FILE) -> dict:
    """plan.private.json → config.js의 PROMPATCH_PLAN. 파일이 없거나 값이 비면(null, "") 제한 없음(None)이에요."""
    raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    n = raw.get("free_ai_drafts")
    if n in (None, ""):
        n = None
    elif isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError(f"{path.name}의 free_ai_drafts는 0 이상의 정수이거나 비어 있어야 해요")
    return {"free_ai_drafts": n}


def server_parts(server: str) -> tuple[str, str]:
    """서버 주소 → (화면이 부를 주소, 출처). 주소 끝의 경로(예: API Gateway의 /prod)는 두고, 출처만 권한에 써요."""
    url = urlsplit(server.strip().rstrip("/"))
    if url.scheme not in ("http", "https") or not url.hostname or url.query or url.fragment or url.username or "*" in server:
        raise ValueError("서버 주소는 https://example.com 같은 모양이어야 해요")
    if url.scheme == "http" and url.hostname not in LOCAL:
        raise ValueError("http 주소는 내 PC(127.0.0.1, localhost)만 돼요. 배포한 서버는 https로 적어 주세요")
    origin = f"{url.scheme}://{url.netloc}"
    return origin + url.path.rstrip("/"), origin


def manifest(server: str) -> dict:
    _, origin = server_parts(server)
    return {
        "manifest_version": 3,
        "name": "PromPatch 체험단 글 점검 (시험용)",
        "version": VERSION,
        "description": "네이버 블로그 글쓰기 화면 옆에서, 지금 쓰는 글이 체험단 가이드와 맞는지 점검해요. 경험은 대신 쓰지 않아요.",
        "minimum_chrome_version": "116",
        # 권한은 이 다섯뿐이에요: 옆 패널, 누를 때 읽기, 확장 안 저장(캠페인 보관함), 네이버 블로그, 점검 서버.
        # content_scripts(늘 넣어 두는 코드)는 없어요
        "permissions": ["sidePanel", "scripting", "storage"],
        "host_permissions": [NAVER, origin + "/*"],
        "action": {"default_title": "PromPatch 열기"},
        "side_panel": {"default_path": "panel.html"},
        "background": {"service_worker": "background.js"},
        "icons": {"16": "favicon-16.png", "32": "favicon-32.png"},
        "content_security_policy": {
            "extension_pages": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
                               f"connect-src {origin}; base-uri 'none'; form-action 'none'",
        },
    }


def config_js(server: str, plan: dict | None = None) -> str:
    base, _ = server_parts(server)
    return ("// make.py가 만든 파일이에요. 서버 주소를 바꾸려면 python extension/make.py --server <주소> 를 다시 돌려요.\n"
            f"const PROMPATCH_SERVER = {json.dumps(base)};\n"
            "const MOCK = { scenarios: [] };          // 확장에는 예시 모드가 없어요 (fe/api.js가 이 이름을 찾아요)\n"
            f"const PROMPATCH_PLAN = {json.dumps(plan or {'free_ai_drafts': None})};   // plan.private.json에서 (null이면 제한 없음)\n")


def build(server: str = DEFAULT_SERVER, dist: Path = DIST, plan: dict | None = None) -> Path:
    """dist 아래에 확장 폴더와 zip을 새로 만들고, zip 경로를 돌려줘요. plan을 안 주면 plan.private.json을 읽어요."""
    server_parts(server)                                    # 주소가 이상하면 아무것도 만들기 전에 멈춰요
    plan = plan_config() if plan is None else plan
    out = dist / NAME
    shutil.rmtree(out, ignore_errors=True)
    for name, src in [(n, FE / n) for n in SHARED] + [(n, HERE / n) for n in OWN]:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out / name)
    (out / "manifest.json").write_text(json.dumps(manifest(server), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "config.js").write_text(config_js(server, plan), encoding="utf-8")
    packed = dist / f"{NAME}.zip"
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
        for file in sorted(p for p in out.rglob("*") if p.is_file()):
            z.write(file, f"{NAME}/{file.relative_to(out).as_posix()}")
    return packed


def main() -> int:
    parser = argparse.ArgumentParser(description="크롬 확장 폴더와 zip을 만들어요.")
    parser.add_argument("--server", default=DEFAULT_SERVER, help=f"점검 서버 주소 (기본 {DEFAULT_SERVER})")
    args = parser.parse_args()
    try:
        packed = build(args.server)
    except ValueError as why:
        print(why, file=sys.stderr)
        return 2
    print(f"만들었어요 (서버 {server_parts(args.server)[0]})\n  폴더: {packed.with_suffix('')}\n  zip:  {packed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
