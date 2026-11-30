"""크롬 확장 시험. 저장소 맨 위 폴더에서: python -m unittest extension.test_extension

- 만들기(make.py): 권한이 딱 다섯인지, 화면 파일이 fe/와 같은지, 서버 주소가 한 곳에서 다 바뀌는지.
- 지키는 선: 누를 때만 읽는지(늘 넣어 두는 코드 없음), 읽기만 하는지, 내 글을 저장하지 않는지.
- 캠페인 보관함: 가이드와 읽은 항목만 확장 안에 두는지, 다시 열어도 남는지, 지울 날이 지나면 지워지는지.
- 말투 카드: 본인 글 화면에서만 읽기가 켜지는지, 원문은 저장하지 않고 카드만 두는지.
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


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.zip = make.build("https://check.example.com/prod/", Path(cls.tmp.name), plan=make.plan_config(Path(cls.tmp.name) / "none.json"))
        cls.out = cls.zip.with_suffix("")
        cls.manifest = json.loads((cls.out / "manifest.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_permissions_are_exactly_five(self):
        self.assertEqual(self.manifest["permissions"], ["sidePanel", "scripting", "storage"])
        self.assertEqual(self.manifest["host_permissions"], ["https://blog.naver.com/*", "https://check.example.com/*"])
        for more in ("optional_permissions", "optional_host_permissions", "content_scripts", "externally_connectable", "web_accessible_resources"):
            self.assertNotIn(more, self.manifest)
        self.assertEqual(self.manifest["manifest_version"], 3)

    def test_server_address_goes_everywhere_from_one_place(self):
        """--server 하나로 권한, 요청을 보낼 수 있는 곳, 화면이 부르는 주소가 함께 바뀌어요. 주소 끝의 경로(/prod)는 남아요."""
        self.assertIn('const PROMPATCH_SERVER = "https://check.example.com/prod";', (self.out / "config.js").read_text(encoding="utf-8"))
        self.assertIn("connect-src https://check.example.com;", self.manifest["content_security_policy"]["extension_pages"])
        self.assertIn("default-src 'none'; script-src 'self';", self.manifest["content_security_policy"]["extension_pages"])
        self.assertIn('const PROMPATCH_PLAN = {"free_ai_drafts": null};', (self.out / "config.js").read_text(encoding="utf-8"))   # 설정 파일이 없으면 제한 없음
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

    def test_vault_keeps_the_guide_only_and_never_the_post(self):
        """캠페인 보관함은 확장 저장소만 쓰고, 내 글을 받지도 저장하지도 않아요. 화면 상태(S)를 직접 만지지 않아요."""
        code = re.sub(r"//.*", "", read("vault.js"))
        self.assertEqual(sorted(set(re.findall(r"chrome\.[\w.]+", code))), ["chrome.storage.local.get", "chrome.storage.local.set"])
        for word in ("draft", "request", "localStorage", "sessionStorage", "indexedDB", "document.cookie", "fetch(", "XMLHttpRequest",
                     "sendBeacon", "WebSocket", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertIsNone(re.search(r"\bS\.", code))
        app = (ROOT / "fe" / "app.js").read_text(encoding="utf-8")
        saved = app[app.index("const savedNow"):app.index("function keepLast")]            # 보관함에 넘기는 것: 가이드 쪽 값뿐이에요
        self.assertEqual(sorted(set(re.findall(r"S\.(\w+)", saved))), ["aiState", "edits", "form", "gone", "last", "original", "readGuide"])

    def test_voice_card_reads_own_posts_only_and_keeps_the_card_only(self):
        """말투 카드: 누를 때만, 본인 글 화면만 읽고, 원문을 서버로 보내거나 저장하지 않아요. 저장하는 것은 카드와 내 블로그 아이디뿐이에요."""
        code = re.sub(r"//.*", "", read("voice.js"))
        self.assertEqual(sorted(set(re.findall(r"chrome\.[\w.]+", code))), [
            "chrome.scripting.executeScript", "chrome.storage.local.get", "chrome.storage.local.set",
            "chrome.tabs.onActivated.addListener", "chrome.tabs.onUpdated.addListener", "chrome.tabs.query"])
        for word in ("fetch(", "Api.", "XMLHttpRequest", "sendBeacon", "WebSocket", "localStorage", "sessionStorage", "indexedDB", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertEqual(sorted(re.findall(r"storage\.local\.set\(\{ \[(\w+)\]: ([^}]+?) \}", code)),
                         [("KEY", "card"), ("KEY", "card"), ("KEY", "null"), ("ME", "{ blogId: id")])
        grab = code[code.index("function grabPost("):code.index("const PromPatchVoice")]
        self.assertEqual(sorted(set(re.findall(r"\.(\w+)\(", grab))), ["querySelector"])               # 찾기만 해요
        self.assertIn("'.se-viewer .se-main-container'", grab)
        self.assertEqual(code.count("executeScript"), 1)
        # 누른 그때 주소를 한 번 더 보고, 본인 글이 아니면 읽지 않아요 (읽는 코드는 그 확인 뒤에 있어요)
        read_here = code[code.index("async function readHere"):code.index("async function make")]
        self.assertLess(read_here.index("if (!here.can)"), read_here.index("executeScript"))
        self.assertIn("texts = [];", code[code.index("async function make"):code.index("async function drop")])   # 카드를 만들면 원문을 버려요

    def test_plan_keeps_paid_features_in_one_place_and_locks_nothing_yet(self):
        """무료·유료 틀: 유료 기능 목록은 한 파일에 있어요. 체험 횟수는 저장소 밖 설정 파일에서 읽고, 없으면 제한 없음이에요.
        지금은 잠그지 않고, 쓴 횟수만 확장 안에 숫자로 둬요."""
        plan = re.sub(r"//.*", "", read("plan.js"))
        self.assertIn("CONFIG.free_ai_drafts", plan)
        self.assertNotRegex(plan, r"FREE_AI_DRAFTS = \d")                       # 숫자 값은 저장소에 두지 않아요
        self.assertEqual(json.loads(read("plan.example.json")), {"free_ai_drafts": None})
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            conf = Path(tmp) / "plan.private.json"
            self.assertEqual(make.plan_config(conf), {"free_ai_drafts": None})  # 파일이 없으면 제한 없음
            for text, want in (('{"free_ai_drafts": ""}', None), ('{"free_ai_drafts": 3}', 3), ("{}", None)):
                conf.write_text(text, encoding="utf-8")
                self.assertEqual(make.plan_config(conf), {"free_ai_drafts": want}, text)
            for bad in ('{"free_ai_drafts": -1}', '{"free_ai_drafts": "2"}', '{"free_ai_drafts": true}'):
                conf.write_text(bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    make.plan_config(conf)
        self.assertEqual(subprocess.run(["git", "check-ignore", "-q", str(HERE / "plan.private.json")], cwd=ROOT).returncode, 0)
        self.assertIn("const PAID = ['ai_draft', 'ai_polish', 'ai_check'];", plan)
        self.assertIn("const ENFORCE = false;", plan)
        self.assertEqual(sorted(set(re.findall(r"chrome\.[\w.]+", plan))), ["chrome.storage.local.get", "chrome.storage.local.set"])
        self.assertEqual(re.findall(r"storage\.local\.set\(\{ \[KEY\]: ([^}]+\}) \}\)", plan), ["{ ai_draft: used }"])
        for word in ("fetch(", "Api.", "email", "localStorage"):
            self.assertNotIn(word, plan, word)
        app = (ROOT / "fe" / "app.js").read_text(encoding="utf-8")
        self.assertIn("PLAN && !PLAN.can('ai_check')", app)             # AI로 확인하기도 같은 곳에서 정해요
        self.assertIn("plan: PLAN", app)

    def test_words_follow_plain_words(self):
        page = read("panel.html")
        self.assertIn(NOTICE, page)
        shown = re.sub(r"<!--.*?-->|<[^>]+>", " ", page, flags=re.S) + " ".join(
            re.findall(r"['`]([^'`]*[가-힣][^'`]*)['`]", read("panel.js") + re.sub(r"//.*", "", read("vault.js") + read("voice.js") + (ROOT / "fe" / "draft.js").read_text(encoding="utf-8"))))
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
  const before = { draftBox: !!$('draft'), titleBox: !!$('post-title'), lead: document.querySelector('.lead').textContent };
  // 기다릴 때는 타이머 대신 서버의 /api/health를 불러요. 시험 브라우저는 가상 시간으로 돌아서 타이머는 바로 지나가 버리는데,
  // 확장 저장소와 서버 응답은 진짜 시간이 걸려요. 요청을 기다리는 동안에는 가상 시간이 멈춰요
  const tick = () => fetch(PROMPATCH_SERVER + '/api/health', { cache: 'no-store' }).then(() => {}, () => {});
  const settle = async ok => { for (let i = 0; i < 2000 && !ok(); i++) await tick(); };
  const pause = async () => { for (let i = 0; i < 40; i++) await tick(); };
  const during = async promise => { let done = false; promise.then(() => { done = true; }, () => { done = true; }); while (!done) await tick(); return promise; };
  const type = v => { $('guide').value = v; $('guide').dispatchEvent(new Event('input')); };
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
    cal: [...document.querySelectorAll('#vault-list [data-cal]')].map(a => [a.dataset.cal, a.getAttribute('download'), decodeURIComponent(a.getAttribute('href'))]) };
  // 보관함 2: 다른 가이드를 붙여 넣고 점검하면 그 캠페인도 들어가요 (가이드를 고치면 고른 캠페인이 풀려요)
  type(DATA.guide);
  vault.unpicked = S.campaign === null && !!$('vault-put');
  $('check').click();
  await settle(() => S.view === 'result' && ['done', 'failed'].includes(S.aiState) && S.campaign);
  const paste = Reader.fromPaste(DATA.body, '').request;
  const leftAtFirst = $('left-banner') && $('left-banner').textContent;
  const first = { view: S.view, ai: S.aiState, error: S.error, request: S.res && S.res.request, leftAtFirst,
    summary: $('summary') && $('summary').textContent, edit: $('edit') && $('edit').textContent };
  // 보관함 3: 저장된 것에는 내 글이 없어요. 패널을 닫았다 연 것처럼 저장소에서 다시 읽어 와요
  const all = await stored();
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
  $('check').click();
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
  // 말투 카드: 본인 글 화면인지는 주소로만 봐요. 붙여 넣은 글은 화면에 보이지 않고, 카드를 만들면 버려요
  // 지어낸 주소예요. 아이디 "me", "ot"는 두 글자라 진짜 네이버 아이디가 될 수 없어요 (주소는 조각을 이어 만들어요)
  const B = 'https://blog.naver.com', N = '/223000000001', post = B + '/me' + N;
  const voice = {
    states: [PromPatchVoice.state(post, null).can, PromPatchVoice.state(post, 'me').can,
      PromPatchVoice.state(B + '/PostView.naver?blogId=ME&logNo=223000000001', 'me').can,
      PromPatchVoice.state(B + '/ot' + N, 'me').can, PromPatchVoice.state(B + '/me', 'me').can,
      PromPatchVoice.state(B.replace('blog', 'm.blog') + '/me' + N, 'me').can, PromPatchVoice.state('https://example.invalid/me/1', 'me').can],
    other: PromPatchVoice.state(B + '/ot' + N, 'me').why,
    ids: [PromPatchVoice.blogIdOf(B + '/me/postwrite'), PromPatchVoice.blogIdOf(B + '/PostWriteForm.naver?blogId=me'),
      PromPatchVoice.blogIdOf(B + '/GoBlogWrite.naver')],
    grab: { viewer: !!grabPost(page(DATA.viewer)), editor: grabPost(page(DATA.title + DATA.body)), other: grabPost(page('<p>글</p>')) },
  };
  show('input');
  $('voice').open = true;
  voice.start = { read: $('voice-read').disabled, make: $('voice-make').disabled, why: $('voice-here').textContent };
  const pasteIn = text => {
    const dt = new DataTransfer();
    dt.setData('text/plain', text);
    $('voice-paste').dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  };
  pasteIn(DATA.voice[0]);
  voice.needAgree = [PromPatchVoice.pending(), $('voice-note').textContent];
  $('voice-agree').click();
  for (const t of DATA.voice) pasteIn(t);
  voice.pending = PromPatchVoice.pending();
  voice.shown = $('voice-paste').value;
  $('voice-make').click();
  await settle(() => PromPatchVoice.get());
  await pause();
  const kept = await during(chrome.storage.local.get(['pp.style', 'pp.me']));
  voice.card = kept['pp.style'];
  voice.me = kept['pp.me'] || null;
  voice.after = { pending: PromPatchVoice.pending(), summary: $('voice-summary') && $('voice-summary').textContent, open: $('voice').open };
  voice.leak = DATA.voice.join('\n').split('\n').map(l => l.trim()).filter(l => Array.from(l).length > 30).concat(DATA.voice.map(t => t.split('\n')[4]))
    .some(l => JSON.stringify(kept).includes(l));
  $('voice-opening').value = '안녕하세요 시험이에요';
  $('voice-phrases').value = '진짜, 완전, ' + '가'.repeat(20);
  $('voice-save').click();
  await pause();
  voice.edited = (await during(chrome.storage.local.get('pp.style')))['pp.style'];
  // 초안 틀 잡기: 캠페인을 고르면 나와요. 메모를 적고 누르면 뼈대와 "복사 (빈칸 N개)"가 보여요. AI를 부르지 않아요
  const draft = { hidden: !$('draft-box') };
  document.querySelector('#vault-list .vault-name').click();
  $('draft-box').open = true;
  draft.aiOn = !!$('draft-ai') && !$('draft-ban') && !$('draft-ai').disabled;
  draft.aiHelp = $('draft-ai-help').textContent;
  const fill = (id, v) => { $(id).value = v; $(id).dispatchEvent(new Event('input')); };
  fill('memo-what', '시험 음료를 마심');
  fill('memo-good', '향이 진했음');
  fill('memo-photo', '컵\n자리');
  $('draft-make').click();
  draft.text = $('draft-text').textContent;
  draft.copy = $('draft-copy').textContent;
  draft.note = $('draft-out').textContent;
  draft.open = $('draft-box').open;
  // AI 말투 초안: 누를 때만 서버로 보내요. 메모에 없는 내용으로 본 문장은 노란색이고, "통과" 대신 진행 한 줄이 나와요
  $('draft-ai').click();
  await pause();
  // AI 기본법: 처음 누르면 생성형 AI로 만든다고 먼저 알려요. "알겠어요"를 누르면 기억하고 그때 초안을 만들어요
  draft.notice = { text: $('ai-notice') && $('ai-notice').textContent, made: !!$('draft-out') && $('draft-out').dataset.kind === 'ai' };
  $('ai-notice-ok').click();
  await settle(() => ($('draft-progress') || $('draft-fail')) && !$('draft-busy'));
  draft.ai = { kind: $('draft-out') && $('draft-out').dataset.kind, progress: $('draft-progress') && $('draft-progress').textContent,
    marks: [...document.querySelectorAll('#draft-text mark.unsure')].map(m => [m.dataset.unsure, m.textContent, m.title]),
    legend: $('draft-unsure') && $('draft-unsure').textContent, copy: $('draft-copy') && $('draft-copy').textContent,
    err: $('draft-fail') && $('draft-fail').textContent, top: $('draft-text') && $('draft-text').firstChild.textContent,
    mark: $('draft-ai-mark') && $('draft-ai-mark').textContent };
  // "더 다듬기": 초안을 만들 때는 AI를 한 번만 불러요. 이 버튼을 누를 때만 한 번 더 고쳐요
  draft.polish = { button: !!$('draft-polish') };
  $('draft-polish').click();
  await settle(() => !$('draft-busy') && !$('draft-polish'));
  draft.polish.after = { kind: $('draft-out') && $('draft-out').dataset.kind, again: !!$('draft-polish'), err: $('draft-fail') && $('draft-fail').textContent,
    mark: $('draft-ai-mark') && $('draft-ai-mark').textContent };
  // 체험 횟수를 다 쓰면 "점검 패스" 안내와 "유료 출시 알림 받기"가 나와요. 지금은 잠그지 않아요
  draft.passBefore = !!$('pass-notice');
  $('draft-ai').click();
  await settle(() => PromPatchPlan.used() >= 2 && !$('draft-busy'));
  draft.pass = { text: $('pass-notice') && $('pass-notice').textContent, aiStillOn: !!$('draft-ai') && !$('draft-ai').disabled };
  draft.noticeAgain = !!$('ai-notice');                                     // 두 번째부터는 안내 없이 바로 만들어요
  draft.noticeKept = (await during(chrome.storage.local.get('pp.aiNotice')))['pp.aiNotice'];
  $('pass-notify').click();
  await pause();
  draft.asked = $('pass-asked') && $('pass-asked').textContent;
  draft.usage = (await during(chrome.storage.local.get('pp.usage')))['pp.usage'];
  // 빈칸과 사진 자리 표시를 지우지 않고 점검하면 알려요
  const readEditor = Panel.read;
  Panel.read = async () => Panel.clean(grabEditor(page(DATA.title + DATA.body.replace(/<\/div>$/,
    '<div class="se-component se-text"><div class="se-module se-module-text"><p>향은 ○○(직접 적어 주세요)</p><p>[사진 3: 컵]</p></div></div></div>'))));
  $('check').click();
  await settle(() => S.view === 'result' && !S.checking && $('left-banner'));
  draft.left = $('left-banner') && $('left-banner').textContent;
  Panel.read = readEditor;
  await report({
    before, ...first, paste, vault, voice, draft,
    emptyTitle: Panel.clean({ title: DATA.emptyTitle, body: '' }).title,
    privacy: document.getElementById('privacy-link').href, useAi: S.ai, real, grabbed,
  });
 } catch (why) {                                         // 시험 코드가 멈추면 어디서 멈췄는지 보여 줘요
  await report({ harnessError: String(why && why.stack || why) });
 }
})();
"""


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
            from ai import draft as ai_draft, extract as ai_extract, judge as ai_judge
            from be import server
            from be.test_draft_api import answer
            from be.test_server import captured, fake_judge, fake_llm, text
        except ImportError:
            self.skipTest("서버 패키지가 없어요 (pip install -r be/requirements.txt)")
        ext_id = "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(base64.b64decode(TEST_KEY)).hexdigest()[:32])
        data = {"guide": text("samples", "guide-sample.md"), "guide2": text("samples", "guide-sample-2.md"), "titleText": TITLE,
                "voice": [text("samples", "voice", f"a-{i}.txt") for i in (1, 2, 3)], "title": TITLE_BLOCK.format(f'<span class="se-fs32 __se-node">{TITLE}</span>'),
                "emptyTitle": TITLE_BLOCK.format('<span class="se-placeholder __se_placeholder se-fs32">제목</span>'),
                "body": '<div class="se-main-container">' + text("samples", "editor", "editor-test.html") + "</div>",
                "viewer": text("samples", "viewer", "viewer-test.html")}
        ai_calls = fake_llm.calls
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                mock.patch.object(ai_extract, "call_llm", fake_llm), mock.patch.object(ai_judge, "call_llm", fake_judge), \
                mock.patch.object(ai_draft, "call_llm", lambda request: (answer(), None)), captured() as logs, \
                mock.patch.object(server, "limiters", server.new_limiters()):
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            out = make.build(f"http://127.0.0.1:{port}", Path(tmp) / "dist", plan={"free_ai_drafts": 2}).with_suffix("")   # 체험 흐름을 보려고 시험에서만 2번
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

            outer = Starlette(routes=[Route("/api/harness-out", harness_out, methods=["POST"]), Mount("/", app=server.app)])
            live = uvicorn.Server(uvicorn.Config(outer, host="127.0.0.1", port=port, log_level="warning"))
            thread = threading.Thread(target=live.run, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if live.started:
                        break
                    time.sleep(0.05)
                self.assertTrue(live.started, "서버가 뜨지 않았어요")
                # 화면을 열어 두려고 --dump-dom을 써요 (덤프한 내용은 쓰지 않아요. 결과는 위 주소로 와요)
                subprocess.run(
                    [browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}/profile", f"--load-extension={out}",
                     "--virtual-time-budget=600000", "--dump-dom", f"chrome-extension://{ext_id}/panel.html"], capture_output=True, timeout=180)
                arrived.wait(timeout=5)
            finally:
                live.should_exit = True
                thread.join(timeout=10)
        self.assertIn("got", box, "확장 화면에서 시험 결과가 오지 않았어요 (확장을 못 불러왔거나 스크립트 오류)")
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
        # 글쓰기 화면만 읽어요: 발행된 글(보기 화면)과 다른 페이지는 읽지 않고, 네이버가 아닌 탭에서는 찾지 못했다고 알려요
        self.assertEqual(got["grabbed"], {"editor": True, "viewer": None, "other": None})
        self.assertIn("se-main-container", text("samples", "viewer", "viewer-test.html"))      # 보기 화면도 같은 class를 써요
        self.assertEqual(got["real"], {"error": "글쓰기 화면을 찾지 못했어요. 네이버 블로그 글쓰기 화면을 연 탭에서 눌러 주세요."})
        self.assertEqual(got["privacy"], f"http://127.0.0.1:{port}/privacy.html")
        self.assertFalse(got["useAi"])                             # AI로 확인하기는 기본 꺼짐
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
        self.assertEqual(vault["keys"], ["deadline", "deadlineFrom", "doc", "edits", "form", "full", "gone", "guide", "id", "last", "name", "savedAt"])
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
        # 말투 카드: 본인 블로그의 글 화면에서만 읽기 버튼이 켜져요 (주소로만 봐요)
        voice = got["voice"]
        self.assertEqual(voice["states"], [False, True, True, False, False, False, False])
        self.assertIn("다른 사람의 글이에요", voice["other"])
        self.assertEqual(voice["ids"], ["me", "me", None])
        self.assertEqual(voice["grab"], {"viewer": True, "editor": None, "other": None})       # 발행된 글의 본문만. 글쓰기 화면은 여기서 읽지 않아요
        self.assertEqual((voice["start"]["read"], voice["start"]["make"]), (True, True))       # 내 블로그를 모르면 꺼져 있어요
        self.assertIn("먼저 한 번", voice["start"]["why"])
        # 붙여 넣기: 확인 칸에 표시해야 받고, 받은 글은 화면에 보이지 않아요. 카드를 만들면 읽은 글을 버려요
        self.assertEqual(voice["needAgree"][0], 0)
        self.assertIn("내가 쓴 글만 넣었어요", voice["needAgree"][1])
        self.assertEqual((voice["pending"], voice["shown"]), (3, ""))
        self.assertEqual(voice["after"]["pending"], 0)
        self.assertTrue(voice["after"]["open"])
        self.assertIn("글 3개로 만들었어요", voice["after"]["summary"])
        self.assertEqual((voice["card"]["made_from"], voice["card"]["endings"][0]["form"], voice["card"]["opening"]), (3, "어요", "안녕하세요 모카예요 😊"))
        self.assertFalse(voice["leak"])                                                        # 저장소에 원문 문장이 없어요
        self.assertIsNone(voice["me"])
        # 카드는 블로거가 고칠 수 있고, 한도를 넘는 값은 잘라요
        self.assertEqual(voice["edited"]["opening"], "안녕하세요 시험이에요")
        self.assertEqual(voice["edited"]["phrases"], ["진짜", "완전", "가" * 12])
        # 초안 틀 잡기: 캠페인을 골라야 나오고, 뼈대에는 적은 메모 줄과 자리, 빈칸이 들어가요
        draft = got["draft"]
        self.assertTrue(draft["hidden"])
        self.assertTrue(draft["aiOn"])
        self.assertIn("메모와 말투 카드가 AI 서비스(Anthropic)로 전송돼요", draft["aiHelp"])
        self.assertIn("무료로 2번 더", draft["aiHelp"])
        for piece in ("시험 음료를 마심", "향이 진했음", "[사진 1: 컵]", "[사진 2: 자리]", "○○(직접 적어 주세요)", "안녕하세요 시험이에요"):
            self.assertIn(piece, draft["text"], piece)
        self.assertRegex(draft["copy"], r"^복사 \(빈칸 \d+개\)$")
        self.assertIn("초안이에요. 내 경험으로 다듬어 올려 주세요.", draft["note"])
        self.assertTrue(draft["open"])
        # AI 말투 초안: 메모에 없는 평가와 출처 없는 문장은 노란색으로, 맨 위에는 코드가 넣은 협찬 문구
        ai = draft["ai"]
        self.assertEqual((ai["kind"], ai["err"]), ("ai", None))
        # AI 기본법: 처음 누르면 먼저 알리고(그 전에는 만들지 않아요), 만든 초안에는 늘 표시해요. 본 것은 참·거짓 하나로만 기억해요
        self.assertIn("이 기능은 생성형 AI(Claude)로 초안을 만들어요.", draft["notice"]["text"])
        self.assertFalse(draft["notice"]["made"])
        self.assertEqual(ai["mark"], "AI로 만든 초안이에요.")
        self.assertFalse(draft["noticeAgain"])
        self.assertIs(draft["noticeKept"], True)
        self.assertRegex(ai["progress"], r"^가이드 항목 \d+개 중 \d+개 반영 · 남은 일: .*빈칸 \d+개")
        note = "메모에 없는 내용이에요. 맞는지 확인해 주세요"
        self.assertEqual(ai["marks"], [["claim", "직원분이 친절했어요.", note], ["no_memo", "한참 쉬다 왔어요.", note]])
        self.assertEqual(ai["legend"], f"노란색 2곳은 {note}.")
        self.assertRegex(ai["copy"], r"^복사 \(빈칸 \d+개\)$")
        self.assertIn("제공받아", ai["top"])
        # 체험과 점검 패스 안내: 체험 횟수를 다 쓰면 안내가 나오고, 지금은 계속 쓸 수 있어요. 알림 받기는 누른 수만 세요
        self.assertFalse(draft["passBefore"])
        self.assertIn("AI 말투 초안 2번을 다 썼어요", draft["pass"]["text"])
        self.assertIn("지금은 시험 기간이라 계속 쓸 수 있어요.", draft["pass"]["text"])
        self.assertTrue(draft["pass"]["aiStillOn"])
        self.assertIn("이메일은 받지 않아서", draft["asked"])
        self.assertEqual(draft["usage"], {"ai_draft": 2})
        seen = [e["what"] for e in logs.events if e["event"] == "ui"]
        self.assertEqual((seen.count("skeleton_make"), seen.count("draft_make"), seen.count("pass_notice_show"), seen.count("pass_notify_click")), (1, 2, 1, 1))
        made = [e for e in logs.events if e["event"] == "draft"]
        self.assertTrue(made and all(e["model"] == "claude-sonnet-5-5" for e in made))
        # 초안 두 번 = AI 두 번, "더 다듬기" 한 번 = AI 한 번 더 (저절로 고치지 않아요)
        self.assertEqual([e["fixing"] for e in made], [False, True, False])
        self.assertEqual(draft["polish"], {"button": True, "after": {"kind": "ai", "again": False, "err": None, "mark": "AI로 만든 초안이에요."}})
        self.assertNotIn("시험 음료", "\n".join(logs.output))                         # 메모는 서버 기록에 남지 않아요
        self.assertEqual(draft["left"], "글에 빈칸(○○) 1개와 사진 자리 표시 1개가 남아 있어요. 채우거나 지우고 올려 주세요.")
        self.assertIsNone(got.get("leftAtFirst"))                  # 빈칸이 없는 글에는 안내가 없어요


if __name__ == "__main__":
    unittest.main()
