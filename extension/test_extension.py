"""크롬 확장 시험. 저장소 맨 위 폴더에서: python -m unittest extension.test_extension

- 만들기(make.py): 권한이 딱 넷인지, 화면 파일이 fe/와 같은지, 서버 주소가 한 곳에서 다 바뀌는지.
- 지키는 선: 누를 때만 읽는지(늘 넣어 두는 코드 없음), 읽기만 하는지, 저장하지 않는지.
- 브라우저 시험: 만든 확장을 진짜로 띄우고(가짜 AI 서버), 지어낸 글쓰기 화면 글로 점검해서 붙여 넣기와 같은 요청이 나오는지.
  네이버 화면은 열지 않아요. 편집 영역을 읽는 부분만 지어낸 예시(samples/editor/editor-test.html)로 바꿔 끼워요.
  크롬 정식판은 명령줄로 확장을 못 불러와서, 엣지나 크로미움이 있을 때만 돌아요.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from extension import make

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "extension"
NOTICE = "점검 결과는 참고용이며 노출·법규 준수를 보장하지 않아요."
BANNED = ("살펴봤어요", "분석 결과", "판정", "추출", "인용", "조건", "원문", "정적", "검토", "원고", "보류", "판단")   # docs/plain-words.md
# 시험에서만 쓰는 공개 키예요 (비밀 값이 아니에요). manifest에 넣으면 확장 ID가 늘 같아서 시험 화면 주소를 알 수 있어요
TEST_KEY = ("MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAm3npnbL+Me/qRANPr0TSObJOqsckQUd4EKsUUJHKlnwyVEbsn3wCugKHnoPpnV7Ot8ZawNcs"
            "SpJBQAUDlKA45Ux/n3jg4wAx4nkBUCRa+J0QTfe3KBh7VDJXeUtnAyutaumYMcmYuJfWU1y0X05+W1E1x+sHGa9NUfRCIFxut+zxRIy5W2qsK2XltS/8"
            "Rvk+2v6ImNwxvCE1GPRCCtCtAyPMdWLFpkew0MoxyRDUCOgctlV+wT0rnHXiV9UQFhIdBCZ1mVTUTwAGrQHrLZ1nw6cxdKackoVlfISW26Qd6Eqz+SZm"
            "aB8xTxvfkrkiwX2TSQIFnD8nEB6dW5xZbnVlOQIDAQAB")
TITLE = "시험맛집 라떼 후기"
TITLE_BLOCK = ('<div class="se-component se-documentTitle"><div class="se-component-content"><div class="se-section se-section-documentTitle">'
               '<div class="se-module se-module-text se-title-text"><p class="se-text-paragraph">{}</p></div></div></div></div>')
# 제목 배경 사진을 넣으면 제목 칸 안에 생기는 단추 글자 (class 이름은 #50 시험에서 본 것, 글자는 단추 이름)
COVER_BUTTONS = ('<span class="se-cover-button-label">위치이동</span><span class="se-cover-button-label">제목 배경 사진 삭제</span>'
                 '<span class="se-cover-button se-cover-button-discard-position">취소</span>'
                 '<span class="se-cover-button se-cover-button-confirm-position">확인</span>')


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.zip = make.build("https://check.example.com/prod/", Path(cls.tmp.name))
        cls.out = cls.zip.with_suffix("")
        cls.manifest = json.loads((cls.out / "manifest.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_permissions_are_exactly_four(self):
        self.assertEqual(self.manifest["permissions"], ["sidePanel", "scripting"])
        self.assertEqual(self.manifest["host_permissions"], ["https://blog.naver.com/*", "https://check.example.com/*"])
        for more in ("optional_permissions", "optional_host_permissions", "content_scripts", "externally_connectable", "web_accessible_resources"):
            self.assertNotIn(more, self.manifest)
        self.assertEqual(self.manifest["manifest_version"], 3)

    def test_server_address_goes_everywhere_from_one_place(self):
        """--server 하나로 권한, 요청을 보낼 수 있는 곳, 화면이 부르는 주소가 함께 바뀌어요. 주소 끝의 경로(/prod)는 남아요."""
        self.assertIn('const PROMPATCH_SERVER = "https://check.example.com/prod";', (self.out / "config.js").read_text(encoding="utf-8"))
        self.assertIn("connect-src https://check.example.com;", self.manifest["content_security_policy"]["extension_pages"])
        self.assertIn("default-src 'none'; script-src 'self';", self.manifest["content_security_policy"]["extension_pages"])
        local = make.manifest(make.DEFAULT_SERVER)
        self.assertEqual(local["host_permissions"], ["https://blog.naver.com/*", "http://127.0.0.1:8000/*"])
        everything = json.dumps(self.manifest) + (self.out / "config.js").read_text(encoding="utf-8")
        self.assertNotIn("127.0.0.1", everything)                 # 기본 주소가 어디에도 남지 않아요

    def test_bad_server_addresses_are_refused(self):
        for bad in ("", "check.example.com", "ftp://check.example.com", "http://check.example.com", "https://*.example.com",
                    "https://check.example.com/?a=1", "https://user@check.example.com"):
            with self.assertRaises(ValueError, msg=bad):
                make.server_parts(bad)
        self.assertEqual(make.server_parts("http://localhost:8000/"), ("http://localhost:8000", "http://localhost:8000"))

    def test_shared_files_are_the_same_as_fe(self):
        """화면 파일은 fe/의 것 그대로예요 (사본을 따로 고치지 않아요)."""
        for name in make.SHARED:
            self.assertEqual((self.out / name).read_bytes(), (ROOT / "fe" / name).read_bytes(), name)
        for name in make.OWN:
            self.assertEqual((self.out / name).read_bytes(), (HERE / name).read_bytes(), name)
        page = read("panel.html")
        for src in re.findall(r'(?:src|href)="([^"]+)"', page):
            self.assertTrue((self.out / src).exists(), f"panel.html이 부르는 {src}가 만든 폴더에 없어요")
        self.assertIsNone(re.search(r"https?://", page))           # 화면이 바깥 주소를 직접 부르지 않아요

    def test_zip_is_the_folder_and_chrome_can_load_it(self):
        with zipfile.ZipFile(self.zip) as z:
            names = sorted(z.namelist())
        files = sorted(f"{make.NAME}/{p.relative_to(self.out).as_posix()}" for p in self.out.rglob("*") if p.is_file())
        self.assertEqual(names, files)
        # 크롬은 이름이 "_"로 시작하는 파일이나 폴더가 있으면 확장을 불러오지 않아요
        self.assertFalse([n for n in names if any(part.startswith("_") for part in n.split("/"))])
        self.assertNotIn(f"{make.NAME}/mock-data.js", names)
        self.assertNotIn(f"{make.NAME}/selftest.js", names)

    def test_reads_only_when_pressed_and_keeps_nothing(self):
        """지키는 선: 늘 넣어 두는 코드가 없고, 네이버 화면에서는 읽기만 하고, 읽은 글을 확장 안에 저장하지 않아요."""
        panel, background = read("panel.js"), read("background.js")
        for word in ("chrome.storage", "localStorage", "sessionStorage", "indexedDB", "document.cookie", "chrome.cookies",
                     "chrome.tabs.create", "chrome.downloads", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket"):
            self.assertNotIn(word, panel + background, word)
        self.assertEqual(background.count("chrome."), 1)           # 옆 패널을 여는 한 줄뿐
        grab = panel[panel.index("function grabEditor("):panel.index("const Panel")]
        self.assertEqual(sorted(set(re.findall(r"\.(\w+)\(", grab))), ["closest", "querySelector"])       # 찾기만 해요
        inside = re.sub(r"const \w+ = ", "", grab.replace("function grabEditor(doc = document)", ""))
        self.assertIsNone(re.search(r"[^=!<>]=[^=>]", inside))                                # 화면의 값을 바꾸는 대입이 없어요
        self.assertIn("body.closest('.se-viewer')", grab)                                    # 발행된 글(보기 화면)은 읽지 않아요
        self.assertEqual(panel.count("executeScript"), 1)
        self.assertIn("func: grabEditor", panel)

    def test_words_follow_plain_words(self):
        page = read("panel.html")
        self.assertIn(NOTICE, page)
        shown = re.sub(r"<!--.*?-->|<[^>]+>", " ", page, flags=re.S) + " ".join(re.findall(r"'([^']*[가-힣][^']*)'", read("panel.js")))
        self.assertEqual([w for w in BANNED if w in shown], [])
        self.assertIn("저장하지 않아요", shown)

    def test_install_doc_is_five_steps_or_fewer(self):
        doc = (ROOT / "docs" / "extension-install.md").read_text(encoding="utf-8")
        steps = re.findall(r"^\d+\. ", doc, flags=re.M)
        self.assertTrue(1 <= len(steps) <= 5, steps)
        self.assertEqual([w for w in BANNED if w in doc], [])


def find_browser() -> str | None:
    """명령줄로 확장을 불러올 수 있는 브라우저 (엣지, 크로미움). 크롬 정식판은 안 돼요."""
    candidates = [os.environ.get("EDGE"), shutil.which("msedge"), shutil.which("microsoft-edge"), shutil.which("chromium"),
                  r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    return next((c for c in candidates if c and Path(c).exists()), None)


HARNESS = r"""
// 시험에서만 넣는 파일이에요. 네이버 화면을 읽는 부분만 지어낸 글로 바꿔 끼우고, 나머지(확장 화면, 서버 요청)는 진짜로 돌려요.
(async () => {
 // 결과는 시험 서버로 보내요 (화면을 덤프하는 방식은 결과를 쓰기 전에 브라우저가 끝나 버리곤 했어요)
 const report = data => fetch(PROMPATCH_SERVER + '/api/harness-out', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
 try {
  // 진짜 읽기를 먼저 한 번: 지금 탭은 네이버 글쓰기 화면이 아니라서(확장 화면) "찾지 못했어요"가 나와야 해요
  const real = await Panel.read();
  const page = html => new DOMParser().parseFromString(html, 'text/html');
  const grabbed = { editor: !!grabEditor(page(DATA.title + DATA.body)), viewer: grabEditor(page(DATA.viewer)), other: grabEditor(page('<p>글</p>')) };
  Panel.read = async () => Panel.clean(grabEditor(page(DATA.title + DATA.body)));
  const before = { draftBox: !!$('draft'), titleBox: !!$('post-title'), lead: document.querySelector('.lead').textContent };
  const guide = $('guide');
  guide.value = DATA.guide;
  guide.dispatchEvent(new Event('input'));
  $('check').click();
  const until = Date.now() + 15000;
  while (Date.now() < until && !(S.view === 'result' && ['done', 'failed'].includes(S.aiState))) await new Promise(r => setTimeout(r, 50));
  const paste = Reader.fromPaste(DATA.body, '').request;
  await report({
    before, view: S.view, ai: S.aiState, error: S.error, request: S.res && S.res.request, paste,
    summary: $('summary') && $('summary').textContent, edit: $('edit') && $('edit').textContent,
    emptyTitle: Panel.clean({ title: DATA.emptyTitle, body: '' }).title,
    coverTitle: Panel.clean({ title: DATA.coverTitle, body: '' }).title, plainCoverTitle: Panel.clean({ title: DATA.plainCoverTitle, body: '' }).title,
    privacy: document.getElementById('privacy-link').href, useAi: S.ai, real, grabbed,
  });
 } catch (why) {                                         // 시험 코드가 멈추면 어디서 멈췄는지 보여 줘요
  await report({ harnessError: String(why && why.stack || why) });
 }
})();
"""


def run_until(browser: str, profile: Path, ext: Path, ext_id: str, page: str, arrived: threading.Event, wait: float = 120) -> str:
    """시험 브라우저에 확장을 불러와 확장 화면(page)을 열고, 시험 화면이 결과를 보낼 때까지(arrived) 진짜 시간으로 기다린 뒤 닫아요.
    브라우저가 남긴 글을 돌려줘요.
    - 가상 시간(--virtual-time-budget)은 쓰지 않아요. 확장 저장소처럼 네트워크가 아닌 일을 기다리는 사이 가상 시간이 예산 끝으로
      건너뛰어, 결과를 쓰기 전에 브라우저가 끝나곤 했어요 (2026-11-30 확인).
    - 확장 화면은 확장이 뜬 뒤에 열어요. 브라우저를 켜자마자 열면 확장이 아직 없어서 화면이 안 떠요.
      확장이 떴는지는 이 시험 브라우저의 디버그 주소(127.0.0.1, 빈 포트)로 봐요."""
    log = profile.parent / "browser.log"
    with open(log, "wb") as out:              # 파이프 대신 파일: 브라우저 글이 많아도 막히지 않아요
        proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}", f"--load-extension={ext}",
                                 "--remote-debugging-port=0", "about:blank"], stdout=out, stderr=subprocess.STDOUT)
        try:
            ask = lambda path, method="GET": json.loads(urllib.request.urlopen(urllib.request.Request(base + path, method=method), timeout=5).read())
            port_file, until = profile / "DevToolsActivePort", time.time() + 30
            while not (port_file.exists() and port_file.read_text().strip()) and time.time() < until:
                time.sleep(0.05)
            base = f"http://127.0.0.1:{port_file.read_text().split()[0]}"
            while time.time() < until and not any(t.get("url", "").startswith(f"chrome-extension://{ext_id}/") for t in ask("/json/list")):
                time.sleep(0.05)
            ask(f"/json/new?chrome-extension://{ext_id}/{page}", "PUT")
            arrived.wait(timeout=wait)
        finally:
            if os.name == "nt":                # 브라우저가 띄운 하위 프로세스까지 닫아요
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.kill()
            proc.wait(timeout=30)
    return log.read_text(encoding="utf-8", errors="replace")


class InBrowser(unittest.TestCase):
    def test_extension_checks_the_same_as_paste(self):
        """지어낸 글쓰기 화면 글을 확장으로 점검하면, 같은 글을 붙여 넣었을 때와 같은 점검 요청이 서버로 가요."""
        browser = find_browser()
        if not browser:
            self.skipTest("엣지나 크로미움을 찾지 못했어요. EDGE 환경 변수에 경로를 넣으면 돌려요")
        try:
            import uvicorn
            from starlette.applications import Starlette
            from starlette.responses import JSONResponse
            from starlette.routing import Mount, Route
            from ai import extract as ai_extract, judge as ai_judge
            from be import server
            from be.test_server import fake_judge, fake_llm, text
        except ImportError:
            self.skipTest("서버 패키지가 없어요 (pip install -r be/requirements.txt)")
        ext_id = "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(base64.b64decode(TEST_KEY)).hexdigest()[:32])
        data = {"guide": text("samples", "guide-sample.md"), "title": TITLE_BLOCK.format(f'<span class="se-fs32 __se-node">{TITLE}</span>'),
                "emptyTitle": TITLE_BLOCK.format('<span class="se-placeholder __se_placeholder se-fs32">제목</span>'),
                "coverTitle": TITLE_BLOCK.format(f'<span class="se-ff-nanumgothic se-fs32 __se-node">{TITLE[:5]}</span>'
                                                 f'<span class="se-fs32 __se-node">{TITLE[5:]}</span>' + COVER_BUTTONS),
                "plainCoverTitle": TITLE_BLOCK.format(f'<span class="se-fs32">{TITLE}</span>' + COVER_BUTTONS),
                "body": '<div class="se-main-container">' + text("samples", "editor", "editor-test.html") + "</div>",
                "viewer": text("samples", "viewer", "viewer-test.html")}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                mock.patch.object(ai_extract, "call_llm", fake_llm), mock.patch.object(ai_judge, "call_llm", fake_judge), \
                mock.patch.object(server, "limiters", server.new_limiters()):
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            out = make.build(f"http://127.0.0.1:{port}", Path(tmp) / "dist").with_suffix("")
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            (out / "manifest.json").write_text(json.dumps({**manifest, "key": TEST_KEY}), encoding="utf-8")
            (out / "harness-data.js").write_text("const DATA = " + json.dumps(data, ensure_ascii=False) + ";", encoding="utf-8")
            (out / "harness.js").write_text(HARNESS, encoding="utf-8")
            page = (out / "panel.html").read_text(encoding="utf-8")
            (out / "panel.html").write_text(page.replace(
                "</body>", '<script src="harness-data.js"></script><script src="harness.js"></script></body>'), encoding="utf-8")
            box, arrived = {}, threading.Event()

            async def harness_out(request):
                box["got"] = await request.json()
                arrived.set()
                return JSONResponse({"ok": True})

            app = Starlette(routes=[Route("/api/harness-out", harness_out, methods=["POST"]), Mount("/", app=server.app)])
            live = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
            thread = threading.Thread(target=live.run, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if live.started:
                        break
                    time.sleep(0.05)
                self.assertTrue(live.started, "서버가 뜨지 않았어요")
                shown = run_until(browser, Path(tmp) / "profile", out, ext_id, "panel.html", arrived)
            finally:
                live.should_exit = True
                thread.join(timeout=10)
        self.assertIn("got", box, "확장 화면에서 시험 결과가 오지 않았어요 (확장을 못 불러왔거나 스크립트 오류): " + shown[-800:])
        got = box["got"]
        self.assertNotIn("harnessError", got, got.get("harnessError"))
        # 처음 화면: 글을 붙여 넣는 칸과 제목 칸이 없고, 누르면 읽는다고 알려요
        self.assertEqual((got["before"]["draftBox"], got["before"]["titleBox"]), (False, False))
        self.assertIn('"점검하기"를 누르면', got["before"]["lead"])
        # 결과까지 갔고(서버 요청이 확장에서 그대로 돼요), 가이드의 나머지도 읽었어요
        self.assertEqual((got["view"], got["ai"], got["error"]), ("result", "done", None))
        self.assertRegex(got["summary"], r"^고칠 것 \d+개 · 직접 볼 것 \d+개 · 잘 지킨 것 \d+개")
        self.assertEqual(got["edit"], "다시 확인")
        # 붙여 넣기와 같은 점검 요청 (제목은 글쓰기 화면의 제목 칸에서)
        for key in ("input_mode", "counts_source", "draft_text", "photo_count", "video_count", "has_map", "links", "hashtags", "media", "captions"):
            self.assertEqual(got["request"].get(key), got["paste"].get(key), key)
        self.assertEqual((got["request"]["photo_count"], got["request"]["video_count"], got["request"]["has_map"]), (7, 1, True))
        self.assertEqual(got["request"]["title"], TITLE)
        self.assertEqual(got["emptyTitle"], "")                    # 빈 제목 칸의 안내 글자는 제목이 아니에요
        # 제목 배경 사진의 단추 글자는 제목이 아니에요: 제목 글 요소(__se-node)만 이어 붙이고, 그 요소가 없을 때도 단추는 빼요
        self.assertEqual((got["coverTitle"], got["plainCoverTitle"]), (TITLE, TITLE))
        # 글쓰기 화면만 읽어요: 발행된 글(보기 화면)과 다른 페이지는 읽지 않고, 네이버가 아닌 탭에서는 찾지 못했다고 알려요
        self.assertEqual(got["grabbed"], {"editor": True, "viewer": None, "other": None})
        self.assertIn("se-main-container", text("samples", "viewer", "viewer-test.html"))      # 보기 화면도 같은 class를 써요
        self.assertEqual(got["real"], {"error": "글쓰기 화면을 찾지 못했어요. 네이버 블로그 글쓰기 화면을 연 탭에서 눌러 주세요."})
        self.assertEqual(got["privacy"], f"http://127.0.0.1:{port}/privacy.html")
        self.assertFalse(got["useAi"])                             # AI로 확인하기는 기본 꺼짐


if __name__ == "__main__":
    unittest.main()
