"""크롬 확장 시험. 저장소 맨 위 폴더에서: python -m unittest tests.extension.test_extension

- 만들기(make.py): 권한이 딱 여섯인지(<all_urls> 없음), 화면 파일이 apps/web-legacy/와 같은지, 서버 주소가 한 곳에서 다 바뀌는지.
- 지키는 선: 누를 때만 읽는지(늘 넣어 두는 코드 없음), 읽기만 하는지, 내 글을 저장하지 않는지.
- 캠페인 보관함: 가이드와 읽은 항목만 확장 안에 두는지, 다시 열어도 남는지, 지울 날이 지나면 지워지는지.
- 브라우저 시험: 만든 확장을 진짜로 띄우고(가짜 AI 서버), 지어낸 글쓰기 화면 글로 점검해서 붙여 넣기와 같은 요청이 나오는지.
- 사진 표시(PhotoMarks): 같은 임시 그림을 쓰는 서로 다른 사진(늦게 불러오기)이 같은 사진으로 묶이지 않는지. 주소 글자만 지어낸 것이라 사진을 불러오지 않아요.
- 사진 확인 브라우저 시험: 지어낸 글쓰기 화면(samples/photos/의 그려서 만든 사진)을 탭으로 띄워 진짜로 움직이고 찍어요.
  AI 확인을 끄면 찍기 0번인지, 권한이 없으면 화면을 움직이지 않는지, 실패해도 코드 결과가 그대로이고 스크롤이 돌아오는지.
  네이버 화면은 열지 않아요. 편집 영역을 읽는 부분만 지어낸 예시(samples/editor/editor-test.html)로 바꿔 끼워요.
  크롬 정식판은 명령줄로 확장을 못 불러와서, 엣지나 크로미움이 있을 때만 돌아요.
"""
from __future__ import annotations

import base64
import collections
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

from apps.extension import make

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "apps/extension"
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

    def test_permissions_are_exactly_six(self):
        """activeTab은 사진 확인 때 화면을 찍으려고 더했어요 (아이콘을 누른 탭에서만 주어져요). 모든 사이트 권한은 없어요."""
        self.assertEqual(self.manifest["permissions"], ["activeTab", "sidePanel", "scripting", "storage"])
        self.assertEqual(self.manifest["host_permissions"], ["https://blog.naver.com/*", "https://check.example.com/*"])
        self.assertNotIn("<all_urls>", json.dumps(self.manifest))
        self.assertNotIn("*://*", json.dumps(self.manifest))
        for more in ("debugger", "tabCapture", "desktopCapture", "pageCapture", "tabs", "webRequest", "downloads", "cookies"):
            self.assertNotIn(more, self.manifest["permissions"])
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
        """화면 파일은 apps/web-legacy/의 것 그대로예요 (사본을 따로 고치지 않아요)."""
        for name in make.SHARED:
            self.assertEqual((self.out / name).read_bytes(), (ROOT / "apps/web-legacy" / name).read_bytes(), name)
        for name in make.OWN:
            self.assertEqual((self.out / name).read_bytes(), (HERE / name).read_bytes(), name)
        page = read("panel.html")
        for src in re.findall(r'(?:src|href)="([^"]+)"', page):
            self.assertTrue((self.out / src).exists(), f"panel.html이 부르는 {src}가 만든 폴더에 없어요")
        self.assertIsNone(re.search(r"https?://", page))           # 화면이 바깥 주소를 직접 부르지 않아요
        for size, name in self.manifest["icons"].items():           # 아이콘 16·32·48·128 (새 로고, 2026-12-02)
            self.assertTrue((self.out / name).exists(), name)
        self.assertEqual(sorted(self.manifest["icons"], key=int), ["16", "32", "48", "128"])
        self.assertIn('<svg viewBox=', page.split("<!-- 로고: tools/make_logo.py가 넣어요 -->", 1)[1][:20])   # 머리 로고는 그림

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
        # background.js: 아이콘 누름을 직접 받아 패널을 열고(그래야 activeTab이 주어져요), 패널에 아이콘을 눌렀다고 알려요. 그뿐이에요
        code = re.sub(r"//.*", "", background)
        self.assertEqual(sorted(re.findall(r"chrome\.[\w.]+", code)),
                         ["chrome.action.onClicked.addListener", "chrome.runtime.sendMessage", "chrome.sidePanel.open", "chrome.sidePanel.setPanelBehavior"])
        self.assertIn("chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });", code)
        self.assertIn("chrome.sidePanel.open({ tabId: tab.id });", code)
        self.assertNotIn("await", code)                            # 패널을 여는 줄 앞에 기다리는 일이 없어요
        self.assertLess(code.index("chrome.sidePanel.open("), code.index("chrome.runtime.sendMessage("))
        self.assertIn("{ type: 'pp-icon', tabId: tab.id }", code)  # 알리는 것은 탭 번호뿐
        grab = panel[panel.index("function grabEditor("):panel.index("const Panel")]
        self.assertEqual(sorted(set(re.findall(r"\.(\w+)\(", grab))), ["closest", "querySelector"])       # 찾기만 해요
        inside = re.sub(r"const \w+ = ", "", grab.replace("function grabEditor(doc = document)", ""))
        self.assertIsNone(re.search(r"[^=!<>]=[^=>]", inside))                                # 화면의 값을 바꾸는 대입이 없어요
        self.assertIn("body.closest('.se-viewer')", grab)                                    # 발행된 글(보기 화면)은 읽지 않아요
        self.assertEqual(panel.count("executeScript"), 1)
        self.assertIn("func: grabEditor", panel)

    def test_photo_capture_stays_inside_the_line(self):
        """사진 확인(capture.js)의 선: 읽기와 스크롤만 하고, 저장하지 않고, 바깥으로 보내지 않아요. 화면을 움직이기 전에 권한부터 봐요."""
        capture = read("capture.js")
        code = re.sub(r"//.*", "", capture)
        for word in ("chrome.storage", "localStorage", "sessionStorage", "indexedDB", "document.cookie", "chrome.cookies", "chrome.tabs.create",
                     "chrome.tabs.update", "chrome.downloads", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "chrome.debugger",
                     "chrome.tabCapture", "getDisplayMedia", "new Image(", "createElement"):
            self.assertNotIn(word, code, word)
        self.assertEqual(sorted(set(re.findall(r"chrome\.[\w.]+", code))),
                         ["chrome.runtime.onMessage.addListener", "chrome.scripting.executeScript", "chrome.tabs.captureVisibleTab", "chrome.tabs.query"])
        self.assertEqual(sorted(set(re.findall(r"func: ?(\w+)|inFrame\(at, (\w+)", code)) - {("", "")}),
                         [("", "ppBegin"), ("", "ppEnd"), ("", "ppMove"), ("ppList", "")])
        # 네이버 화면 안에서 도는 함수들: 화면의 요소를 고치거나 누르거나 입력하지 않아요. 움직이는 것은 스크롤뿐이에요
        inside = code[code.index("function ppList()"):code.index("const PromPatchPhotos")]
        for word in ("innerHTML", "outerHTML", "insertAdjacent", "setAttribute", "removeAttribute", "classList", ".style", ".click(", ".focus(",
                     ".blur(", ".value", "dispatchEvent", ".append", ".prepend", ".remove(", "replaceWith", "replaceChildren", "execCommand",
                     "textContent", "innerText", "getSelection", ".select(", "location", "open("):
            self.assertNotIn(word, inside, word)
        self.assertEqual(sorted(set(re.findall(r"\.(scroll\w+)", inside))),
                         ["scrollHeight", "scrollIntoView", "scrollLeft", "scrollTo", "scrollTop", "scrollWidth", "scrollX", "scrollY"])
        self.assertIn("body.closest('.se-viewer')", inside)                   # 발행된 글(보기 화면)에서는 하지 않아요
        self.assertIn("delete window.__pp;", inside)                          # 끝나면 기억해 둔 것을 지워요
        self.assertIn("const LIMITS = { pictures: 40,", code)                 # 한 번에 보는 사진은 40장까지 (넘으면 화면이 한 줄로 알려요)
        self.assertIn("cut: hit.result.length > LIMITS.pictures ? LIMITS.pictures : 0,", code)
        # 화면을 움직이기 전에 한 번 찍어 봐요: 권한이 없으면 움직이는 코드(ppBegin, ppMove)까지 가지 않아요
        run = code[code.index("async capture(at)"):]
        self.assertLess(run.index("await shot(at.tab.windowId)"), run.index("inFrame(at, ppBegin)"))
        self.assertLess(run.index("'no-permission'"), run.index("inFrame(at, ppBegin)"))
        self.assertIn("finally {\n        if (began) await inFrame(at, ppEnd, [back])", run)      # 실패해도 스크롤을 되돌려요
        self.assertEqual(code.count("sameTab(at.tab)"), 2)                    # 찍기 직전과 직후에 같은 탭인지 봐요
        self.assertIn("if (!(await sameTab(at.tab))) { bmp.close(); throw AWAY; }", code)   # 탭이 바뀐 뒤 찍힌 화면은 버려요
        # 사진 주소는 종류를 알아보고 같은 사진인지 보는 데만 써요. 패널 밖으로 나가는 것(pictures)에는 없어요
        self.assertIn("map(t => ({ n: t.n, kind: t.kind, top: t.top, image: (px, maxBytes) => image(t.key, px, maxBytes) }))", code)
        page = read("panel.html")
        self.assertLess(page.index('src="analyze.js"'), page.index('src="capture.js"'))
        self.assertLess(page.index('src="capture.js"'), page.index('src="app.js"'))

    # 보관함의 선 지키는 시험은 파일과 함께 tests/web_legacy/test_fe.py(DeviceStorage)에 있어요 (웹과 같이 써요)

    def test_promreader_faces_are_packed(self):
        """PromReader 캐릭터 그림 16장은 확장 안에 담아요 (2026-12-06 카티 결정). 바깥에서 불러오지 않고, 화면 파일처럼 apps/web-legacy/의 것 그대로예요."""
        faces = sorted(n for n in make.SHARED if n.startswith("assets/"))
        self.assertEqual(faces, sorted(f"assets/promreader/{p.name}" for p in (ROOT / "apps/web-legacy" / "assets" / "promreader").iterdir()))
        self.assertEqual(len(faces), 16)
        for name in faces:
            self.assertEqual((self.out / name).read_bytes(), (ROOT / "apps/web-legacy" / name).read_bytes(), name)

    def test_vault_files_come_from_fe(self):
        """보관함과 저장소 파일은 apps/web-legacy/의 것을 같이 써요. apps/extension/에 사본을 두지 않아요."""
        for name in ("store.js", "vault.js"):
            self.assertIn(name, make.SHARED)
            self.assertFalse((HERE / name).exists(), f"{name} 사본이 apps/extension/에 남아 있어요")

    def test_words_follow_plain_words(self):
        page = read("panel.html")
        self.assertIn(NOTICE, page)
        shown = re.sub(r"<!--.*?-->|<[^>]+>", " ", page, flags=re.S) + " ".join(
            re.findall(r"['`]([^'`]*[가-힣][^'`]*)['`]", read("panel.js") + re.sub(r"//.*", "", "".join((ROOT / "apps/web-legacy" / n).read_text(encoding="utf-8") for n in ("vault.js",)))))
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
 // 결과는 시험 서버로 보내요 (화면을 덤프하는 방식은 결과를 쓰기 전에 끝나 버리곤 했어요)
 const report = data => fetch(PROMPATCH_SERVER + '/api/harness-out', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
 try {
  // 진짜 읽기를 먼저 한 번: 지금 탭은 네이버 글쓰기 화면이 아니라서(확장 화면) "찾지 못했어요"가 나와야 해요
  const real = await Panel.read();
  const page = html => new DOMParser().parseFromString(html, 'text/html');
  const grabbed = { editor: !!grabEditor(page(DATA.title + DATA.body)), viewer: grabEditor(page(DATA.viewer)), other: grabEditor(page('<p>글</p>')) };
  Panel.read = async () => Panel.clean(grabEditor(page(DATA.title + DATA.body)));
  const before = { draftBox: !!$('draft'), titleBox: !!$('post-title'), lead: $('choose-draft-why').textContent, getExt: !!$('get-ext') };
  // 기다릴 때는 타이머 대신 서버의 /api/health를 불러요. 시험 브라우저는 가상 시간으로 돌아서 타이머는 바로 지나가 버리는데,
  // 확장 저장소와 서버 응답은 진짜 시간이 걸려요. 요청을 기다리는 동안에는 가상 시간이 멈춰요
  const tick = () => fetch(PROMPATCH_SERVER + '/api/health', { cache: 'no-store' }).then(() => {}, () => {});
  const settle = async ok => { for (let i = 0; i < 2000 && !ok(); i++) await tick(); };
  const pause = async () => { for (let i = 0; i < 40; i++) await tick(); };
  const during = async promise => { let done = false; promise.then(() => { done = true; }, () => { done = true; }); while (!done) await tick(); return promise; };
  const type = v => { $('guide').value = v; $('guide').dispatchEvent(new Event('input')); };
  const aiDefault = S.ai;
  // 2026-12-07 카티 결정: 고르는 창 없이 아래 막대의 "가이드 지켰는지 점검하기"를 누르면 편집 중인 글을 읽고 동의 창이 떠요 (동의 창은 2026-12-04).
  // 이 시험은 AI 확인을 끄고 "점검 시작"을 눌러요
  const go = async () => {
    $('choose-check').click();
    await settle(() => $('use-ai'));
    if ($('use-ai').checked) $('use-ai').click();
    $('check-go').click();
  };
  const KEY = 'pp.campaigns';
  const stored = async () => (await during(chrome.storage.local.get(KEY)))[KEY] || {};
  const rows = () => [...document.querySelectorAll('#vault-list [data-campaign]')];
  // 보관함 1: 글 없이 가이드만 넣어요 ("보관함에 넣기"). 등록기간 줄에서 마감일을 읽어요
  await during(PromPatchVault.load());
  render();
  const vault = { empty: !!$('vault-empty') };
  type(DATA.guide2);
  $('vault-name').value = '시험 캠페인';
  $('vault-name').dispatchEvent(new Event('input'));
  $('vault-put').click();
  await settle(() => S.campaign);
  vault.put = { view: S.view, name: PromPatchVault.get(S.campaign).name, due: PromPatchVault.get(S.campaign).deadline,
    row: rows().map(e => e.textContent).join(' '), picked: !!$('vault-picked'),
    cal: [...document.querySelectorAll('#camp-head [data-cal]')].map(a => [a.dataset.cal, a.getAttribute('download'), decodeURIComponent(a.getAttribute('href'))]) };
  // 보관함 2: 다른 가이드를 붙여 넣고 점검하면 그 캠페인도 들어가요 (가이드를 고치면 고른 캠페인이 풀려요)
  type(DATA.guide);
  vault.unpicked = S.campaign === null && !!$('vault-put');
  await go();
  await settle(() => S.view === 'result' && ['done', 'failed'].includes(S.aiState) && S.campaign);
  const paste = Reader.fromPaste(DATA.body, '').request;
  const first = { view: S.view, ai: S.aiState, error: S.error, request: S.res && S.res.request,
    summary: $('summary') && $('summary').textContent, edit: $('edit') && $('edit').textContent };
  // 보관함 3: 저장된 것에는 내 글이 없어요. 패널을 닫았다 연 것처럼 저장소에서 다시 읽어 와요
  // 글 방향 추천(시험 서버의 가짜 답)을 받아 그 캠페인에 같이 둔 뒤에 저장소를 봐요 (2026-12-07): 추천은 점검 결과가 나온 뒤에 따로 와서,
  // 기다리지 않으면 저장된 칸(reader)이 있을 때도 없을 때도 있어서 가끔 실패했어요
  let all = await stored();
  for (let i = 0; i < 2000 && !Object.values(all).some(c => c.reader); i++) { await tick(); all = await stored(); }
  const mine = Object.values(all).find(c => c.guide === DATA.guide.replace(/\r\n?/g, '\n'));
  vault.count = Object.keys(all).length;
  vault.keys = Object.keys(mine).sort();
  vault.hasPost = [paste.draft_text.slice(0, 20), DATA.titleText].some(t => JSON.stringify(all).includes(JSON.stringify(t).slice(1, -1)));
  const flip = Object.keys(mine.last)[0];
  mine.last[flip] = mine.last[flip] === 'kept' ? 'missing' : 'kept';        // 지난 결과가 달랐던 것처럼
  all.old = { ...mine, id: 'old', guide: '지난 가이드', name: '지난 캠페인', deadline: '2020-01-01' };
  all.near = { ...mine, id: 'near', guide: '막 지난 가이드', name: '막 지난 캠페인', deadline: Calendar.addDays(Calendar.today(), -10) };
  await during(chrome.storage.local.set({ [KEY]: all }));
  $('reset').click();
  await during(PromPatchVault.load());
  render();
  vault.afterReload = rows().map(e => e.dataset.campaign).sort();
  vault.oldGone = !(await stored()).old;
  document.querySelector(`[data-campaign="${mine.id}"] .vault-name`).click();
  vault.reopened = S.campaign === mine.id && S.view === 'input' && S.aiState === 'done' && $('guide').value === mine.guide;
  await go();
  await settle(() => S.view === 'result' && S.changed && !S.judging);
  vault.changed = [...(S.changed || [])];
  vault.flip = flip;
  vault.tag = !!document.querySelector('.tag.changed');
  // 보관함 4: 마감일을 직접 고르고, 지워요
  show('input');
  const due = $(`due-${mine.id}`);
  due.value = '2099-01-05';
  due.dispatchEvent(new Event('change'));
  await pause();
  vault.manual = [PromPatchVault.get(mine.id).deadline, PromPatchVault.get(mine.id).deadlineFrom];
  document.querySelector(`[data-drop="${mine.id}"]`).click();
  await pause();
  vault.dropped = { gone: !(await stored())[mine.id], campaign: S.campaign, guide: S.guide, view: S.view };
  await report({
    before, ...first, paste, vault,
    emptyTitle: Panel.clean({ title: DATA.emptyTitle, body: '' }).title,
    coverTitle: Panel.clean({ title: DATA.coverTitle, body: '' }).title, plainCoverTitle: Panel.clean({ title: DATA.plainCoverTitle, body: '' }).title,
    privacy: document.getElementById('privacy-link').href, useAi: aiDefault, real, grabbed,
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

            def port() -> str:
                """브라우저가 적어 둔 디버그 포트. 아직 없거나 브라우저가 쓰는 중이라 못 읽으면(윈도우의 파일 잠김) 빈 글자예요."""
                try:
                    return (port_file.read_text().split() or [""])[0]
                except OSError:
                    return ""
            while not port() and time.time() < until:
                time.sleep(0.05)
            base = f"http://127.0.0.1:{port()}"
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
            from packages.extractor import extract as ai_extract, judge as ai_judge
            from apps.api import server
            from tests.api.test_server import fake_judge, fake_llm, keys_off, reader_faked, text
        except ImportError:
            self.skipTest("서버 패키지가 없어요 (pip install -r apps/api/requirements.txt)")
        ext_id = "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(base64.b64decode(TEST_KEY)).hexdigest()[:32])
        data = {"guide": text("samples", "guide-sample.md"), "guide2": text("samples", "guide-sample-2.md"), "titleText": TITLE,
                "title": TITLE_BLOCK.format(f'<span class="se-fs32 __se-node">{TITLE}</span>'),
                "emptyTitle": TITLE_BLOCK.format('<span class="se-placeholder __se_placeholder se-fs32">제목</span>'),
                "coverTitle": TITLE_BLOCK.format(f'<span class="se-ff-nanumgothic se-fs32 __se-node">{TITLE[:5]}</span>'
                                                 f'<span class="se-fs32 __se-node">{TITLE[5:]}</span>' + COVER_BUTTONS),
                "plainCoverTitle": TITLE_BLOCK.format(f'<span class="se-fs32">{TITLE}</span>' + COVER_BUTTONS),
                "body": '<div class="se-main-container">' + text("samples", "editor", "editor-test.html") + "</div>",
                "viewer": text("samples", "viewer", "viewer-test.html")}
        ai_calls = fake_llm.calls
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                mock.patch.object(ai_extract, "call_llm", fake_llm), mock.patch.object(ai_judge, "call_llm", fake_judge), \
                mock.patch.object(server, "limiters", server.new_limiters()), keys_off(), reader_faked():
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
            # 시험 화면이 결과를 보내는 주소 하나만 앞에 두고, 나머지는 진짜 서버가 그대로 받아요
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
        self.assertFalse(got["before"]["getExt"])                # 확장 패널 안에는 "확장 프로그램 받기"가 없어요 (웹 화면에만)
        self.assertEqual(got["before"]["lead"], "가이드에 맞춘 초안을 AI로 만들어요.")      # 2026-12-07: 두 단추 아래에 하는 일이 한 줄씩 (12/6에는 "누르면 점검과 초안 만들기 중에 골라요.")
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
        self.assertTrue(got["useAi"])                              # AI로 확인하기는 기본 켬, 점검하기를 누르면 먼저 물어요 (2026-12-04)
        # 캠페인 보관함: 가이드만 넣어도 이름·마감일·주요 항목이 목록에 나와요 (등록기간 12.02 ~ 12.09의 뒤 날짜)
        vault = got["vault"]
        self.assertTrue(vault["empty"])
        self.assertEqual((vault["put"]["view"], vault["put"]["name"], vault["put"]["picked"]), ("input", "시험 캠페인", True))
        self.assertIn("시험 캠페인", vault["put"]["row"])
        self.assertRegex(vault["put"]["row"], r"(12월 9일 마감|마감일 모름) · .+ · .+")
        year = time.localtime().tm_year                            # 연도 없는 날짜는 오늘과 가까운 해로 읽어요. 이미 지울 날을 넘겼으면 모름
        self.assertIn(vault["put"]["due"], (None, f"{year - 1}-12-09", f"{year}-12-09", f"{year + 1}-12-09"))
        self.assertTrue(vault["unpicked"])
        # 캘린더로 보내기: 마감일이 있을 때만 버튼 둘(.ics, 구글 캘린더). 일정 제목은 "캠페인 이름 · 리뷰 마감"뿐이에요
        due = vault["put"]["due"]
        self.assertEqual([c[0] for c in vault["put"]["cal"]], ["ics", "google"] if due else [])
        if due:
            (_, name, ics), (_, _, google) = vault["put"]["cal"]
            self.assertEqual(name, f"review-deadline-{due}.ics")
            self.assertIn("SUMMARY:시험 캠페인 · 리뷰 마감\r\n", ics)
            self.assertIn(f"DTSTART;VALUE=DATE:{due.replace('-', '')}\r\n", ics)
            self.assertIn("&text=시험 캠페인 · 리뷰 마감&dates=" + due.replace("-", ""), google)
        # 점검한 가이드도 들어가요. 저장한 것은 가이드 쪽뿐이고, 내 글(제목·본문)은 없어요
        self.assertEqual(vault["count"], 2)
        self.assertEqual(vault["keys"], ["deadline", "deadlineFrom", "doc", "edits", "form", "full", "gone", "guide", "id", "last", "name", "product", "reader", "savedAt"])      # 확인한 제품 이름 (#142), 받은 글 방향 추천 (#162)
        self.assertFalse(vault["hasPost"])
        # 다시 열면: 지울 날이 지난 캠페인은 지워지고(마감 14일 뒤), 막 지난 것은 남아요. 고르면 가이드를 다시 읽지 않아요
        self.assertTrue(vault["oldGone"])
        self.assertEqual(len(vault["afterReload"]), 3)
        self.assertIn("near", vault["afterReload"])
        self.assertTrue(vault["reopened"])
        self.assertEqual(fake_llm.calls - ai_calls, 2, "가이드 둘을 한 번씩만 읽어야 해요 (보관함에서 고르면 AI를 다시 부르지 않아요)")
        # 지난 결과를 기억해서, 다시 열어도 "지난번과 달라졌어요"가 나와요
        self.assertEqual(vault["changed"], [vault["flip"]])
        self.assertTrue(vault["tag"])
        self.assertEqual(vault["manual"], ["2099-01-05", "manual"])
        self.assertEqual(vault["dropped"], {"gone": True, "campaign": None, "guide": "", "view": "input"})


# ── 사진 확인 브라우저 시험 ────────────────────────────────────────────────

PHOTO_NAMES = ("sticker-disclosure.jpg", "photo-plain.jpg", "photo-tall.jpg", "photo-face.jpg", "photo-sign.jpg")
TEXT_BLOCK = ('<div class="se-component se-text"><div class="se-component-content"><div class="se-section se-section-text">'
              '<div class="se-module se-module-text"><p class="se-text-paragraph"><span class="__se-node">{}</span></p></div></div></div></div>')
IMAGE_BLOCK = ('<div class="se-component se-image"><div class="se-component-content"><div class="se-section se-section-image">'
               '<div class="se-module se-module-image"><img class="se-image-resource" src="/harness/photo/{}?v={{v}}" width="{}" height="{}">'
               '</div></div></div></div>')
# 지어낸 글쓰기 화면: 위에 떠 있는 편집 도구 줄, 제목, 스티커 1(협찬 문구), 사진 4(하나는 창보다 긴 세로 사진). 글자 협찬 문구는 없어요
EDITOR_PAGE = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>지어낸 글쓰기 화면</title><style>'
               'body{margin:0;font:16px sans-serif}.tools{position:sticky;top:0;height:56px;background:#dfe3e8;z-index:5}'
               '.se-component{width:640px;margin:28px auto}img{display:block}</style></head><body>'
               '<div class="tools __se-unit">편집 도구 줄 (지어낸 화면)</div>'
               + TITLE_BLOCK.format(f'<span class="se-fs32 __se-node">{TITLE}</span>')
               + '<div class="se-main-container">'
               + '<div class="se-component se-sticker"><div class="se-component-content"><div class="se-module se-module-sticker">'
                 '<img class="se-sticker-image" src="/harness/photo/sticker-disclosure.jpg?v={v}" width="240" height="240"></div></div></div>'
               + TEXT_BLOCK.format("오늘은 시험맛집에 다녀왔어요. 창가 자리가 넓고 조용했어요.")
               + IMAGE_BLOCK.format("photo-plain.jpg", 640, 480)
               + TEXT_BLOCK.format("라떼는 고소하고 달지 않았어요. 디저트도 같이 먹었어요.")
               + IMAGE_BLOCK.format("photo-tall.jpg", 600, 1500)
               + TEXT_BLOCK.format("직원분이 메뉴를 친절하게 알려 주셨어요.")
               + IMAGE_BLOCK.format("photo-face.jpg", 480, 480)
               + IMAGE_BLOCK.format("photo-sign.jpg", 640, 480)
               + TEXT_BLOCK.format("다음에는 다른 메뉴도 먹어 보고 싶어요. 주차는 건물 뒤편에 할 수 있어요.")
               + '</div></body></html>')

PHOTO_HARNESS = r"""
// 시험에서만 넣는 파일이에요. 지어낸 글쓰기 화면을 탭으로 띄우고, 패널의 진짜 단추로 점검해요. 찍기와 움직이기는 진짜로 해요.
(async () => {
 const report = data => fetch(PROMPATCH_SERVER + '/api/harness-out', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
 const out = { steps: [] };
 try {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (ok, what, ms = 90000) => { const end = Date.now() + ms; while (!(await ok())) { if (Date.now() > end) throw new Error('기다리다 멈춤: ' + what); await sleep(40); } };
  const counts = () => fetch(PROMPATCH_SERVER + '/api/harness-count', { cache: 'no-store' }).then(r => r.json());
  const [self] = await chrome.tabs.query({ active: true, currentWindow: true });
  const tab = await chrome.tabs.create({ url: PROMPATCH_SERVER + '/harness/editor?v=1', active: true });
  const loaded = () => until(async () => (await chrome.tabs.get(tab.id)).status === 'complete', '글쓰기 화면이 뜸');
  await loaded();
  const realExec = chrome.scripting.executeScript.bind(chrome.scripting);
  const inPage = async (func, args = []) => (await realExec({ target: { tabId: tab.id }, func, args }))[0].result;
  const page = () => inPage(() => ({ y: scrollY, left: Object.keys(window).filter(k => k.startsWith('__pp')),
    hash: [...document.documentElement.outerHTML].reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 0) }));
  // 블로거가 글을 고친 뒤의 화면을 기준으로 삼아요 (스크롤 180에서 시작). 사진 확인 뒤에 화면이 이 기준과 같아야 해요
  let base = null;
  const setBase = async () => { await inPage(() => scrollTo(0, 180)); base = await page(); };
  const goTo = async v => { await chrome.tabs.update(tab.id, { url: PROMPATCH_SERVER + '/harness/editor?v=' + v, active: true }); await sleep(300); await loaded(); await setBase(); };
  // 세는 것: 찍은 횟수, 사진 자리를 읽은 횟수, 화면을 움직인 횟수. 찍기는 시험 단계에 따라 진짜로 하거나 일부러 실패시켜요
  const n = { shots: 0, lists: 0, moves: 0 };
  const realShot = chrome.tabs.captureVisibleTab.bind(chrome.tabs);
  let shotMode = 'real', shotsAtStart = 0;
  chrome.tabs.captureVisibleTab = (...a) => {
    n.shots++;
    if (shotMode === 'no-permission') return Promise.reject(new Error("Either the '<all_urls>' or 'activeTab' permission is required."));
    if (shotMode === 'throw-second' && n.shots - shotsAtStart >= 2) return Promise.reject(new Error('boom'));
    if (shotMode === 'hang-second' && n.shots - shotsAtStart >= 2) return new Promise(() => {});
    return realShot(...a);
  };
  chrome.scripting.executeScript = o => { if (o.func && o.func.name === 'ppList') n.lists++; if (o.func && o.func.name === 'ppMove') n.moves++; return realExec(o); };
  out.wrapped = chrome.tabs.captureVisibleTab !== realShot;
  const p1 = r => r.principles.find(p => p.rule_id === 'p1');
  const settled = what => until(() => S.view === 'result' && S.aiState === 'done' && !S.judging && !S.checking && !S.photoBusy && S.photo.state !== 'running', what);
  // "다시 확인"을 누르고 새 결과가 나올 때까지 (누른 직후에는 지난 결과가 아직 화면에 있어요)
  const recheck = async what => { const prev = S.res; $('edit').click(); await until(() => S.res !== prev, what + ' (새 결과)'); await settled(what); };
  const snap = async () => {
    const now = await page();
    return { photo: S.photo.state, skipped: S.photo.skipped || [], base: p1(S.res.result).status, shown: p1(shownResult()).status,
      note: p1(shownResult()).note, hint: $('photo-hint') ? $('photo-hint').textContent : null, msg: $('photo-msg') ? $('photo-msg').textContent : null,
      cut: $('photo-cut') ? $('photo-cut').textContent : null, summary: $('summary').textContent, n: { ...n }, kept: PromPatchPhotos.kept(),
      y: now.y, left: now.left, same: now.y === 180 && now.hash === base.hash && !now.left.length, server: await counts() };
  };
  await PromPatchVault.load();
  render();
  out.onboardPhoto = $('onboard-photo') ? $('onboard-photo').textContent : null;
  // 아래 막대의 "가이드 지켰는지 점검하기"(편집 중인 글을 읽은 뒤) → 동의 창 (2026-12-04. 고르는 창은 2026-12-07에 없앴어요)
  // 동의 창을 취소하면 입력 화면에 남아요 (적은 가이드는 그대로)
  const toInput = () => { if (S.view !== 'input' && $('back-input')) $('back-input').click(); };
  const consent = async () => { toInput(); $('choose-check').click(); await until(() => $('use-ai'), '동의 창'); };
  $('guide').value = DATA.guide; $('guide').dispatchEvent(new Event('input'));      // 가이드가 있어야 동의 창이 떠요
  await consent();
  out.switchText = $('use-ai').closest('label').textContent;
  $('check-cancel').click();
  out.cancelView = S.view;
  toInput();
  await setBase();

  // 1. AI 확인을 끈 채로 점검: 찍기 0번, 사진 자리도 읽지 않아요
  out.steps.push('off');
  $('guide').value = DATA.guide; $('guide').dispatchEvent(new Event('input'));
  await consent();
  if ($('use-ai').checked) $('use-ai').click();      // 동의 창에서 끄고 점검해요
  $('check-go').click();
  await settled('끈 채로 점검');
  out.off = await snap();
  out.request = S.res.request;

  // 2. AI 확인을 켜고 다시 확인: 코드 결과가 먼저 나오고, 사진 결과가 뒤에 붙어요
  out.steps.push('on');
  S.ai = true;
  await recheck('켜고 점검');
  out.on = await snap();
  out.subject = shownResult().results.filter(r => String(r.note).includes('가이드가 말한 사진')).map(r => [r.status, r.note]);
  out.tips = (shownResult().tips || []).filter(t => String(t.kind).startsWith('photo_')).map(t => [t.kind, t.note]);
  out.tipShown = !!document.querySelector('[data-tip="photo-face"]');
  out.baseTips = (S.res.result.tips || []).filter(t => String(t.kind).startsWith('photo_')).length;

  // 3. 같은 글로 다시 확인: 다시 찍지도 AI에 묻지도 않아요
  out.steps.push('again');
  await recheck('같은 글 다시');
  out.again = await snap();

  // 4. 같은 자리의 사진을 다른 사진으로 바꾸고 다시 확인: 바꾼 사진만 다시 찍어요 (블로거가 글을 고친 것을 흉내 내요)
  out.steps.push('replace');
  await inPage(() => { const img = document.querySelectorAll('img.se-image-resource')[0]; img.setAttribute('src', '/harness/photo/photo-plate.jpg?v=1'); img.setAttribute('height', '400'); });
  await setBase();
  await recheck('사진 교체');
  out.replaced = await snap();
  // 5. 사진을 하나 더 넣고 다시 확인: 새 사진만 찍어요
  out.steps.push('add');
  await inPage(() => {
    const last = [...document.querySelectorAll('.se-main-container .se-component.se-image')].pop(), more = last.cloneNode(true), img = more.querySelector('img');
    img.setAttribute('src', '/harness/photo/photo-plain.jpg?v=more'); img.setAttribute('width', '640'); img.setAttribute('height', '480');
    last.after(more);
  });
  await sleep(300);
  await setBase();
  await recheck('사진 추가');
  out.added = await snap();
  // 6. 사진을 하나 빼고 다시 확인: 찍지 않고, 뺀 사진은 버려요
  out.steps.push('remove');
  await inPage(() => [...document.querySelectorAll('img.se-image-resource')].find(i => i.getAttribute('src').includes('photo-face')).closest('.se-component').remove());
  await setBase();
  await recheck('사진 삭제');
  out.removed = await snap();
  // 7. 가이드만 바꾸고 점검: 찍지 않고, 1차(사진만 보는 답)는 다시 묻지 않아요
  out.steps.push('guide');
  show('input', 'guide');
  $('guide').value = DATA.guide2; $('guide').dispatchEvent(new Event('input'));
  const guide2 = DATA.guide2.replace(/\r\n?/g, '\n');
  await consent();
  $('check-go').click();                               // 켠 채로 점검 시작
  await until(() => S.view === 'result' && S.readGuide === guide2 && S.aiState === 'done', '새 가이드로 점검');
  await settled('가이드만 변경');
  out.guide = await snap();
  out.guideAi = S.ai;

  // 8. AI 확인을 끄면 지금과 같아요: 찍기 0번, 사진 결과는 붙이지 않아요
  out.steps.push('off-again');
  S.ai = false;
  await recheck('다시 끔');
  await sleep(300);
  out.offAgain = { ...(await snap()), identical: JSON.stringify(shownResult()) === JSON.stringify(S.res.result) };

  // 9. 권한이 없을 때 (새 사진이 있어서 찍어야 할 때): 화면을 움직이지 않고 안내 한 줄만. 코드 결과는 그대로
  out.steps.push('no-permission');
  await goTo(2);
  S.ai = true; shotMode = 'no-permission';
  await recheck('권한 없음');
  out.noPermission = await snap();
  PromPatchPhotos.onIcon(tab.id + 999);                     // 다른 탭에서 누른 아이콘은 상관없어요
  await sleep(300);
  out.wrongTab = S.photo.state;
  // 10. 아이콘을 누르면 사진 확인만 이어서 돌아요 (background.js가 보내는 신호를 그대로 흉내 내요)
  out.steps.push('icon');
  shotMode = 'real';
  PromPatchPhotos.onIcon(tab.id);
  await settled('아이콘 뒤');
  out.icon = await snap();

  // 11. 사진이 정한 수를 넘으면 앞의 것만 보고, 그렇다고 한 줄로 알려요 (시험에서는 한도를 3장으로 낮춰요. 평소에는 40장)
  out.steps.push('cut');
  PromPatchPhotos.LIMITS.pictures = 3;
  await recheck('한도를 넘음');
  out.cut = await snap();
  PromPatchPhotos.LIMITS.pictures = 40;

  // 12. 찍다가 오류가 나면: 한 줄만 보이고, 스크롤은 제자리로, 코드 결과는 그대로
  out.steps.push('throw');
  await goTo(3);
  shotMode = 'throw-second'; shotsAtStart = n.shots;
  await recheck('찍다가 오류');
  out.thrown = await snap();
  // 13. 찍기가 멈춰 버리면: 정한 시간 뒤에 그만두고 제자리로
  out.steps.push('hang');
  await goTo(4);
  PromPatchPhotos.LIMITS.step = 1500;
  shotMode = 'hang-second'; shotsAtStart = n.shots;
  await recheck('찍기가 멈춤');
  out.hung = await snap();
  PromPatchPhotos.LIMITS.step = 8000;
  // 14. 찍는 동안 블로거가 글을 치면 바로 멈춰요 (되돌리지 않아요)
  out.steps.push('typing');
  await goTo(5);
  shotMode = 'real';
  let moves = n.moves;
  $('edit').click();
  await until(() => n.moves > moves, '움직이기 시작');
  await inPage(() => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' })));
  await settled('글을 침');
  out.typed = await snap();
  // 15. 찍는 동안 탭이 바뀌면 멈춰요 (다른 탭을 찍지 않아요)
  out.steps.push('tab');
  await goTo(6);
  moves = n.moves;
  $('edit').click();
  await until(() => n.moves > moves, '움직이기 시작');
  await chrome.tabs.update(self.id, { active: true });
  await settled('탭이 바뀜');
  out.switched = await snap();
  await report(out);
 } catch (why) {
  await report({ ...out, harnessError: String(why && why.stack || why) });
 }
})();
"""


def jpeg_size(data: bytes) -> tuple[int, int]:
    """JPEG의 (가로, 세로). 시험에서 보낸 사진의 크기를 보려고요."""
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 if marker in (0x01, 0xFF) or 0xD0 <= marker <= 0xD9 else 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return 0, 0


class InBrowserPhotos(unittest.TestCase):
    def test_photo_check_in_a_made_up_editor(self):
        """지어낸 글쓰기 화면에서 사진 확인을 끝까지: 켰을 때만 찍고, 코드 결과는 그대로 두고, 실패해도 제자리로 돌아와요."""
        browser = find_browser()
        if not browser:
            self.skipTest("엣지나 크로미움을 찾지 못했어요. EDGE 환경 변수에 경로를 넣으면 돌려요")
        try:
            import uvicorn
            from starlette.applications import Starlette
            from starlette.responses import FileResponse, HTMLResponse, JSONResponse
            from starlette.routing import Mount, Route
            from packages.extractor import extract as ai_extract, judge as ai_judge, photos as ai_photos
            from apps.api import server
            from tests.api.test_server import fake_judge, fake_llm, keys_off, reader_faked, text
        except ImportError:
            self.skipTest("서버 패키지가 없어요 (pip install -r apps/api/requirements.txt)")
        ext_id = "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(base64.b64decode(TEST_KEY)).hexdigest()[:32])
        asked, hits = [], collections.Counter()

        def fake_photos(request):
            """사진 확인 자리의 가짜 AI. 받은 번호표와 사진 크기를 적어 두고, 정해 둔 답을 돌려줘요."""
            content = request["messages"][0]["content"]
            schema = request["output_config"]["format"]["schema"]
            stage = "find" if schema is ai_photos.FIND_SCHEMA else "read" if schema is ai_photos.READ_SCHEMA else "show"
            asked.append({"stage": stage, "labels": [b["text"] for b in content if b["type"] == "text" and b["text"].startswith("그림 ")],
                          "sizes": [jpeg_size(base64.b64decode(b["source"]["data"])) for b in content if b["type"] == "image"]})
            usage = {"input_tokens": 900, "output_tokens": 30}
            if stage == "find":
                return {"text": [1, 3, 5], "disclosure": [1, 3], "face": [4], "plate": []}, usage
            if stage == "read":
                return {"items": [{"n": 1, "text": "협찬 제공받았어요", "legible": "clear"},
                                  {"n": 3, "text": "소정의 원고료를 지원받았어요", "legible": "clear"},
                                  {"n": 5, "text": "시험카페", "legible": "clear"}]}, usage
            ids = re.findall(r'"id": "([^"]+)"', content[-1]["text"])
            return {"items": [{"id": i, "pictures": [2]} for i in ids]}, usage

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                mock.patch.object(ai_extract, "call_llm", fake_llm), mock.patch.object(ai_judge, "call_llm", fake_judge), \
                mock.patch.object(ai_photos, "call_llm", fake_photos), mock.patch.object(server, "limiters", server.new_limiters()), keys_off(), \
                mock.patch.object(server, "EXTRACT_PER_IP", 1000), reader_faked():
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            shipped = json.loads((make.build(f"http://127.0.0.1:{port}", Path(tmp) / "dist").with_suffix("") / "manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn("<all_urls>", json.dumps(shipped))               # 만든 것 그대로에는 모든 사이트 권한이 없어요
            out = Path(tmp) / "dist" / make.NAME
            # 자동 시험은 확장 아이콘을 누를 수 없어서 activeTab을 받을 수 없어요. 이 시험 안에서만 모든 사이트 권한을 더해요
            (out / "manifest.json").write_text(json.dumps({**shipped, "key": TEST_KEY, "host_permissions": shipped["host_permissions"] + ["<all_urls>"]}),
                                               encoding="utf-8")
            (out / "harness-data.js").write_text("const DATA = " + json.dumps({"guide": text("samples", "guide-sample.md"), "guide2": text("samples", "guide-sample-2.md")}, ensure_ascii=False) + ";",
                                                 encoding="utf-8")
            (out / "harness.js").write_text(PHOTO_HARNESS, encoding="utf-8")
            page = (out / "panel.html").read_text(encoding="utf-8")
            (out / "panel.html").write_text(page.replace(
                "</body>", '<script src="harness-data.js"></script><script src="harness.js"></script></body>'), encoding="utf-8")
            box, arrived = {}, threading.Event()

            async def harness_out(request):
                box["got"] = await request.json()
                arrived.set()
                return JSONResponse({"ok": True})

            async def editor(request):
                return HTMLResponse(EDITOR_PAGE.replace("{v}", re.sub(r"\D", "", request.query_params.get("v", "1")) or "1"))

            async def photo(request):
                name = request.path_params["name"]
                if name not in PHOTO_NAMES:
                    return JSONResponse({"error": "없는 사진"}, status_code=404)
                return FileResponse(ROOT / "samples" / "photos" / name, media_type="image/jpeg")

            async def count(request):
                return JSONResponse({"extract": fake_llm.calls, "judge": fake_judge.calls, "photos": len(asked), "check": hits["/api/check"],
                                     "photo_posts": hits["/api/photos"]})

            async def counted(scope, receive, send):
                if scope["type"] == "http":
                    hits[scope["path"]] += 1
                await server.app(scope, receive, send)

            app = Starlette(routes=[Route("/api/harness-out", harness_out, methods=["POST"]), Route("/api/harness-count", count),
                                    Route("/harness/editor", editor), Route("/harness/photo/{name}", photo), Mount("/", app=counted)])
            live = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
            thread = threading.Thread(target=live.run, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if live.started:
                        break
                    time.sleep(0.05)
                self.assertTrue(live.started, "서버가 뜨지 않았어요")
                shown = run_until(browser, Path(tmp) / "profile", out, ext_id, "panel.html", arrived, wait=240)
            finally:
                live.should_exit = True
                thread.join(timeout=10)
        self.assertIn("got", box, "확장 화면에서 시험 결과가 오지 않았어요 (확장을 못 불러왔거나 스크립트 오류): " + shown[-800:])
        got = box["got"]
        if "harnessError" in got:                                          # 시험 코드가 멈춘 곳과 그때까지 온 단계
            self.fail(f"{got['harnessError']} (단계: {got.get('steps')})")
        self.assertTrue(got["wrapped"])
        # 확장에서는 동의 창의 스위치에 사진이 간다고 적혀 있어요. 사용 가이드(첫 사용 안내)는 가렸어요 (12/5 카티 결정)
        self.assertIn("켜면 내 글과 글 속 사진이 AI 서비스(Anthropic)로 전송돼요. 사진 속 협찬 표시도 함께 확인해요.", got["switchText"])
        self.assertEqual(got["cancelView"], "input")                          # 동의 창을 취소하면 입력 화면에 남아요 (2026-12-06: 고르기는 창이에요)
        self.assertIsNone(got["onboardPhoto"])
        calls = lambda a, b: asked[a["server"]["photos"]:b["server"]["photos"]]      # 두 단계 사이에 AI에 물은 것
        stages = lambda a, b: [c["stage"] for c in calls(a, b)]
        shots = lambda a, b: b["n"]["shots"] - a["n"]["shots"]
        moves = lambda a, b: b["n"]["moves"] - a["n"]["moves"]

        # 1. AI 확인을 끄면: 찍기 0번, 사진 자리도 읽지 않고, 사진 요청도 0번. 코드 결과는 그대로 나와요
        off = got["off"]
        self.assertEqual((off["photo"], off["n"], off["server"]["photos"], off["server"]["photo_posts"]), ("idle", {"shots": 0, "lists": 0, "moves": 0}, 0, 0))
        self.assertEqual((got["request"]["photo_count"], off["base"], off["shown"], off["same"]), (4, "missing", "missing", True))

        # 2. 켜면: 사진 다섯(스티커 1 + 사진 4)을 찍어 묻고, 협찬 카드는 "직접 볼 것"까지만 바뀌어요. 코드 결과(base)는 그대로예요
        on = got["on"]
        self.assertEqual((on["photo"], on["skipped"], on["base"], on["shown"], on["kept"]), ("done", [], "missing", "hold", 5), on)
        self.assertTrue(on["note"].startswith("AI 참고: 1번째 그림에 협찬 표시가 보여요. 또렷하게 보이는지 직접 확인해 주세요"), on["note"])
        self.assertTrue(on["same"])                                             # 화면은 제자리로, 요소는 그대로, 남긴 것 없음
        self.assertGreaterEqual(moves(off, on), 5)
        self.assertEqual(stages(off, on), ["find", "read", "show"])
        find, read_again, show = calls(off, on)
        self.assertEqual(find["labels"], ["그림 1 (스티커)", "그림 2 (사진)", "그림 3 (사진)", "그림 4 (사진)", "그림 5 (사진)"])
        self.assertEqual(read_again["labels"], ["그림 1 (스티커)", "그림 3 (사진)", "그림 5 (사진)"])      # 걸린 것만 다시 봐요
        self.assertEqual(show["labels"], ["그림 2 (사진)", "그림 3 (사진)", "그림 4 (사진)", "그림 5 (사진)"])   # 사진 내용 항목은 사진만
        for call, edge in ((find, 256), (read_again, 1024), (show, 512)):
            for w, h in call["sizes"]:
                self.assertTrue(0 < max(w, h) <= edge, (call["stage"], w, h))
        self.assertEqual(find["sizes"][1], (256, 192))
        tall_w, tall_h = find["sizes"][2]
        self.assertAlmostEqual(tall_h / tall_w, 2.5, delta=0.15)                # 창보다 긴 사진도 나눠 찍어 통째로 보내요
        self.assertEqual(len(got["subject"]), 1)
        self.assertEqual(got["subject"][0][0], "hold")                          # 사진 내용 항목도 AI만으로 잘 지킨 것이 되지 않아요
        self.assertIn("1장 있어요 (2번째 그림). 맞는지 사진을 보고 직접 확인해 주세요", got["subject"][0][1])
        self.assertIsNone(on["cut"])                                            # 40장을 넘지 않으면 줄이 없어요
        self.assertEqual([t[0] for t in got["tips"]], ["photo_face"])
        self.assertIn("4번째 그림에 얼굴이 보여요", got["tips"][0][1])
        self.assertTrue(got["tipShown"])
        self.assertEqual(got["baseTips"], 0)

        # 3. 같은 글로 다시 확인: 다시 찍지도, AI에 다시 묻지도 않아요
        again = got["again"]
        self.assertEqual((again["photo"], again["shown"], shots(on, again), moves(on, again), stages(on, again)), ("done", "hold", 0, 0, []))

        # 4. 같은 자리의 사진을 다른 사진으로 바꾸면: 그 사진만 다시 찍고(나머지는 찍어 둔 것), AI에는 새 사진으로 다시 물어요
        replaced = got["replaced"]
        self.assertEqual((replaced["photo"], replaced["shown"], replaced["same"], replaced["kept"]), ("done", "hold", True, 5), replaced)
        self.assertTrue(1 <= moves(again, replaced) <= 3, moves(again, replaced))                # 한 장만 (가려지면 세 번까지)
        self.assertEqual(shots(again, replaced), moves(again, replaced) + 1)                     # 권한을 보려고 찍는 한 번 + 그 사진
        self.assertEqual(stages(again, replaced), ["find", "read", "show"])
        refound = calls(again, replaced)[0]
        self.assertEqual(len(refound["labels"]), 5)
        self.assertEqual(refound["sizes"][1], (256, 160))                                        # 2번째 자리에 바꾼 사진이 갔어요 (예전 사진은 256x192)
        self.assertEqual([refound["sizes"][i] for i in (0, 2, 3, 4)], [find["sizes"][i] for i in (0, 2, 3, 4)])

        # 5. 사진을 하나 더 넣으면: 새 사진만 찍어요
        added = got["added"]
        self.assertEqual((added["photo"], added["same"], added["kept"]), ("done", True, 6), added)
        self.assertTrue(1 <= moves(replaced, added) <= 3, moves(replaced, added))
        self.assertEqual(stages(replaced, added), ["find", "read", "show"])
        self.assertEqual(len(calls(replaced, added)[0]["labels"]), 6)
        self.assertEqual(calls(replaced, added)[0]["sizes"][5], (256, 192))

        # 6. 사진을 하나 빼면: 찍지 않고(화면도 안 움직여요), 뺀 사진은 버리고, 남은 사진으로 다시 물어요
        removed = got["removed"]
        self.assertEqual((removed["photo"], removed["same"], removed["kept"]), ("done", True, 5), removed)
        self.assertEqual((shots(added, removed), moves(added, removed)), (0, 0))
        self.assertEqual(stages(added, removed), ["find", "read", "show"])
        self.assertEqual(len(calls(added, removed)[0]["labels"]), 5)

        # 7. 가이드만 바꾸면: 찍지 않고, 사진만 보는 1차는 다시 묻지 않아요. 사진 내용 항목은 새 가이드로 다시 물어요
        guide = got["guide"]
        self.assertTrue(got["guideAi"])
        self.assertEqual((guide["photo"], guide["same"], shots(removed, guide), moves(removed, guide)), ("done", True, 0, 0), guide)
        self.assertIn("show", stages(removed, guide))
        self.assertNotIn("find", stages(removed, guide))
        self.assertEqual(guide["server"]["extract"], removed["server"]["extract"] + 1)           # 가이드는 새로 읽었어요

        # 8. 끄면 지금과 같아요: 사진 결과를 붙이지 않고, 찍지도 읽지도 묻지도 않아요
        off_again = got["offAgain"]
        self.assertEqual((off_again["photo"], off_again["shown"], off_again["identical"]), ("idle", "missing", True))
        self.assertEqual((off_again["n"], stages(guide, off_again)), (guide["n"], []))

        # 9. 권한이 없으면(새 사진이 있어 찍어야 할 때): 한 번 찍어 보기만 하고(실패), 화면을 움직이지 않고, 안내 한 줄. 코드 결과는 그대로
        no = got["noPermission"]
        self.assertEqual((no["photo"], no["hint"], no["msg"]), ("need-icon", "사진까지 확인하려면 주소창 옆 PromPatch 아이콘을 한 번 눌러 주세요.", None))
        self.assertEqual((shots(off_again, no), moves(off_again, no), stages(off_again, no)), (1, 0, []))
        self.assertEqual((no["base"], no["shown"], no["same"]), ("missing", "missing", True))
        self.assertEqual(got["wrongTab"], "need-icon")
        # 10. 아이콘을 누르면 사진 확인만 이어서: 가이드 읽기·글의 AI 확인·점검은 다시 돌지 않아요
        icon = got["icon"]
        self.assertEqual((icon["photo"], icon["shown"], icon["hint"], icon["same"]), ("done", "hold", None, True))
        for key in ("extract", "judge", "check"):
            self.assertEqual(icon["server"][key], no["server"][key], key)
        self.assertEqual(stages(no, icon)[0], "find")
        self.assertGreaterEqual(moves(no, icon), 5)                              # 새 사진 다섯을 이제 찍어요

        # 11. 사진이 한도를 넘으면 앞의 것만 묻고, 한 줄로 알려요 (시험에서는 한도 3장)
        cut = got["cut"]
        self.assertEqual((cut["photo"], cut["cut"]), ("done", "앞의 사진 3장만 확인했어요."))
        self.assertEqual(calls(icon, cut)[0]["labels"], ["그림 1 (스티커)", "그림 2 (사진)", "그림 3 (사진)"])

        # 12·13. 찍다가 오류가 나거나 멈춰 버려도: 한 줄만 보이고, 스크롤은 제자리로, 코드 결과는 그대로
        for step in (got["thrown"], got["hung"]):
            self.assertEqual((step["photo"], step["msg"], step["hint"]), ("failed", "사진은 확인하지 못했어요", None), step)
            self.assertEqual((step["base"], step["shown"]), ("missing", "missing"))
            self.assertRegex(step["summary"], r"^고칠 것 \d+개 · 직접 볼 것 \d+개 · 잘 지킨 것 \d+개")
            self.assertTrue(step["same"])
            self.assertEqual(step["server"]["photos"], cut["server"]["photos"])     # 사진을 못 찍었으면 AI에 묻지 않아요
        # 14. 찍는 동안 글을 치면 멈춰요. 블로거가 움직인 화면은 되돌리지 않고, 남긴 것은 없어요
        typed = got["typed"]
        self.assertEqual((typed["photo"], typed["msg"], typed["left"], typed["server"]["photos"]),
                         ("failed", "사진은 확인하지 못했어요", [], cut["server"]["photos"]))
        self.assertNotEqual(typed["y"], 180)
        # 15. 찍는 동안 탭이 바뀌면 멈춰요 (다른 탭을 찍어 보내지 않아요). 블로거가 움직인 것이 아니라서 스크롤은 되돌려요
        switched = got["switched"]
        self.assertEqual((switched["photo"], switched["same"], switched["server"]["photos"]), ("failed", True, cut["server"]["photos"]))


# 모든 사진이 같이 쓰는 임시 그림 (1x1). 늦게 불러오기를 흉내 내요
BLANK = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw=="


def editor_page(*pictures: tuple[str, str]) -> str:
    """지어낸 글쓰기 화면: 사진 블록만 있어요. pictures는 (사진 요소의 속성, 감싼 요소의 속성)이에요."""
    blocks = "".join(f'<div class="se-component se-image"><div class="se-module se-module-image"{wrap}>'
                     f'<img class="se-image-resource" {attrs} width="300" height="200"></div></div>' for attrs, wrap in pictures)
    return f'<div class="__se-unit"></div><div class="se-main-container">{blocks}</div>'


class PhotoMarks(unittest.TestCase):
    def test_different_pictures_behind_one_placeholder_are_told_apart(self):
        """같은 사진인지 알아보는 표시(ppList의 id): 진짜 주소가 없는 임시 그림끼리는 같은 사진으로 묶지 않아요."""
        browser = find_browser()
        if not browser:
            self.skipTest("엣지나 크로미움을 찾지 못했어요. EDGE 환경 변수에 경로를 넣으면 돌려요")
        a, b = "https://example.invalid/photo-a.jpg", "https://example.invalid/photo-b.jpg"
        wrap = lambda src: f" data-linkdata='{{\"src\":\"{src}\"}}'"
        cases = {
            "real": editor_page((f'src="{a}"', ""), (f'src="{b}"', "")),
            "lazy": editor_page((f'src="{BLANK}" data-lazy-src="{a}"', ""), (f'src="{BLANK}" data-lazy-src="{b}"', "")),
            "other_attr": editor_page((f'src="{BLANK}" data-original="{a}"', ""), (f'src="{BLANK}" data-original="{b}"', "")),
            "wrapper": editor_page((f'src="{BLANK}"', wrap(a)), (f'src="{BLANK}"', wrap(b))),
            "bare": editor_page((f'src="{BLANK}"', ""), (f'src="{BLANK}"', "")),              # 가를 것이 자리뿐인 경우
            "swapped": editor_page((f'src="{BLANK}" data-original="{a}"', ""), (f'src="{BLANK}" data-original="{a}"', "")),
            "twice": editor_page((f'src="{a}"', ""), (f'src="{a}"', "")),                   # 같은 사진을 두 번 넣음
            "selected": editor_page((f'src="{BLANK}" data-original="{a}" class="se-is-selected" style="outline:1px"', ""),
                                    (f'src="{BLANK}" data-original="{b}"', "")),
            "one": editor_page((f'src="{BLANK}"', ""), (f'src="{a}"', "")),
        }
        capture = read("capture.js")
        pp_list = capture[capture.index("function ppList()"):capture.index("// 찍기 전에:")]
        script = ("const SRC = " + json.dumps(pp_list) + "; const CASES = " + json.dumps(cases) + ";\n"
                  "(async () => { const out = {};\n"
                  " for (const [name, body] of Object.entries(CASES)) {\n"
                  "  const f = document.createElement('iframe'); f.srcdoc = '<!doctype html><body>' + body; document.body.append(f);\n"
                  "  await new Promise(r => f.onload = r);\n"
                  "  out[name] = f.contentWindow.eval(SRC + '; ppList()').map(t => t.id);\n"
                  " }\n"
                  " document.getElementById('out').textContent = JSON.stringify(out); })();")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            page = Path(tmp) / "marks.html"
            page.write_text(f'<!doctype html><meta charset="utf-8"><body><pre id="out"></pre><script>{script}</script>', encoding="utf-8")
            done = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}/profile",
                                   "--virtual-time-budget=4000", "--dump-dom", page.as_uri()], capture_output=True, timeout=120)
        found = re.search(r'<pre id="out">(\{.*?\})</pre>', done.stdout.decode("utf-8", "replace"), re.S)
        self.assertTrue(found, "브라우저에서 결과를 받지 못했어요")
        got = json.loads(found.group(1).replace("&quot;", '"').replace("&amp;", "&"))
        for name in ("real", "lazy", "other_attr", "wrapper", "bare", "selected", "one"):
            self.assertNotEqual(got[name][0], got[name][1], name)               # 서로 다른 사진은 표시가 달라요
        self.assertEqual(got["twice"][0], got["twice"][1])                      # 진짜 주소가 같으면 같은 사진이에요 (한 번만 찍어요)
        # 임시 그림 아래의 사진을 같은 자리에서 바꾸면 표시가 바뀌어요 (예전에 찍은 것을 다시 쓰지 않아요)
        self.assertNotEqual(got["other_attr"][1], got["swapped"][1])
        self.assertEqual(got["other_attr"][0], got["swapped"][0])               # 바꾸지 않은 사진은 그대로예요
        # 고르기만 해서 class, style이 바뀐 것은 같은 사진이에요
        self.assertEqual(got["selected"][0], got["other_attr"][0])
        # 진짜 주소가 있는 사진과 늦게 불러오기의 진짜 주소가 여섯 속성에 있는 사진은 예전과 같은 방식이에요 (주소만으로 알아봐요)
        self.assertEqual(got["real"][0], got["twice"][0])
        code = re.sub(r"//.*", "", pp_list)
        self.assertIn("const placeholder = el => !WHERE.some(name => { const v = (el.getAttribute(name) || '').trim(); return v && !/^(data|about):/i.test(v); });", code)
        self.assertIn("id: mark(same(i) ? `${address[i]}|${around(el)}|${i}` : address[i]),", code)


class PanelLooks(unittest.TestCase):
    """2026-12-02 카티 결정: 확장 패널도 웹의 새 디자인(짙은 초록 계열, 흰 둥근 카드)으로. 기능·차례·문구는 그대로예요."""

    def test_panel_has_the_web_colours_without_the_web_shell(self):
        css, web = read("panel.css"), (ROOT / "apps/web-legacy" / "web.css").read_text(encoding="utf-8")
        value = lambda text, name: re.search(rf"--{name}: ([^;]+);", text).group(1)
        for name in ("c-bg", "c-surface", "c-field", "c-sunken", "c-line", "c-line-strong", "c-text", "c-text-2", "c-text-3",
                     "c-brand", "c-brand-hover", "c-brand-press", "c-brand-wash", "r-sm", "r-md", "shadow-1"):
            self.assertEqual(value(css, name), value(web, name), name)            # 웹과 같은 값
        page = read("panel.html")
        self.assertEqual(re.findall(r'<link rel="stylesheet" href="([^"]+)">', page), ["style.css", "panel.css"])
        for name in ("web.js", "web.css"):                                         # 웹 화면 틀은 패널에 없어요 (머리·꼬리·좁은 화면 규칙이 패널 모양을 바꿔요)
            self.assertNotIn(name, page)
            self.assertNotIn(name, read("make.py"))
        self.assertNotIn("url(", css)
        self.assertNotIn("display: none", css)                                     # 모양만 바꾸고 아무것도 숨기지 않아요


if __name__ == "__main__":
    unittest.main()
