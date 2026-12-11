"""화면(fe) 확인. 실행: python -m unittest tests.web_legacy.test_fe

- 분석 코드가 paste-test와 같은지, 예시 데이터가 엔진 결과와 같은지
- 화면 코드에 밖으로 나가는 요청, 사진 불러오기, 보장 문구가 없는지
- 크롬이 있으면 화면 자체 시험(index.html#selftest)까지 돌려요. 없으면 그 시험만 건너뛰어요.
API를 부르지 않아요.
"""
import html
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from packages.reader import reader as ai_reader

from packages.checker import engine
from tools import make_analyze, make_mock

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "apps/web-legacy"
OURS = ("index.html", "privacy.html", "404.html", "style.css", "api.js", "reader.js", "results.js", "calendar.js",
        "store.js", "vault.js", "app.js", "selftest.js", "web.js", "web.css")      # 손으로 쓴 파일 (web.*: 2026-12-01 웹의 새 틀)
ALL = OURS + ("analyze.js", "mock-data.js")
NOTICE = "점검 결과는 참고용이며 노출·법규 준수를 보장하지 않아요."
# 처리방침 페이지가 근거로 거는 공식 문서 주소. 이것 말고는 화면 파일에 바깥 주소가 없어야 해요.
OFFICIAL_LINKS = (
    "https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training",
    "https://www.anthropic.com/legal/commercial-terms",
    "https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data",
    "https://platform.claude.com/docs/en/manage-claude/data-residency",
)
# 7-2: 키워드를 누르면 네이버 화면을 새 탭으로 여는 링크. results.js에만 있고, 요청은 보내지 않아요.
NAVER_LINKS = ("https://search.naver.com/search.naver?query=", "https://datalab.naver.com/keyword/trendSearch.naver")
# 3단계(캘린더): 마감일을 구글 캘린더에 넣는 화면을 새 탭으로 여는 링크. calendar.js에만 있고, 요청은 보내지 않아요.
GOOGLE_CALENDAR = "https://calendar.google.com/calendar/render?action=TEMPLATE"


def read(name: str) -> str:
    return (FE / name).read_text(encoding="utf-8")


def find_chrome() -> str | None:
    candidates = [os.environ.get("CHROME"), shutil.which("chrome"), shutil.which("google-chrome"), shutil.which("chromium"),
                  r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    return next((c for c in candidates if c and Path(c).exists()), None)


class Generated(unittest.TestCase):
    def test_analysis_code_is_the_same_as_paste_test(self):
        self.assertEqual(read("analyze.js"), make_analyze.expected(),
                         "tools/paste-test.html의 분석 코드와 달라요. python tools/make_analyze.py 를 돌려 주세요")

    def test_mock_data_is_what_the_engine_returns(self):
        self.assertEqual(read("mock-data.js"), make_mock.expected(),
                         "예시 데이터가 엔진 결과와 달라요. python tools/make_mock.py 를 돌려 주세요")

    def test_mock_requests_and_results_match_the_contract(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema가 없어요 (pip install jsonschema)")
        schema = lambda kind: Draft202012Validator(
            json.loads((ROOT / "packages/contracts" / f"{kind}.schema.json").read_text(encoding="utf-8")))
        for s in make_mock.scenarios():
            for kind, data in (("conditions", s["doc"]), ("check-request", s["request"]), ("check-result", s["result"])):
                self.assertEqual([e.message for e in schema(kind).iter_errors(data)], [], f'{s["id"]} {kind}')
        self.assertTrue(any(c["params"].get("needs_review") for s in make_mock.scenarios() for c in s["doc"]["conditions"]))


def run_js(files: tuple[str, ...], expr: str):
    """apps/web-legacy/의 파일을 node에서 읽어 식 하나를 계산해요 (화면이 필요 없는 코드만). node가 없으면 None."""
    node = shutil.which("node")
    if not node:
        return None
    code = "\n".join(read(f) for f in files) + f"\nPromise.resolve({expr}).then(v => process.stdout.write(JSON.stringify(v)));"      # 약속(async)도 기다려요
    done = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr.decode("utf-8", "replace"))
    return json.loads(done.stdout.decode("utf-8"))


class Deadline(unittest.TestCase):
    """리뷰 마감일: 가이드의 등록기간 줄에서 날짜를 코드로 읽어요 (apps/web-legacy/calendar.js)."""
    TODAY = "2026-11-29"
    CASES = (
        ("리뷰 등록기간 12.05 ~ 12.12", "2026-12-12"),                       # 기간이면 뒤의 날짜
        ("리뷰 등록 기간: 2026.12.05 ~ 2026.12.19", "2026-12-19"),
        ("콘텐츠 등록기간\n12/20(일) ~ 1/3(일) 23:59", "2027-01-03"),          # 다음 줄의 날짜, 해를 넘기는 기간
        ("등록 마감 26-12-31", "2026-12-31"),
        ("리뷰 마감일은 12월 5일 입니다", "2026-12-05"),
        ("체험 기간 12.01 ~ 12.04\n유지기간 6개월", None),                     # 체험 기간·유지기간은 마감일이 아니에요
        ("리뷰 등록기간: 선정 후 14일 이내\n문의 010-1234-5678", None),        # 날짜가 없으면 모름 (전화번호를 날짜로 읽지 않아요)
        ("리뷰 등록기간 13.45 ~ 2.30", None),                                # 없는 날짜
        ("등록기간 9.01 ~ 9.20", "2026-09-20"),                              # 연도가 없으면 오늘과 가까운 해
    )

    def test_reads_the_last_day_of_the_posting_period(self):
        got = run_js(("calendar.js",), f"{json.dumps([g for g, _ in self.CASES], ensure_ascii=False)}.map(g => Calendar.deadline(g, '{self.TODAY}'))")
        if got is None:
            self.skipTest("node가 없어요")
        self.assertEqual(got, [want for _, want in self.CASES])

    def test_made_up_guides_have_a_deadline(self):
        guides = [(ROOT / "samples" / f"guide-{n}.md").read_text(encoding="utf-8") for n in ("03", "04", "sample-2")]
        got = run_js(("calendar.js",), f"{json.dumps(guides, ensure_ascii=False)}.map(g => [Calendar.deadline(g, '{self.TODAY}'), Calendar.nameOf(g).length])")
        if got is None:
            self.skipTest("node가 없어요")
        self.assertEqual([d for d, _ in got], ["2026-12-12", "2026-12-10", "2026-12-09"])
        self.assertTrue(all(0 < n <= 30 for _, n in got))


class DeviceStorage(unittest.TestCase):
    """보관함: 이 기기 안(store.js) 한 곳에만 저장하고, 서버로 보내지 않아요. 웹과 확장이 같은 파일을 써요.
    (tests/extension/test_extension.py에서 옮겨 와 웹까지 넓혔어요, 2026-11-29)"""

    STORAGE = ("chrome.storage", "localStorage", "sessionStorage", "indexedDB", "document.cookie")

    def test_only_store_js_touches_storage(self):
        for name in OURS:
            if name in ("store.js", "selftest.js"):
                continue
            code = re.sub(r"//.*", "", read(name))
            for word in self.STORAGE:
                self.assertNotIn(word, code, f"{name}에 {word}")
        store = re.sub(r"//.*", "", read("store.js"))
        self.assertEqual(sorted(set(re.findall(r"localStorage\.(\w+)", store))), ["getItem", "removeItem", "setItem"])
        for word in ("fetch(", "Api.", "XMLHttpRequest", "sendBeacon", "WebSocket", "sessionStorage", "indexedDB", "document.cookie"):
            self.assertNotIn(word, store, word)

    def test_vault_keeps_the_guide_only_and_never_the_post(self):
        """캠페인 보관함은 store.js만 쓰고, 내 글을 받지도 저장하지도 않아요. 화면 상태(S)를 직접 만지지 않아요.
        우리가 만든 초안과 그 아래의 메모는 캠페인에 같이 둬요 (2026-12-06 카티 결정). 보관함 코드에서는 made라고 불러요."""
        code = re.sub(r"//.*", "", read("vault.js"))
        self.assertEqual(re.findall(r"chrome\.[\w.]+", code), [])
        self.assertEqual(sorted(set(re.findall(r"Store\.(\w+)", code))), ["get", "set", "web"])
        for word in ("draft", "request", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertIsNone(re.search(r"S\.", code))
        # 내보낸 파일에 들어가는 것: 보관함과 말투 카드뿐이에요
        self.assertIn("campaigns: got[KEY] || {}, style: got[STYLE_KEY] || null }", code)
        self.assertIn("Store.web ? button('이 브라우저에서 모두 지우기'", code)      # 모두 지우기는 웹에서만
        app = read("app.js")
        saved = app[app.index("const savedNow"):app.index("function keepLast")]            # 보관함에 넘기는 것: 가이드 쪽 값뿐이에요
        self.assertEqual(sorted(set(re.findall(r"S\.(\w+)", saved))), ["aiState", "edits", "form", "gone", "last", "original", "readGuide", "reader"])      # reader: 받은 글 방향 추천 (#162)

    def test_web_page_loads_the_shared_files(self):
        page = read("index.html")
        order = [m for m in re.findall(r'<script src="([^"]+)"', page)]
        for name in ("calendar.js", "store.js", "vault.js"):
            self.assertIn(name, order)
            self.assertLess(order.index(name), order.index("app.js"))
        self.assertLess(order.index("store.js"), order.index("vault.js"))
        self.assertIn("이 브라우저 안에만", page)


class Rules(unittest.TestCase):
    def test_no_code_that_sends_anything_out(self):
        """화면에서 원고 글이 밖으로 나가는 코드가 없어요."""
        for name in ALL:
            text = read(name)
            for bad in ("XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "import(", ".submit("):
                self.assertFalse(bad in text, f"{name}에 {bad}")
            if name != "api.js":                       # 요청을 보내는 코드는 api.js 한 곳에만
                self.assertFalse("fetch(" in text, f"{name}에 fetch(")
        api = read("api.js")
        self.assertEqual(api.count("fetch("), 1)       # 그 한 곳도 우리 서버의 /api/ 아래로만
        self.assertIn("fetch(SERVER + '/api/' + path, {", api)
        # SERVER는 크롬 확장에서만 값이 있어요 (만들 때 정한 서버 주소 하나). 웹에서는 빈 글자라 같은 주소의 /api/로 가요
        self.assertIn("const SERVER = typeof PROMPATCH_SERVER === 'string' ? PROMPATCH_SERVER : '';", api)
        self.assertIn("credentials: 'omit'", api)
        for name in OURS:
            text = read(name).replace("https://example.invalid/", "")      # 자체 시험의 지어낸 주소
            if name == "privacy.html":
                for link in OFFICIAL_LINKS:
                    text = text.replace(link, "")
            if name == "results.js":
                for link in NAVER_LINKS:
                    text = text.replace(f"'{link}'", "")
            if name == "calendar.js":                  # 구글 캘린더의 "일정 만들기" 화면을 새 탭으로 여는 링크 하나
                text = text.replace(f"'{GOOGLE_CALENDAR}'", "", 1)
            self.assertIsNone(re.search(r"https?://", text), f"{name}에 밖의 주소가 있어요")
        self.assertIn("connect-src 'self';", read("index.html"))

    def test_pasted_content_is_never_put_on_the_page_as_html(self):
        for name in ("app.js", "api.js", "analyze.js", "reader.js", "results.js", "selftest.js"):
            text = read(name)
            for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "createElement('img')", "new Image"):
                self.assertFalse(bad in text, f"{name}에 {bad}")
        page = read("index.html")
        self.assertIsNone(re.search(r"<(iframe|video|audio|object|embed)\b", page))
        # 그림은 랜딩의 우리 그림(assets/) 하나뿐이에요 (리릭님 화면). 붙여 넣은 글의 사진은 넣지 않아요
        self.assertEqual(re.findall(r"<img\b[^>]*", page), [re.search(r'<img class="landing-preview-reference" src="assets/landing-reference.png"[^>]*', page).group(0)])
        # 스타일에서 불러오는 것은 이 서버에 둔 글꼴(fonts/)뿐이에요 (3단계 디자인, 2026-11-27)
        css = read("style.css")
        self.assertNotIn("@import", css)
        self.assertEqual(re.findall(r"url\(([^)]*)\)", css),
                         ['"fonts/Pretendard-Regular.subset.woff2"', '"fonts/Pretendard-Bold.subset.woff2"'])
        for name in ("Pretendard-Regular.subset.woff2", "Pretendard-Bold.subset.woff2", "OFL-Pretendard.txt"):
            self.assertTrue((FE / "fonts" / name).exists(), name)
        self.assertIn("SIL Open Font License", (FE / "fonts" / "OFL-Pretendard.txt").read_text(encoding="utf-8"))

    def test_no_download_or_copy_of_the_draft_on_the_public_screen(self):
        """원고가 든 JSON을 내려받거나 복사하는 버튼은 개발 도구(tools/paste-test.html)에만 있어요. 배포 화면에는 없어요."""
        for name in ALL + ("privacy.html",):
            text = read(name)
            if name == "calendar.js":                  # 내려받는 것은 마감일 일정(.ics) 하나뿐이에요. 아래에서 따로 봐요
                text = text.replace("내려받기", "").replace("download:", "", 1)
            if name == "vault.js":                     # 보관함 내보내기 파일 하나뿐이에요 (가이드뿐이에요. 내 글은 없어요: DeviceStorage에서 봐요)
                text = text.replace("createObjectURL", "", 1).replace("new Blob", "", 1).replace("download:", "", 1)
            for bad in ("내려받기", "createObjectURL", "new Blob", "download:", "download=", "JSON 복사"):
                self.assertFalse(bad in text, f"{name}에 {bad}")
        tool = (ROOT / "tools" / "paste-test.html").read_text(encoding="utf-8")
        self.assertIn("점검 요청 JSON 내려받기", tool)
        self.assertIn(".request.json", tool)

    def test_calendar_event_has_only_the_campaign_name_and_the_day(self):
        """캘린더로 보내기: 일정에는 캠페인 이름과 "리뷰 마감", 날짜만 들어가요. 내 글을 받는 길이 없어요 (calendar.js는 S와 Api를 몰라요)."""
        code = read("calendar.js")
        self.assertIn("download: `review-deadline-${due}.ics`", code)
        self.assertEqual(code.count(GOOGLE_CALENDAR), 1)
        self.assertIn("target: '_blank', rel: 'noopener noreferrer'", code)
        got = run_js(("calendar.js",), "[Calendar.ics('시험; 캠페인, 하나', '2026-12-31', new Date(Date.UTC(2026, 10, 29, 1, 2, 3))),"
                                       " Calendar.google('시험 캠페인', '2026-12-31'), Calendar.ics('시험; 캠페인, 하나', '2026-12-31') ]")
        if got is None:
            self.skipTest("node가 없어요")
        ics, google, again = got
        lines = ics.split("\r\n")
        self.assertEqual(lines[:4] + lines[5:], [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PromPatch//KO", "BEGIN:VEVENT", "DTSTAMP:20261129T010203Z",
            "DTSTART;VALUE=DATE:20261231", "DTEND;VALUE=DATE:20270101", "SUMMARY:시험\\; 캠페인\\, 하나 · 리뷰 마감", "END:VEVENT", "END:VCALENDAR", ""])
        self.assertRegex(lines[4], r"^UID:pp-2026-12-31-[0-9a-z]+@prompatch$")
        self.assertEqual(lines[4], again.split("\r\n")[4])          # 같은 캠페인·같은 날은 같은 일정으로 알아보게
        self.assertEqual(google, GOOGLE_CALENDAR + "&text=" + "%EC%8B%9C%ED%97%98%20%EC%BA%A0%ED%8E%98%EC%9D%B8%20%C2%B7%20%EB%A6%AC%EB%B7%B0%20%EB%A7%88%EA%B0%90"
                         + "&dates=20261231/20270101")

    def test_browser_blocks_outside_requests(self):
        page = read("index.html")
        csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page).group(1)
        self.assertIn("default-src 'none'", csp)
        self.assertIn("connect-src 'self';", csp)           # 연결은 같은 주소(우리 서버)로만
        for opened in ("frame-src", "'unsafe-inline'", "'unsafe-eval'", "*", "http:", "https:", "data:", "blob:"):
            self.assertNotIn(opened, csp)
        # 그림은 이 서버의 파일(파비콘)만. 붙여 넣은 서식은 화면에 넣지 않아서 붙여 넣은 사진은 그래도 불러오지 않아요
        self.assertEqual(re.findall(r"img-src [^;]+;", csp), ["img-src 'self';"])
        self.assertNotIn('type="url"', page + read("app.js"))             # 주소(URL) 입력칸을 만들지 않아요
        self.assertIn("font-src 'self';", csp)                            # 글꼴은 이 서버에 둔 것만 (3단계에서 이것 하나만 더함)
        for other in ("privacy.html", "404.html"):
            self.assertIn("font-src 'self'", read(other))

    def test_page_title_description_share_tags_and_icons(self):
        page = read("index.html")
        for tag in ('<meta name="description"', '<meta property="og:title"', '<meta property="og:description"',
                    '<meta property="og:image" content="og-image.png">', '<link rel="icon" href="favicon.svg"'):
            self.assertIn(tag, page)
        self.assertTrue(re.search(r"<title>Helpry: [^<]+</title>", page))                 # 서비스 이름 Helpry (리릭님 화면)
        for name in ("og-image.png", "favicon.svg", "404.html"):
            self.assertTrue((FE / name).exists(), name)
        self.assertIn("없는 주소예요", read("404.html"))

    def test_notice_and_no_guarantee_wording(self):
        self.assertIn(f'<p class="notice">{NOTICE}</p>', read("index.html"))
        for name in ("index.html", "app.js", "api.js", "results.js"):    # 사람이 보는 글이 든 파일
            text = read(name).replace(NOTICE, "")
            self.assertIsNone(re.search(r"상위\s?노출|노출 보장|준수 보장|보장해|보장돼|보장합니다", text), name)

    def test_privacy_page_says_what_the_code_does(self):
        """처리방침 초안의 문장이 코드가 하는 일과 맞는지."""
        page = read("privacy.html")
        self.assertIn(NOTICE, page)
        self.assertIn('href="privacy.html"', read("index.html"))
        self.assertIsNone(re.search(r"<script|<img|<form|<input", page))                 # 글만 있는 페이지
        self.assertIsNone(re.search(r"보장해|보장돼|보장합니다|안전합니다|완벽", page.replace(NOTICE, "")))
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        # "원고 글은 AI 서비스로 보내지 않아요": 점검 주소는 엔진만 부르고, AI는 조건 뽑기 주소에서만 불러요
        check = server[server.index("async def api_check"):server.index("async def api_judge")]
        self.assertIn('checked("check", conditions, req)', check)
        self.assertIn("engine.check(conditions, req)", server[server.index("def checked("):server.index("@app.get")])
        self.assertFalse("ai_extract" in check)
        self.assertEqual(server.count("ai_extract.extract"), 1)
        # "조건의 이름과 판정, 보낸 시각만 저장해요"
        self.assertIn('"at":', server)
        for field in ('"kind"', '"id"', '"type"', '"label"', '"status"'):
            self.assertIn(field, server[server.index("record = {"):server.index("FEEDBACK_FILE.parent.mkdir")])
        # 쿠키를 쓰지 않아요
        for name in ("app.js", "api.js", "analyze.js", "reader.js", "results.js"):
            self.assertFalse("document.cookie" in read(name) or "localStorage" in read(name), name)
        self.assertFalse("set_cookie" in server)
        self.assertIn('id="draft-note"', page)                                           # 초안 표시가 아직 붙어 있어요
        self.assertIn("법률 검토 전 초안", page)
        self.assertEqual(page.count("[미정]"), 3)                                         # 문의처, 서버 위치 (+ 맨 위 안내)
        self.assertIn("30일", page)                                                      # 서버 기록
        self.assertIn("6개월", page)                                                     # 피드백 기록
        self.assertIn("FEEDBACK_KEEP_DAYS = 183", server)
        # AI 서비스 항목: 가이드는 보내고 원고는 보내지 않는다고 적혀 있고, Anthropic 쪽 숫자를 지어 적지 않아요
        ai = page[page.index('<h2 id="ai">'):page.index("<h2>저장하는 것")]
        self.assertIn("가이드 글은 조건을 뽑기 위해 미국 회사 Anthropic의 API", ai)
        # 원고 글은 블로거가 켰을 때만 AI로 가요: 화면은 S.ai가 켜졌을 때만 Api.judge를 불러요
        self.assertIn("켰을 때만 전송돼요", ai)
        app = read("app.js")
        self.assertEqual(app.count("Api.judge("), 1)
        self.assertLess(app.index("if (!S.ai || Api.mock"), app.index("Api.judge("))
        self.assertIn("ai: false", app)                                                  # 기본은 꺼져 있어요
        self.assertEqual(sorted(re.findall(r'href="([^"]+)"', ai)), sorted(OFFICIAL_LINKS))
        shown = re.sub(r"<[^>]+>", "", ai)                                               # 태그와 주소를 뺀, 보이는 글
        self.assertIsNone(re.search(r"\d", shown), "Anthropic 쪽 보관 기간 같은 숫자를 옮겨 적지 않아요")

    def test_logo_is_outlines_in_few_colors(self):
        """로고: 글자는 윤곽선(path)이라 글꼴 없이도 같아요. 옛 워드마크(2026-11-27)는 남색 #23395B와 먹색 #1E2226뿐
        (어두운 바탕용은 흰색과 옅은 남색 #A9B8D3). 지금 로고(2026-12-02, 두 조각이 이어진 P)는 짙은 초록 #1F4D3A,
        주황빨강 #FC624A, 흰색뿐이에요. 화면의 "고칠 곳" 빨강 #B3141E는 어느 로고에도 없어요."""
        brand = ROOT / "docs" / "brand"
        old = {"#23395B", "#A9B8D3", "#1E2226", "#FFFFFF"}
        new = {"#1F4D3A", "#FC624A", "#FFFFFF"}
        files = [(brand / n, old) for n in ("prompatch-wordmark.svg", "prompatch-wordmark-dark.svg", "prompatch-symbol.svg",
                                           "prompatch-symbol-dark.svg")]
        files += [(brand / f"prompatch-p-{n}.svg", new) for n in ("symbol", "symbol-small", "app", "app-small", "logo", "logo-dark")]
        files += [(FE / "favicon.svg", {"#03A94F", "#FFFFFF"})]                         # Helpry 파비콘 (리릭님 화면)
        for f, colors in files:
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("<text", text, f.name)
            self.assertNotRegex(text, r"[Gg]radient", f.name)
            self.assertLessEqual(set(re.findall(r"#[0-9A-Fa-f]{6}", text)), colors, f.name)
            self.assertNotIn("#B3141E", text, f.name)
        for name in ("index.html", "privacy.html", "404.html"):
            page = read(name)
            self.assertIn('<svg viewBox=', page.split("<!-- Helpry 로고 -->", 1)[1][:20], name)        # Helpry 심벌과 이름 글자 (리릭님 화면)
            self.assertIn('class="brand-symbol"', page)
            self.assertIn('<span class="brand-name">Helpry</span>', page)
        for name in ("favicon-16.png", "favicon-32.png"):
            self.assertTrue((FE / name).exists(), name)

    def test_naver_links_are_plain_new_tab_links_only(self):
        """7-2: 네이버 주소는 새 탭 링크(href)로만 써요. 불러오거나(fetch, img, iframe) 가공하지 않아요."""
        res = read("results.js")
        self.assertEqual(res.count(NAVER_LINKS[0]), 1)
        self.assertEqual(res.count(NAVER_LINKS[1]), 1)
        self.assertIn("h('a', { href, target: '_blank', rel: 'noopener noreferrer'", res)
        self.assertEqual(re.findall(r"NAVER_(?:SEARCH|DATALAB)\b", res).count("NAVER_SEARCH"), 2)    # 정의 1 + 링크 1
        for name in ALL:
            if name != "results.js":
                self.assertFalse(any(link in read(name) for link in NAVER_LINKS), name)
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("naver.com", server)                     # 서버는 네이버에 요청하지 않아요

    def test_reading_and_showing_are_separate_files(self):
        """8단계: 원고를 읽는 부분(reader.js)과 결과를 보여 주는 부분(results.js)은 상태(S)와 서버(Api)를 몰라요."""
        for name in ("reader.js", "results.js", "calendar.js"):
            text = read(name)
            self.assertIsNone(re.search(r"\bS\.|\bApi\.", text), name)
        self.assertNotIn("document", read("reader.js"))
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        message = re.search(r'MANY_POSTS = "([^"]+)"', server).group(1)
        self.assertIn(f"MANY_POSTS: '{message}'", read("reader.js"))        # 글 여러 개 안내는 화면과 서버가 같은 문장
        page = read("index.html")
        order = [page.index(f'src="{n}"') for n in ("analyze.js", "api.js", "reader.js", "results.js", "calendar.js", "app.js")]
        self.assertEqual(order, sorted(order))

    def test_fixed_disclosure_example_passes_our_own_checks(self):
        """복사 버튼의 대가성 문구 예시(고정 문구)를 글 첫 줄에 쓰면 p1은 지킴이고 p2(모호한 표현)에 걸리지 않아요."""
        phrase = re.search(r"const DISCLOSURE_EXAMPLE = '([^']+)';", read("app.js")).group(1)
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "후기",
                   "draft_text": phrase + "\n\n본문이에요.", "photo_count": None, "video_count": None, "has_map": None,
                   "links": [], "hashtags": [], "media": []}
        top = {"id": "c1", "type": "disclosure", "label": "대가성", "countable": True,
               "params": {"phrase": None, "position": "top"}, "guide_quote": {"text": "x", "start": 0, "end": 1}}
        out = engine.check({"version": "0.4", "conditions": [top]}, request)
        status = {p["rule_id"]: p["status"] for p in out["principles"]}
        self.assertEqual((out["results"][0]["status"], status["p1"], status["p2"]), ("kept", "kept", "kept"))

    def test_timing_sends_only_numbers(self):
        """걸린 시간은 숫자 세 개(첫 결과, 전체 결과, AI 상태)만 보내요 (2026-11-27)."""
        self.assertIn("await post('timing', { first_ms, full_ms, ai }, 5000)", read("api.js"))
        app = read("app.js")
        self.assertEqual(app.count("Api.timing("), 2)
        self.assertEqual(re.findall(r"Api\.timing\(\{ (\w+): ", app), ["first_ms", "first_ms"])

    def test_feedback_sends_only_condition_and_status(self):
        self.assertIn("const payload = { consent: true, kind, id, label, status };", read("api.js"))
        self.assertIn("await Api.feedback({ kind, id, label, status })", read("app.js"))
        self.assertFalse("console.log" in read("app.js"))


EDITOR_SAMPLE = ROOT / "samples" / "editor" / "editor-test.html"


def analyze_in_chrome(chrome: str, pasted: str) -> dict:
    """붙여 넣은 서식(HTML)을 apps/web-legacy/analyze.js로 읽은 결과. 임시 폴더의 시험 화면에서 돌리고 결과 JSON만 받아요."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "analyze.html"
        page.write_text(
            f'<!doctype html><meta charset="utf-8"><script src="{(FE / "analyze.js").as_uri()}"></script><pre id="out"></pre>'
            f"<script>const r = analyze({json.dumps(pasted)}); document.getElementById('out').textContent = "
            "JSON.stringify({ request: toRequest(r), imgs: r.imgs, units: r.units, excluded: r.excluded, tagsCut: r.tagsCut, cardCount: r.cardCount, cardHosts: r.cardHosts, gifCount: r.gifCount });</script>",
            encoding="utf-8")
        done = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp}/profile",
                               "--virtual-time-budget=3000", "--dump-dom", page.as_uri()], capture_output=True, timeout=120)
    found = re.search(r'<pre id="out">(.*?)</pre>', done.stdout.decode("utf-8", "replace"), re.S)
    if not found:
        raise AssertionError("분석 결과가 화면에 나오지 않았어요 (스크립트 오류일 수 있어요)")
    return json.loads(html.unescape(found.group(1)))


class EditorCopy(unittest.TestCase):
    """2026-11-27 에디터 복사 시험: 네이버 글쓰기 화면에서 직접 복사한 지어낸 글 (samples/editor/editor-test.html).
    정답은 카티가 준 것: 사진 7(단독 1, 콜라주 2, 단독 1 + 설명, 슬라이드 3), 스티커 1(사진 수 제외), 동영상 1, 지도 1,
    링크 카드 1, 사진 설명 1, 본문 키워드 시험맛집 3·테스트카페 3·라떼추천 2(본문 해시태그 포함)."""

    @classmethod
    def setUpClass(cls):
        chrome = find_chrome()
        if not chrome:
            raise unittest.SkipTest("크롬을 찾지 못했어요. CHROME 환경 변수에 경로를 넣으면 돌려요")
        cls.got = analyze_in_chrome(chrome, EDITOR_SAMPLE.read_text(encoding="utf-8"))
        cls.req = cls.got["request"]
        cls.lines = cls.req["draft_text"].split("\n")

    def test_sample_has_no_account_addresses(self):
        """사진·동영상·지도·스티커 주소는 example 주소로 바꿔 넣었어요. 계정을 알 수 있는 주소가 남으면 안 돼요."""
        text = EDITOR_SAMPLE.read_text(encoding="utf-8")
        self.assertNotIn("pstatic", text)
        self.assertNotIn("스크린샷", text)
        hosts = set(re.findall(r"https?://([^/\"'&;)<\s]+)", text))
        self.assertLessEqual(hosts, {"example.com", "www.naver.com"})

    def test_photos_sticker_video_map_card(self):
        self.assertEqual((self.req["photo_count"], self.req["video_count"], self.req["has_map"]), (7, 1, True))
        kinds = [i["kind"] for i in self.got["imgs"]]
        self.assertEqual(kinds.count("photo"), 7)
        self.assertEqual(sorted(k for k in kinds if k != "photo"), ["map", "oglink", "sticker", "video"])   # 스티커는 사진 수에서 빼요
        self.assertEqual(sorted(u["kind"] for u in self.got["units"]), ["map", "oglink", "sticker", "video"])

    def test_one_caption_and_no_placeholders(self):
        caps = [self.req["draft_text"][c["start"]:c["end"]] for c in self.req["captions"]]
        self.assertEqual(caps, ["창가 자리 라떼"])
        for noise in ("대표", "이전 이미지", "다음 이미지", "00:03"):         # 단추·길이 글자는 줄 전체로 (본문에 "대표 메뉴는"이 있어요)
            self.assertNotIn(noise, self.lines)
        for noise in ("사진 설명을 입력하세요.", "동영상 설명을 입력하세요.", "AI 활용 설정", "영상제목입니다", "예시점", "예시로 1",
                      "네이버 메인에서"):
            self.assertFalse(any(noise in l for l in self.lines), noise)
        self.assertNotIn("www.naver.com", self.lines)        # 링크 카드 맨 아래 도메인 줄
        self.assertNotIn("", self.lines)                     # 사진 블록의 빈 설명 칸·편집 화면 문단이 빈 줄을 만들지 않아요

    def test_links_from_data_href_and_card(self):
        """글쓰기 화면의 링크는 span.se-link[data-href]. 링크 카드는 카드 안 주소 글자로 하나."""
        body = [l for l in self.req["links"] if l["start"] is not None]
        self.assertEqual([(l["url"], self.req["draft_text"][l["start"]:l["start"] + len(l["url"])]) for l in body],
                         [("https://example.com/menu",) * 2, ("https://www.naver.com",) * 2])
        self.assertEqual([l["url"] for l in self.req["links"] if l["start"] is None], ["https://www.naver.com"])
        # 링크 카드 위 "https://www.naver.com" 줄은 카드 안 글자가 아니라 본문 글 블록의 별도 줄이라 본문 글자로 세요
        self.assertIn("https://www.naver.com", self.lines)

    def test_body_lines_and_characters(self):
        """정답(카티): 본문 글 13줄, 공백 포함 376자, 공백 제외 308자. 사진 설명을 넣으면 +8 / +6.
        공백 포함은 문단 안의 글자와 띄어쓰기만 세요 (2026-11-28, 줄바꿈·빈 줄·줄 끝 공백은 안 셈. 예전 기준 388).
        처음 정답 402/325는 HTML에 없는 스콘 두 줄을 넣어 센 값이라 고쳤어요 (링크 카드 위 주소 줄은 본문 문단이라 세요)."""
        text_lines = [l for l in self.lines if l not in engine.MARKS and l != "창가 자리 라떼"]
        self.assertEqual(len(text_lines), 13)
        self.assertEqual(sum(len(l) for l in text_lines), 376)
        d = engine.Draft(self.req)                                       # 사진 설명은 늘 넣어요 (2026-12-05)
        self.assertEqual((d.chars_with_spaces, d.chars), (376 + 8, 308 + 6))

    def test_body_keywords_count_body_hashtags(self):
        want = {"시험맛집": (3, "본문 2번 + 글 속 #태그 1번"), "테스트카페": (3, None), "라떼추천": (2, "본문 1번 + 글 속 #태그 1번")}
        for word, (n, split) in want.items():
            c = {"id": "k", "type": "keyword_count", "label": word, "countable": True,
                 "params": {"keywords": [word], "min": 1, "scope": "body"}, "guide_quote": {"text": word}}
            r = engine.check({"conditions": [c]}, self.req)["results"][0]
            self.assertEqual(r["actual"], n, word)
            if split:
                self.assertIn(split, r["note"], word)
            else:
                self.assertNotIn("#태그", r["note"], word)


def se_block(kind: str, inner: str) -> str:
    return f'<div class="se-component se-{kind}"><div class="se-component-content">{inner}</div></div>'


def photo(src: str) -> str:
    return se_block("image", f'<div class="se-module se-module-image"><img class="se-image-resource" src="{src}"></div>')


def text(words: str) -> str:
    return se_block("text", f'<div class="se-module se-module-text"><p class="se-text-paragraph"><span>{words}</span></p></div>')


class BannerFilter(unittest.TestCase):
    """2026-11-27: 체험단 배너 거르기 (/_sp/ 그림, /gongjeong/ 그림). 배너는 사진 수에서 빼고 따로 세요.
    맨 위(첫 사진 블록이나 첫 3블록 안) 배너는 대가성 표시로 봐요. 주소 뒤쪽은 지어낸 예시예요."""
    GANGNAM = "https://xn--939au0g4vj8sq.net/_sp/wgs.php?ctf=example"
    REVIEWNOTE = "https://reviewnote.cloud/gongjeong/v1/image.example.png"

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if not cls.chrome:
            raise unittest.SkipTest("크롬을 찾지 못했어요. CHROME 환경 변수에 경로를 넣으면 돌려요")

    def read(self, html_text: str) -> dict:
        return analyze_in_chrome(self.chrome, html_text)["request"]

    def test_two_platform_banners_are_counted_apart_from_photos(self):
        for banner in (self.GANGNAM, self.REVIEWNOTE):
            req = self.read(photo(banner) + text("오늘 다녀온 곳이에요.") + photo("https://example.com/a.png") + photo("https://example.com/b.png"))
            self.assertEqual((req["photo_count"], req["banner_count"], req["banner_top"]), (2, 1, True), banner)

    def test_same_site_pictures_outside_the_banner_path_are_photos(self):
        req = self.read(photo("https://xn--939au0g4vj8sq.net/data/example.png") + photo("https://reviewnote.cloud/files/example.png"))
        self.assertEqual((req["photo_count"], req["banner_count"], req["banner_top"]), (2, 0, False))

    def test_banner_far_down_is_not_a_top_banner(self):
        body = photo("https://example.com/a.png") + "".join(text(f"{n}번째 문단이에요.") for n in range(4)) + photo(self.GANGNAM)
        req = self.read(body)
        self.assertEqual((req["banner_count"], req["banner_top"]), (1, False))

    def test_top_banner_counts_as_disclosure_and_nothing_means_missing(self):
        p1 = lambda req: next(p for p in engine.check({"version": "0.4", "conditions": []}, req)["principles"] if p["rule_id"] == "p1")
        with_banner = dict(self.read(photo(self.REVIEWNOTE) + text("교재를 한 달 써 봤어요.")), title="교재 후기")
        self.assertEqual(p1(with_banner)["status"], "kept")
        self.assertIn("협찬 표시가 있어요(맨 위 배너)", p1(with_banner)["note"])
        nothing = dict(self.read(photo(self.NAVER + "a.png") + text("교재를 한 달 써 봤어요.")), title="교재 후기")
        self.assertEqual(p1(nothing)["status"], "missing")

    NAVER = "https://postfiles.pstatic.net/example/"          # 블로거가 올린 사진의 주소 모양 (지어낸 경로)
    OTHER = "https://img.banner-example.invalid/campaign/apply-1234567/banner.png?applyId=1234567"

    def test_outside_picture_at_the_top_is_sent_as_a_site_name_only(self):
        """배너 후보 (2026-12-01): 글 맨 위에 네이버 밖 주소의 사진이 있으면 그 사이트 이름만 점검 요청에 넣어요. 경로와 번호는 넣지 않아요."""
        req = self.read(photo(self.OTHER) + text("오늘 다녀온 곳이에요.") + photo(self.NAVER + "a.png"))
        self.assertEqual((req["banner_candidate_host"], req["banner_top"], req["banner_count"], req["photo_count"]),
                         ("img.banner-example.invalid", False, 0, 2))             # 사진 수에는 그대로 넣어요 (배너인지 모르니까요)
        for secret in ("1234567", "applyId", "campaign", "banner.png"):
            self.assertNotIn(secret, json.dumps(req), secret)
        # 엔진은 협찬 표시가 없다고 하지 않고 직접 볼 것으로 알려요
        p1 = next(p for p in engine.check({"version": "0.4", "conditions": []}, dict(req, title="다녀온 곳"))["principles"] if p["rule_id"] == "p1")
        self.assertEqual(p1["status"], "hold")
        self.assertIn("네이버 밖 주소(img.banner-example.invalid)의 사진이 있어요", p1["note"])

    def test_no_candidate_for_naver_pictures_far_down_ones_or_known_banners(self):
        only_naver = self.read(photo(self.NAVER + "a.png") + text("글이에요.") + photo("https://blogfiles.naver.net/example/b.png"))
        self.assertIsNone(only_naver["banner_candidate_host"])
        far = self.read(photo(self.NAVER + "a.png") + "".join(text(f"{n}번째 문단이에요.") for n in range(4)) + photo(self.OTHER))
        self.assertIsNone(far["banner_candidate_host"])                             # 글 맨 위가 아니면 후보가 아니에요
        known = self.read(photo(self.GANGNAM) + photo(self.OTHER) + text("글이에요."))
        self.assertEqual((known["banner_top"], known["banner_candidate_host"]), (True, None))      # 목록에 있는 배너를 찾았으면 후보는 없어요
        for local in ("http://127.0.0.1:8000/a.png", "http://localhost/a.png", "blob:https://editor.example.invalid/abcd-efgh", "data:image/png;base64,AAAA"):
            self.assertIsNone(self.read(photo(local) + text("글이에요."))["banner_candidate_host"], local)

    def test_gif_count_goes_into_the_request(self):
        """움짤 수 (2026-12-01): 사진 칸의 GIF(video 태그로 와요)를 세서 점검 요청의 gif_count에 넣어요. 사진 수에도 1장씩 들어가요."""
        gif = se_block("image", '<div class="se-module se-module-image"><video class="_gifmp4" data-gif-url="https://postfiles.pstatic.net/example/c.gif"></video></div>')
        req = self.read(photo(self.NAVER + "a.png") + gif + gif + text("글이에요."))
        self.assertEqual((req["photo_count"], req["gif_count"], req["video_count"]), (3, 2, 0))
        self.assertEqual(self.read(photo(self.NAVER + "a.png") + text("글이에요."))["gif_count"], 0)
        rule = {"id": "c1", "type": "photo_count", "label": "움짤 2개 이상", "countable": True, "params": {"min": 2, "gif": True},
                "guide_quote": {"text": "움짤 2개 이상", "start": 0, "end": 8}}
        got = engine.check({"version": "0.4", "conditions": [rule]}, req)["results"][0]
        self.assertEqual((got["status"], got["actual"]), ("kept", 2))


VIEWER_SAMPLE = ROOT / "samples" / "viewer" / "viewer-test.html"


class ViewerCopy(unittest.TestCase):
    """2026-11-29 발행된 글(보기 화면) 복사: 실제 글 1건의 짜임을 본뜬 지어낸 글 (samples/viewer/viewer-test.html).
    블로거가 쓴 블록 밖(광고 칸, 공감·공유, 댓글, 아래 태그 칸)은 본문·사진·링크·동영상에 넣지 않아요."""

    @classmethod
    def setUpClass(cls):
        chrome = find_chrome()
        if not chrome:
            raise unittest.SkipTest("크롬을 찾지 못했어요. CHROME 환경 변수에 경로를 넣으면 돌려요")
        cls.chrome = chrome
        cls.got = analyze_in_chrome(chrome, VIEWER_SAMPLE.read_text(encoding="utf-8"))
        cls.req = cls.got["request"]
        cls.lines = cls.req["draft_text"].split("\n")

    def test_sample_uses_only_example_addresses(self):
        hosts = set(re.findall(r"https?://([^/\"'&;)<\s]+)", VIEWER_SAMPLE.read_text(encoding="utf-8")))
        self.assertTrue(all(h.endswith(("example.com", "revu.net", "youtube.com")) for h in hosts), hosts)

    def test_gif_and_slide_are_photos_and_nothing_is_a_video(self):
        """GIF(video 태그로 와요)는 사진, 슬라이드는 안의 사진 장수대로. 광고 칸의 iframe은 동영상이 아니에요."""
        self.assertEqual((self.req["photo_count"], self.req["video_count"]), (5, 0))
        self.assertEqual((self.req["banner_count"], self.req["banner_top"]), (1, True))
        self.assertEqual(self.lines.count("[사진]"), 5)
        self.assertNotIn("[동영상]", self.lines)
        self.assertEqual(sorted(u["kind"] for u in self.got["units"]), ["oglink", "oglink"])

    def test_naver_areas_are_not_in_the_draft(self):
        for noise in ("광고", "공감", "공유", "댓글5", "+10", "이전 이미지", "다음 이미지"):
            self.assertFalse(any(noise in l for l in self.lines), noise)
        self.assertEqual(self.lines[-1], "#솔바람녹차 #녹차스틱 #아침차 #차추천")     # 본문 마지막은 블로거가 쓴 해시태그 줄

    def test_links_are_the_youtube_link_and_two_cards_only(self):
        urls = {l["url"] for l in self.req["links"]}
        self.assertEqual(urls, {"https://www.youtube.com/@example_channel", "https://shop.example.com/item/30",
                                "https://books.example.com/book/77"})
        self.assertEqual((self.got["cardCount"], self.got["cardHosts"]), (2, ["shop.example.com", "books.example.com"]))

    def test_gif_is_one_photo_and_counted_apart(self):
        """GIF는 사진 1장으로 세고, GIF 수는 따로 알려요. 사진 수 조건은 GIF를 넣은 값으로 판정 (2026-11-29).
        움짤 개수 조건은 점검 요청의 움짤 수로 판정해요 (2026-12-01. 전에는 판단 보류였어요)."""
        self.assertEqual(self.got["gifCount"], 1)
        quote = {"text": "움짤 1개 이상", "start": 0, "end": 8}
        conds = {"version": "0.4", "guide_id": "viewer-gif", "platform": None, "campaign_type": None, "conditions": [
            {"id": "c1", "type": "photo_count", "label": "사진 5장 이상", "countable": True, "params": {"min": 5}, "guide_quote": quote},
            {"id": "c2", "type": "photo_count", "label": "움짤 1개 이상", "countable": True, "params": {"min": 1, "gif": True},
             "guide_quote": quote}]}
        res = {r["condition_id"]: r for r in engine.check(conds, self.req)["results"]}
        self.assertEqual((res["c1"]["status"], res["c1"]["actual"]), ("kept", 5))
        self.assertEqual((self.req["gif_count"], res["c2"]["status"], res["c2"]["actual"]), (1, "kept", 1))

    def test_bottom_tags_are_read_and_folding_is_noticed(self):
        self.assertEqual(self.req["tag_area"], ["#솔바람녹차", "#녹차스틱", "#아침차"])
        self.assertEqual(len(self.req["hashtags"]), 4)
        self.assertTrue(self.got["tagsCut"])

    def test_store_link_conditions_are_judged_by_the_link_cards(self):
        """가이드의 "구매 링크 첨부"(주소 없음)와 "스토어 링크 첨부"(주소 있음)를 링크 카드로 판정해요."""
        quote = {"text": "구매처 주소를 글에 넣어 주세요", "start": 0, "end": 16}
        conds = {"version": "0.4", "guide_id": "viewer", "platform": None, "campaign_type": None, "conditions": [
            {"id": "c1", "type": "link", "label": "구매 링크 첨부", "countable": True, "params": {"min": 1}, "guide_quote": quote},
            {"id": "c2", "type": "link", "label": "스토어 링크 첨부", "countable": True,
             "params": {"min": 1, "url": "https://shop.example.com/item/30"}, "guide_quote": quote},
            {"id": "c3", "type": "link", "label": "다른 스토어 링크", "countable": True,
             "params": {"min": 1, "url": "https://other.example.com/x"}, "guide_quote": quote}]}
        res = {r["condition_id"]: r for r in engine.check(conds, self.req)["results"]}
        self.assertEqual((res["c1"]["status"], res["c1"]["actual"]), ("kept", 3))      # 화면 링크(공감·공유·태그)는 세지 않아요
        self.assertEqual((res["c2"]["status"], res["c3"]["status"]), ("kept", "missing"))

    def test_only_video_blocks_are_videos(self):
        """동영상은 네이버 동영상 블록(se-video)과 유튜브 삽입 블록(se-oembed)만. 링크·링크 카드·블록 밖 iframe은 아니에요."""
        pasted = (text("동영상 두 개를 넣은 지어낸 글이에요")
                  + se_block("video", '<div class="se-module se-module-video"><video src="https://example.com/v.mp4"></video></div>')
                  + se_block("oembed", '<div class="se-module se-module-oembed"><iframe src="https://www.youtube.com/embed/example"></iframe></div>')
                  + text('<a class="se-link" href="https://www.youtube.com/watch?v=example">유튜브 링크</a>')
                  + '<div class="ad_area"><iframe title="광고"></iframe></div>')
        req = analyze_in_chrome(self.chrome, pasted)["request"]
        self.assertEqual(req["video_count"], 2)
        self.assertEqual(req["draft_text"].split("\n").count("[동영상]"), 2)


class SameCountEverywhere(unittest.TestCase):
    """2026-11-28: 공백 포함 = 문단 안의 글자와 띄어쓰기만 (줄바꿈·빈 줄·줄 끝 공백은 안 셈).
    글쓰기 화면(서식), 보기 화면(글자), 글만 붙여넣기 어디서 복사해도 같은 값이에요. 지어낸 글이에요."""
    BODY = ["솔바람 찻집에 다녀왔어요.", "창가 자리가 좋았어요. 녹차가 진했어요.", "#솔바람찻집 #녹차맛집"]

    def test_editor_viewer_and_plain_text_give_the_same_counts(self):
        chrome = find_chrome()
        if not chrome:
            self.skipTest("크롬을 찾지 못했어요")
        editor = analyze_in_chrome(chrome, "".join(text(line) for line in self.BODY) + photo("https://example.com/a.png"))["request"]
        viewer = "\n".join(["솔바람 찻집 후기", "", "프로필", "가나다", "2026. 11. 9. 21:40", "", " 이웃추가본문 기타 기능", "",
                            self.BODY[0] + " ", "", "", self.BODY[1] + "  ", "", self.BODY[2], "", "#솔바람찻집", "#녹차맛집", "+1"])
        plain = "\n".join(self.BODY)
        want = (sum(len(line) for line in self.BODY), len("".join("".join(self.BODY).split())))
        for name, req in (("글쓰기 화면", editor),
                          ("보기 화면", {**editor, "input_mode": "text", "counts_source": "user", "draft_text": viewer, "media": [], "captions": []}),
                          ("글만", {**editor, "input_mode": "text", "counts_source": "user", "draft_text": plain, "media": [], "captions": []})):
            d = engine.Draft(req)
            self.assertEqual((d.chars_with_spaces, d.chars), want, name)


class Browser(unittest.TestCase):
    def test_selftest_in_chrome(self):
        chrome = find_chrome()
        if not chrome:
            self.skipTest("크롬을 찾지 못했어요. CHROME 환경 변수에 경로를 넣으면 돌려요")
        # 크롬 기본 창(좁은 화면)과 넓은 창 둘 다 돌려요. 결과 칸이 따라오는 것(붙박이 머리 띠에 가리는지)은 넓은 창에서만 보여요 (2026-12-09)
        for size in ([], ["--window-size=1400,1000"]):
            with self.subTest(size=size), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                done = subprocess.run(
                    [chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}", *size,
                     "--virtual-time-budget=6000", "--dump-dom", (FE / "index.html").as_uri() + "#selftest"],
                    capture_output=True, timeout=120)
                dom = done.stdout.decode("utf-8", "replace")
                failed = [html.unescape(t) for good, t in re.findall(r'<li data-pass="(\w+)">(.*?)</li>', dom) if good != "true"]
                report = re.search(r'id="selftest"[^>]*>자체 시험 (\d+)/(\d+) 통과<', dom)
                self.assertIsNotNone(report, "자체 시험 결과가 화면에 나오지 않았어요 (스크립트 오류일 수 있어요)")
                self.assertEqual(failed, [])
                self.assertEqual(report.group(1), report.group(2))
                self.assertGreaterEqual(int(report.group(2)), 30)


class CheckGroups(unittest.TestCase):
    """점검 결과 네 묶음 (2026-12-08 카티 결정): 서버 값은 그대로 두고 화면(results.js의 checkGroup)에서 나눠요. 지어낸 조건이에요."""

    def test_four_groups_from_the_values_we_get_now(self):
        code = read("results.js")
        part = lambda start, end: code[code.index(start):code.index(end, code.index(start)) + len(end)]
        conds = [{"id": "c1", "type": "judgment", "label": "음식 사진", "params": {"about": "photo"}},
                 {"id": "c2", "type": "judgment", "label": "분위기", "params": {}},
                 {"id": "c3", "type": "judgment", "label": "분위기", "params": {"about": "photo"}},
                 {"id": "c4", "type": "photo_count", "label": "메뉴 사진", "params": {"min": 2, "subject": "메뉴"}}]
        cases = [
            ({"status": "missing", "condition_id": "c2"}, "fix"),
            ({"status": "hold", "condition_id": "c1"}, "photo"),                       # 사진 조건은 번호로 찾아요
            ({"status": "hold", "condition_id": "c2"}, "look"),
            ({"status": "hold", "label": "음식 사진", "note": "직접 봐 주세요"}, "photo"),   # 초안 점검: 번호가 없으면 이름이 하나 맞을 때만
            ({"status": "hold", "label": "분위기", "note": "직접 봐 주세요"}, "look"),       # 이름이 둘 맞으면 직접 확인할 것
            ({"status": "hold", "condition_id": "c4"}, "photo"),                       # 장수를 정한 사진 항목도 사진에서 확인할 것 (2026-12-08 카티 결정)
            ({"status": "hold", "label": "메뉴 사진", "note": "직접 봐 주세요"}, "photo"),
            ({"status": "missing", "condition_id": "c4"}, "fix"),                      # 장수가 모자라면 고칠 것
            ({"status": "hold", "rule_id": "p3", "note": "반복돼요"}, "polish"),           # 숫자를 우리가 정한 원칙 점검
            ({"status": "hold", "rule_id": "p11", "note": "직접 샀다는 말이 있어요"}, "look"),   # 공정위가 걸린 것은 다듬기가 아니에요
            ({"status": "hold", "rule_id": "p1", "note": "앞에 있는지 못 봤어요"}, "look"),
            ({"status": "hold", "label": "제목 길이", "note": "이 숫자는 우리 기준이에요"}, "polish"),   # 가이드 조건이 아닌 우리 기준 알림
            ({"status": "hold", "label": "제목 낱말 반복", "note": '제목에 "영어"가 두 번 나와요(우리 기준). 한 번만 쓰고 읽히는 한 문장으로 고쳐 주세요'}, "polish"),
            ({"status": "hold", "label": "대가를 숨기는 가이드 태그", "note": "대가를 숨기는 말이라 넣지 않았어요. 우리 기준"}, "look"),
            ({"status": "kept", "condition_id": "c1"}, None),
        ]
        expr = (part("const BASIS_TAGS = {", "};") + "\n" + part("function checkGroup(", "\n}") + "\n"
                + f"{json.dumps([r for r, _ in cases], ensure_ascii=False)}.map(r => checkGroup(r, {json.dumps(conds, ensure_ascii=False)}))")
        node = shutil.which("node")
        if not node:
            self.skipTest("node 없음")
        done = subprocess.run([node, "-e", f"process.stdout.write(JSON.stringify(eval({json.dumps(expr)})))"], capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        self.assertEqual(json.loads(done.stdout.decode("utf-8")), [g for _, g in cases])


class PhotoCheck(unittest.TestCase):
    """사진 확인 (2026-12-01): 크롬 확장에서만, "AI로 확인하기"를 켰을 때만 돌아요. 웹과 꺼 둔 사람은 지금과 같아요.
    찍는 흐름 전체는 tests/extension/test_extension.py의 브라우저 시험이 봐요. 여기서는 화면 코드의 약속만 봐요."""

    def test_runs_only_in_the_extension_with_the_ai_switch_on(self):
        app = read("app.js")
        self.assertIn("const PHOTOS = typeof PromPatchPhotos === 'object' ? PromPatchPhotos : null;", app)
        run = app[app.index("async function runPhotos()"):app.index("if (PHOTOS) PHOTOS.onIcon")]
        gate = run.index("if (!PHOTOS || !S.ai || Api.mock || !mine)")
        for later in ("PHOTOS.list()", "PHOTOS.capture(", "askPhotos("):       # 꺼져 있으면 사진 자리도 읽지 않고, 찍지도 묻지도 않아요
            self.assertLess(gate, run.index(later), later)
        self.assertEqual(app.count("PHOTOS.capture("), 1)
        self.assertEqual(app.count("Api.photos("), 3)                         # find, read, show
        ask = app[app.index("async function askPhotos("):app.index("async function runPhotos()")]
        self.assertEqual(ask.count("Api.photos("), 3)
        for name in ("index.html", "privacy.html"):                           # 웹 화면은 찍는 코드를 불러오지 않아요
            self.assertNotIn("capture.js", read(name))

    def test_code_result_comes_first_and_is_never_changed(self):
        app = read("app.js")
        check = app[app.index("async function check("):app.index("async function runJudge()")]
        self.assertLess(check.index("show('result', 'summary')"), check.index("runPhotos()"))      # 코드로 센 결과를 먼저 보여 줘요
        photo = app[app.index("// ── 사진 확인"):app.index("// ── 결과: 교정지")]
        self.assertNotIn("S.res.result =", photo)                             # 덧붙이는 것은 그릴 때만 (shownResult)
        self.assertNotIn(".result.principles =", photo)
        self.assertNotIn("keepLast(", photo)                                   # 보관함의 지난 결과에도 넣지 않아요
        self.assertIn("catch {\n    setPhoto('failed');", photo)                # 실패하면 한 줄만. 코드 결과는 그대로
        # 코드 결과나 가이드가 달라지면 그 조각의 지난 사진 결과를 쓰지 않아요. 글의 사진이 달라지면 모두 버려요
        self.assertIn("done.read.basis === readBasis(res) ? done.read : null", photo)
        self.assertIn("done.show.basis === showBasis(res) ? done.show : null", photo)
        self.assertIn("if (!S.photoDone || S.photoDone.signature !== listed.signature) S.photoDone = { signature: listed.signature, found: null, read: null, show: null, skipped: [] };", photo)
        # 가이드만 바뀌면 사진 내용 항목만 다시 물어요: 1차(found)는 사진만 보는 답이라 가이드와 상관없이 써요
        self.assertIn("const ask = { find: need.find && !done.found,", photo)

    def test_only_number_kind_place_and_cut_picture_are_sent(self):
        """사진 주소는 보내지 않아요. 보내는 것은 번호, 종류, 맨 위인지, 잘라 줄인 사진뿐이에요."""
        app = read("app.js")
        ask = app[app.index("async function askPhotos("):app.index("async function runPhotos()")]
        self.assertIn("({ n: p.n, kind: p.kind, top: p.top, image: await p.image(PHOTO_PX[stage], PHOTO_BYTES[stage]) })", ask)
        for word in ("src", "url", "signature", "key"):
            self.assertNotIn(word, ask, word)
        self.assertIn("const PHOTO_PX = { find: 256, read: 1024, show: 512 };", app)

    def test_words_on_the_screen(self):
        app = read("app.js")
        for line in ("'사진 확인 중… 화면이 잠깐 움직여요'", "'사진까지 확인하려면 주소창 옆 Helpry 아이콘을 한 번 눌러 주세요.'", "'사진은 확인하지 못했어요'",
                     "켜면 내 글과 글 속 사진이 AI 서비스(Anthropic)로 전송돼요. 사진 속 협찬 표시도 함께 확인해요. 결과는 참고용이에요.'",
                     "\'\"AI로 확인하기\"를 켜면 글 속 사진도 찍어 AI 서비스(Anthropic)로 보내 확인해요. 저장하지 않아요.\'"):
            self.assertEqual(app.count(line), 1, line)
        self.assertIn("text: `앞의 사진 ${S.photo.cut}장만 확인했어요.` })", app)       # 사진이 40장을 넘으면 한 줄 (수는 확장의 한도에서 와요)
        # 웹의 체크 문구는 사진을 말하지 않아요 (사진을 보내지 않아요)
        self.assertIn(": '세기 어려운 항목을 AI로 확인해요. 켜면 내 글이 AI 서비스(Anthropic)로 전송돼요. 결과는 참고용이에요.';", app)
        # 권한이 없어 건너뛴 탭에서 아이콘을 누르면 사진 확인만 이어서 돌아요 (코드 결과와 글의 AI 확인은 다시 돌리지 않아요)
        icon = app[app.index("if (PHOTOS) PHOTOS.onIcon"):app.index("// ── 결과: 교정지")]
        self.assertIn("S.photo.state === 'need-icon' && S.photo.tabId === tabId) runPhotos();", icon)
        for other in ("start(", "check(", "runJudge(", "readRest("):
            self.assertNotIn(other, icon, other)

    def test_first_use_notice_is_shown_once_more_in_the_extension_only(self):
        app = read("app.js")
        self.assertIn("S.onboarded = !!got[ONBOARD_KEY] && (!PHOTOS || !!got[PHOTO_NOTICE_KEY]);", app)
        self.assertIn("PHOTOS ? h('p', { class: 'hint', id: 'onboard-photo', text: PHOTO_NOTICE }) : null,", app)

    def test_usage_guide_is_hidden_but_kept(self):
        """12/5 카티 결정: 새 흐름은 화면만 보고 알 수 있어서 사용 가이드(첫 사용 안내, 다시 보기 단추, 웹 메뉴의 "사용 가이드")를 가려요. 코드는 남겨요."""
        app, web = read("app.js"), read("web.js")
        self.assertIn("const ONBOARD_HIDDEN = true;", app)
        self.assertIn("if (ONBOARD_HIDDEN || S.onboarded) return null;", app)
        self.assertIn("!ONBOARD_HIDDEN && S.onboarded && button('사용 안내 다시 보기'", app)
        self.assertIn("WEBUI && !ONBOARD_HIDDEN ? h('button', { type: 'button', class: 'top-btn', id: 'onboard-open', onclick: WEBUI.openGuide }, '사용 가이드') : null]));", app)      # 2026-12-07: 왼쪽 메뉴가 없어져 머리의 단추 자리로
        self.assertIn("function openGuide()", web)                                  # 코드는 그대로예요
        self.assertIn("켜면 내 글과 글 속 사진이 AI 서비스(Anthropic)로 전송돼요.", app)    # 사진이 간다는 말은 확장의 동의 창에 남아요

    def test_privacy_page_says_what_the_photo_check_does(self):
        page = read("privacy.html")
        for line in ("AI 확인을 끄면 개수와 글 안의 위치만 세요.", "처음에는 켜져 있고, 끄고 점검하면 찍지 않아요.", "원하지 않으면 점검하기를 누를 때 묻는 칸에서 끄면 돼요.",
                     "사진에 사람 얼굴이나 차 번호가 찍혀 있으면 그것도 함께 넘어가요.", "AI에는 사람이 누구인지 묻지 않고, 얼굴이 보이는지만 물어요.",
                     "사진 수, 오류의 종류, AI 사용량(토큰 수), 걸린 시간만 남아요.", "사진 확인 때만 화면을 위아래로 움직였다가 제자리로 되돌려요."):
            self.assertIn(line, page, line)
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        photos = server[server.index("async def api_photos"):server.index('@app.post("/api/timing")')]
        self.assertIn('log_event("photos", stage=stage, pictures=count, ai_ms=ms(started),', photos)       # 기록은 숫자뿐
        self.assertEqual(photos.count("log_event("), 2)
        for word in ("open(", "write", "FEEDBACK_FILE"):                        # 사진을 파일에 쓰는 코드가 없어요
            self.assertNotIn(word, photos, word)


class GetExtension(unittest.TestCase):
    """웹 화면의 "확장 프로그램 받기" (2026-12-01): 서버가 만들어 둔 zip(/extension.zip)으로 가는 보통 링크예요.
    2026-12-02 카티 결정: 점검하기 아래의 칸을 빼고, 크롬 확장 단추를 누르면 창(dialog)으로 떠요 (2026-12-07: 단추는 왼쪽 메뉴에서 머리로 옮겼어요)."""

    def test_link_is_shown_on_the_web_only(self):
        app = read("app.js")
        block = app[app.index("function getExtension()"):app.index("// 캠페인 보관함 칸: 머리의")]
        self.assertIn("if (SOURCE || Api.mock) return null;", block)             # 확장 패널 안과 예시 모드에서는 보이지 않아요
        self.assertIn("h('a', { class: 'primary', id: 'get-ext-link', href: 'extension.zip', text: '크롬 확장 프로그램 설치' })", block)
        self.assertIn("const box = h('dialog', { class: 'get-ext', id: 'get-ext', 'aria-labelledby': 'get-ext-title' },", block)
        self.assertIn("h('ol', { class: 'onboard-steps', id: 'get-ext-steps' }, EXT_STEPS.map(text => h('li', { text }))),", block)
        self.assertIn("button('닫기', 'quiet', () => box.close(), { id: 'get-ext-close' })", block)
        web = read("web.js")
        top = app[app.index("function topButtons()"):app.index("// 고른 캠페인의 머리")]
        self.assertIn("SOURCE || Api.mock ? null : h('button', { type: 'button', class: 'top-btn', id: 'side-ext', 'aria-haspopup': 'dialog', onclick: () => {", top)      # 머리의 단추가 창을 열어요
        self.assertIn("      if (box) box.showModal();", top)
        self.assertNotIn("href: '#get-ext'", web + app)
        css = read("web.css")
        self.assertNotIn(".work .get-ext", css)                                   # 닫힌 창을 보이게 만드는 규칙이 없어요 (display는 열렸을 때만)
        self.assertIn("dialog.get-ext[open] { display: grid;", css)
        # 화면 코드는 파일을 만들거나 받아 오지 않아요. 링크 하나뿐이에요 (서버가 내려줘요)
        for word in ("fetch(", "Blob", "createObjectURL", "download", "Api."):
            self.assertNotIn(word, block.replace("if (SOURCE || Api.mock) return null;", ""), word)
        self.assertEqual(app.count("extension.zip"), 2)                           # 설명 한 줄과 링크 한 곳
        view = app[app.index("function viewInput()"):app.index("// ── 점검 중")]
        self.assertLess(view.index("VOICE && VOICE.view(),"), view.rindex("getExtension(),"))    # 칸 아래 (확장 패널의 화면. 2026-12-07: 점검하기는 아래 막대로 갔어요)
        web = read("web.js")                                                     # 웹의 새 틀
        self.assertIn("      p.ext);", web)                                    # 웹: 창은 점검 카드 끝에 두고, 머리의 단추를 누를 때만 열려요

    def test_install_steps_and_how_to_close(self):
        app = read("app.js")
        steps = app[app.index("const EXT_STEPS = ["):app.index("function getExtension()")]
        order = ["zip 파일을 풀어요", "chrome://extensions", "\"개발자 모드\"를 켜요", "\"압축해제된 확장 프로그램을 로드합니다\"", "푼 폴더를 골라요",
                 "핀으로 고정", "글쓰기 화면에서 Helpry 아이콘을 눌러요"]
        at = [steps.index(word) for word in order]
        self.assertEqual(at, sorted(at))
        self.assertEqual(steps.count("',"), 5)                                     # 여섯 줄
        self.assertIn("패널은 오른쪽 위 X로 닫아요. Helpry 아이콘을 다시 눌러도 닫히지 않아요.", app)

    def test_server_gives_the_zip_at_that_address(self):
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        self.assertLess(server.index('@app.get("/extension.zip")'), server.index('@app.get("/{name:path}")'))
        self.assertIn('PUBLIC_URL_ENV = "PROMPATCH_PUBLIC_URL"', server)
        self.assertIn("PROMPATCH_PUBLIC_URL=\n", (ROOT / ".env.example").read_text(encoding="utf-8"))     # 이름만 (값은 서버에만)


class AiReference(unittest.TestCase):
    """글 AI와 사진 AI의 결과는 참고예요 (2026-12-01): 화면은 서버가 준 상태(늘 직접 볼 것)를 그대로 보여 주고, AI가 본 문장만 덧붙여요."""

    def test_judgments_about_photos_go_to_the_photo_check(self):
        app = read("app.js")
        self.assertIn("const aboutPhoto = c => c.type === 'judgment' && (c.params || {}).about === 'photo';", app)
        ask = app[app.index("const qualitative = doc =>"):app.index("function statuses(")]
        self.assertIn("&& !aboutPhoto(c)", ask)                                 # 글 AI에는 묻지 않아요
        self.assertIn("&& !isBannerItem(c)", ask)                                   # 체험단 배너 항목도 묻지 않아요 (서버의 코드가 봐요)
        self.assertIn('params.get("banner") == "top"', (ROOT / "packages/extractor" / "judge.py").read_text(encoding="utf-8"))
        subject = app[app.index("const isSubject = c =>"):app.index("function photoNeeds(")]
        self.assertIn("aboutPhoto(c) && !!(c.params || {}).question", subject)   # 사진 확인의 show가 봐요
        self.assertIn("c.params.subject, c.params.question]", app)               # 물음이 바뀌면 사진 내용 항목만 다시 물어요
        # 같은 규칙이 서버에도 있어요 (packages/extractor/judge.py, packages/extractor/photos.py)
        judge = (ROOT / "packages/extractor" / "judge.py").read_text(encoding="utf-8")
        self.assertIn('params.get("about") == "photo"', judge)
        self.assertIn('params.get("about") == "photo" and not is_penalty(c)', (ROOT / "packages/extractor" / "photos.py").read_text(encoding="utf-8"))

    def test_screen_does_not_turn_ai_answers_into_kept_or_missing(self):
        """화면 코드는 AI 결과의 상태를 바꾸지 않아요. 서버가 늘 직접 볼 것으로 줘요 (apps/api/server.py의 as_reference)."""
        app, results = read("app.js"), read("results.js")
        judge = app[app.index("async function runJudge()"):app.index("// ── 사진 확인")]
        for word in ("status =", "'kept'", "'missing'"):
            self.assertNotIn(word, judge, word)
        self.assertIn("evidence ? h('p', { class: 'note evidence' }, 'AI가 본 문장: ', h('q', { text: evidence })) : null,", results)
        self.assertIn("evidence: cond && qualitative({ conditions: [cond] }).length ? evidenceOf(r, S.res && S.res.request) : '',", app)
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        self.assertIn('AI_LEANS = {"kept": "지킨 것 같아요", "missing": "빠진 것 같아요"}', server)
        self.assertIn('by_id = {r["condition_id"]: as_reference(r) for r in judged}', server)


class ReaderSwitch(unittest.TestCase):
    """독자 엔진 스위치 (2026-12-05 카티 결정): 화면을 처음 열 때 GET /api/health로 한 번만 물어요.
    켜짐·꺼짐·모름 셋으로 나눠요. 못 닿으면 모르는 채로 둬요 (전과 같아요). 예시 모드에서는 묻지 않아요."""

    def health(self, reply: str, protocol: str = "http:"):
        node = shutil.which("node")
        if not node:
            self.skipTest("node가 없어요")
        code = (f"globalThis.location = {{ protocol: '{protocol}' }}; const calls = [];"
                "globalThis.fetch = async (url, opt = {}) => { calls.push([url, opt.method || 'GET', 'body' in opt, JSON.stringify(opt.headers || {})]); "
                + reply + " };\n" + read("mock-data.js") + "\n" + read("api.js")
                + "\n(async () => { await Api.health(); return { on: Api.readerOn(), off: Api.readerOff(), calls }; })()"
                ".then(v => process.stdout.write(JSON.stringify(v)));")
        done = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        return json.loads(done.stdout.decode("utf-8"))

    def test_on_off_and_unknown(self):
        on = self.health("return { ok: true, json: async () => ({ ok: true, reader: true }) };")
        self.assertEqual((on["on"], on["off"]), (True, False))
        self.assertEqual(on["calls"], [["/api/health", "GET", False, "{}"]])        # 글도 열쇠도 보내지 않아요
        off = self.health("return { ok: true, json: async () => ({ ok: true }) };")
        self.assertEqual((off["on"], off["off"]), (False, True))
        for broken in ("return { ok: false, json: async () => ({}) };", "throw new TypeError('닿지 못함');"):
            self.assertEqual({k: v for k, v in self.health(broken).items() if k != "calls"}, {"on": False, "off": False}, broken)
        self.assertEqual(self.health("throw new Error('부르면 안 돼요');", protocol="file:")["calls"], [])

    def test_asked_once_at_load(self):
        self.assertEqual(len(re.findall(r"Api\.health\(", read("app.js"))), 1)
        self.assertIn("askSwitch();", read("app.js"))


class ReaderCardLines(unittest.TestCase):
    """글 방향 추천 카드의 두 줄 (2026-12-10): 읽을 사람 한 줄과, 초안 결과 화면의 미리보기 첫 두 줄 (results.js)."""

    def js(self, expr: str):
        got = run_js(("analyze.js", "results.js"), expr)
        if got is None:
            self.skipTest("node가 없어요")
        return got

    def test_situation_reads_before_the_reader(self):
        cases = [{"who": "근처 직장인", "situation": "점심시간이 짧은"},          # 꾸밈말(받침 ㄴ)이면 사람 앞에 이어요
                 {"who": "동네 주민", "situation": "주말에 산책할"},             # 받침 ㄹ
                 {"who": "동네 주민", "situation": "주말마다 산책해요."},        # 문장 끝꼴이면 괄호에 (마침표는 떼요)
                 {"who": "근처 직장인", "situation": ""},
                 {"who": "반려견과 나들이하는 사람", "situation": "반려견을 데리고 다니는"}]      # 사람과 같은 낱말이면 꾸밈말을 빼요 (packages/reader와 같아요)
        self.assertEqual(self.js(f"{json.dumps(cases, ensure_ascii=False)}.map(readerWho)"),
                         ["점심시간이 짧은 근처 직장인", "주말에 산책할 동네 주민", "동네 주민 (주말마다 산책해요)", "근처 직장인", "반려견과 나들이하는 사람"])

    def test_preview_follows_the_draft(self):
        lines = [{"text": "지어낸 가게에서 제공받아 썼어요.", "from": "guide"}, {"text": "[예시] 옛 추천 문장이에요.", "from": "guess"}]
        top = "지어낸 가게에서 제공받아 썼어요."
        draft = {"blocks": [{"kind": "text", "text": top, "fixed": True, "parts": [{"text": top, "from": ["guide"], "example": False}]},
                            {"kind": "text", "text": "안녕하세요 [예시] 첫 문장이에요. 둘째 문장이에요.",
                             "parts": [{"text": "안녕하세요", "from": ["style"], "example": False},
                                       {"text": "[예시] 첫 문장이에요.", "from": ["example"], "example": True},
                                       {"text": "둘째 문장이에요.", "from": ["memo"], "example": False}]}]}
        got = self.js(f"[previewLines({json.dumps(lines, ensure_ascii=False)}, {json.dumps(draft, ensure_ascii=False)}),"
                      f" previewLines({json.dumps(lines, ensure_ascii=False)}, null), previewCopy([{{ text: '[예시] 가 [예시] 나' }}, {{ text: '다' }}])]")
        # 협찬 줄은 추천 그대로, AI 줄 자리(한 줄)는 초안의 인사 다음 첫 문장. 초안이 없으면 추천 그대로. 복사에는 [예시]가 없어요
        self.assertEqual(got[0], [lines[0], {"text": "[예시] 첫 문장이에요.", "from": "guess"}])
        self.assertEqual(got[1], lines)
        self.assertEqual(got[2], "가 나\n다")


class GuideTextInTheRequest(unittest.TestCase):
    """점검 요청에 가이드 글을 같이 보내요 (2026-12-01): 서버의 코드가 가이드 문장을 그대로 옮긴 곳(p8)을 찾는 데만 써요."""

    def test_sent_only_to_our_server_with_the_check_request(self):
        app = read("app.js")
        final = app[app.index("function finalRequest()"):app.index("// quiet: 결과 화면을 그대로 두고")]
        self.assertIn("if (!Api.mock && guide.trim() && guide.length <= GUIDE_MAX) req.guide_text = guide;", final)
        # 넣는 곳은 둘이에요: 점검 요청, 그리고 AI 초안·제목을 청할 때 (2026-12-04. 서버가 생성형 AI 금지를 가이드로 다시 판단하는 데만 써요)
        # 셋째 (2026-12-06 밤 카티 결정): 고르거나 고친 제목을 다시 볼 때. 가이드에 있는 혜택 말인지 코드가 보는 데만 쓰고 AI로 가지 않아요
        self.assertEqual(app.count("guide_text"), 3)
        self.assertIn("...(g.trim() && g.length <= GUIDE_MAX ? { guide_text: g } : {})", app[app.index("checkTitle: title =>"):])
        self.assertIn("{ ...asked, guide_text: guide }", app[app.index("async function askAi("):])
        self.assertIn("const GUIDE_MAX = 20000;", app)
        server = (ROOT / "apps/api" / "server.py").read_text(encoding="utf-8")
        self.assertIn("MAX_GUIDE = 20_000", server)                                # 화면 한도와 서버 한도가 같아요
        self.assertEqual(server.count("require_lengths(req)"), 3)                  # 점검 요청을 받는 세 곳 모두 길이를 봐요
        # 가이드 글은 AI로 가는 요청(글 AI, 사진 AI)에 들어가지 않아요
        for name in ("judge.py", "photos.py"):
            self.assertNotIn("guide_text", (ROOT / "packages/extractor" / name).read_text(encoding="utf-8"), name)

    def test_privacy_page_says_so(self):
        page = read("privacy.html")
        self.assertIn("내 글에 가이드 문장을 그대로 옮긴 곳이 있는지 찾는 데, 가이드가 AI 사용을 막는지 확인하는 데만 써요", page)
        self.assertIn("옮긴 곳을 찾는 일과 AI 사용 금지 확인은 우리 서버의 코드가 해요 (AI를 쓰지 않아요)", page)
        self.assertIn("AI 말투 초안이나 추천 제목을 청할 때도 가이드 글을 우리 서버로 같이 보내요. 이 가이드 글 전체는 AI 서비스로 보내지 않고 저장하지 않아요.", page)
        self.assertNotIn("초안을 만들 때만 우리 서버의 코드가 가이드에서 찾은 가게 정보 줄", page)      # PRIVACY.md에 맞춰 뺐어요 (2026-12-11 카티 결정)

    def test_schema_allows_it_and_keeps_it_optional(self):
        schema = json.loads((ROOT / "packages/contracts" / "check-request.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["guide_text"]["type"], "string")
        self.assertNotIn("guide_text", schema["required"])


class ResultGroups(unittest.TestCase):
    """결과를 근거 종류 세 묶음으로 (2026-12-01): 가이드 항목 / 네이버·공정위가 밝힌 것 / 참고(우리 기준). 화면만 바꿔요. 판정과 개수는 그대로예요."""

    def test_three_groups_in_every_result_list(self):
        results, app = read("results.js"), read("app.js")
        self.assertIn("const BASIS_GROUPS = [['draft', 'AI 초안 예시'], ['guide', '가이드 항목'], ['official', '네이버·공정위가 밝힌 것'], ['ours', '참고 (우리 기준)']];", results)
        self.assertIn("const basisGroup = (kind, r) => kind === 'condition' ? 'guide' : r.rule_id === 'p9' ? 'draft'", results)      # 남은 예시 문장 (2026-12-02)
        # 숫자를 우리가 정한 원칙 점검은 "참고 (우리 기준)" 묶음이에요 (이름표에 "우리 기준"이 있는 것). 판정은 서버가 준 그대로예요
        self.assertIn("(BASIS_TAGS[r.rule_id] || []).some(t => t.startsWith('우리 기준')) ? 'ours' : 'official';", results)
        tags = results[results.index("const BASIS_TAGS = {"):results.index("const tagRow")]
        ours = sorted(m.group(1) for m in re.finditer(r"\b(p\d+): \[[^\]]*우리 기준", tags))
        self.assertEqual(ours, ["p10", "p11", "p3", "p4", "p5", "p7", "p8", "p9"])          # p9는 이름표만 우리 기준이고 묶음은 "AI 초안 예시"예요
        for rule in ours:                                                          # 서버의 설명도 우리 기준이라고 말해요
            self.assertIn("우리 기준", engine.BASIS[rule] + (ROOT / "packages/checker" / "engine.py").read_text(encoding="utf-8"), rule)
        view = app[app.index("function viewResult()"):]
        self.assertEqual(view.count("byBasis("), 3)                               # 고칠 것, 직접 볼 것, 잘 지킨 것
        # 묶음은 보여 주는 차례만 바꿔요. 내 글의 번호는 지금처럼 글 앞에서부터예요 (fixNotes는 그대로)
        notes = app[app.index("function fixNotes()"):app.index("// \"점검에 필요한 것\"")]
        self.assertNotIn("basis", notes)
        self.assertIn(".sort((a, b) => firstAt(a[1]) - firstAt(b[1]))", notes)

    def test_basis_tags_match_the_engine_numbers(self):
        """카드의 "우리 기준(숫자)" 이름표는 엔진의 기준 숫자와 같아요. 공식 근거와 우리가 정한 숫자를 따로 보여 줘요."""
        results = read("results.js")
        self.assertIn(f"p4: ['네이버 안내', '우리 기준({engine.EXTRA_LINK_LIMIT}개)']", results)
        self.assertIn(f"p5: ['네이버 안내', '우리 기준({engine.CHARS_PER_PHOTO}자)']", results)
        self.assertIn(f"p8: ['네이버 안내', '우리 기준({engine.COPY_CHARS}자)']", results)
        self.assertIn("p3: ['네이버 안내', '우리 기준(반복 횟수)']", results)          # 배수는 서버 설정으로 바뀔 수 있어서 숫자를 적지 않아요
        self.assertIn("p7: ['참고', '우리 기준']", results)
        self.assertIn("p9: ['우리 기준(초안 예시)']", results)
        self.assertIn(f"p10: ['네이버 안내', '우리 기준(키워드 {engine.LIST_MIN}개)']", results)
        tags = results[results.index("const BASIS_TAGS = {"):results.index("const basisGroup")]
        self.assertEqual(sorted(re.findall(r"\bp\d+\b", tags)), sorted(engine.BASIS))    # 엔진의 원칙 점검마다 이름표가 있어요
        for rule, basis in engine.BASIS.items():                                  # 우리 기준이라고 적은 근거에는 우리 기준 이름표가 붙어요
            line = re.search(rf"\b{rule}: \[([^\]]*)\]", tags).group(1)
            if "우리 기준" in basis:
                self.assertIn("우리 기준", line, rule)
        self.assertNotIn("text: '네이버·공정위'", results)                          # 한데 묶은 예전 이름표는 쓰지 않아요

    def test_experience_checklist_is_gone(self):
        """2026-12-02 카티 결정: "내 경험이 들어갔나요" 목록을 점검 결과와 초안 아래에서 뺐어요. 남은 [예시] 알림(p9)이 그 일을 해요."""
        for name in ("results.js", "app.js", "draft.js"):
            code = read(name)
            for word in ("내 경험이 들어갔나요", "experienceList", "S.exp", "exp: new Set()", "tools.experience"):
                self.assertNotIn(word, code, (name, word))


class Notices(unittest.TestCase):
    """점검 결과의 안내(notices, 2026-12-01): 서버가 준 문장을 결과 위에 그대로 보여 줘요. 화면이 따로 판단하지 않아요."""

    def test_notices_are_shown_as_text_above_the_results(self):
        app = read("app.js")
        view = app[app.index("function viewResult()"):]
        line = "(shownResult().notices || []).map(n => h('p', { class: 'banner notice', 'data-notice': n.kind, role: 'status', text: n.note })),"
        self.assertIn(line, view)
        self.assertLess(view.index(line), view.index("h('div', { class: 'proof' },"))          # 결과(교정지와 목록)보다 위에
        self.assertEqual(app.count(".notices"), 1)                                             # 보여 주기만 해요
        schema = json.loads((ROOT / "packages/contracts" / "check-result.schema.json").read_text(encoding="utf-8"))
        self.assertNotIn("notices", schema["required"])
        self.assertEqual(schema["properties"]["notices"]["items"]["properties"]["kind"]["enum"], ["flat_paste"])
        self.assertIn('FLAT_NOTICE = "줄바꿈과 사진 정보가 빠진 채로 붙여 넣어졌어요. 글쓰기 화면에서 다시 복사하거나 확장으로 점검해 주세요."',
                      (ROOT / "packages/checker" / "engine.py").read_text(encoding="utf-8"))


class Voice(unittest.TestCase):
    """말투 카드: 지어낸 말투 3종(samples/voice)에서 말투 특징만 코드로 세요 (apps/web-legacy/style.js). AI를 부르지 않아요."""

    @classmethod
    def setUpClass(cls):
        cls.texts = {k: [(ROOT / "samples" / "voice" / f"{k}-{i}.txt").read_text(encoding="utf-8") for i in (1, 2, 3)] for k in "abcd"}
        expr = ("(() => { const T = " + json.dumps(cls.texts, ensure_ascii=False) + "; return {"
                " a: Style.card(T.a), b: Style.card(T.b), c: Style.card(T.c), d: Style.card(T.d), dTitled: Style.card(T.d.map((t, i) => `제목 ${i} 기록\n` + t)), one: Style.card([T.a[0]]), none: Style.card(['', '[사진]']),"
                " gap: { same: Style.gap(Style.card(T.a), T.a[0]), other: Style.gap(Style.card(T.c), T.a[0]),"
                " blankOnly: Style.gap(Style.card(T.a), '○○(직접 적어 주세요)'), skipsBlank: Style.gap(Style.card(T.a), T.a[0] + '\\n○○(직접 적어 주세요) 합니다') },"
                " clean: Style.clean({ phrases: ['가'.repeat(20), ...Array.from({ length: 14 }, (_, i) => '표현' + i)], opening: '나'.repeat(50),"
                " marks: { emoji_per_100: -3, favorite_emoji: ['😊', '👍', '💛', '✨'] }, endings: [{ form: '했어요요요', share: 7 }] }) }; })()")
        cls.got = run_js(("style.js",), expr)

    def setUp(self):
        if self.got is None:
            self.skipTest("node가 없어요")

    def test_three_made_up_voices_give_three_different_cards(self):
        a, b, c = self.got["a"], self.got["b"], self.got["c"]
        # a: 해요체, 짧은 문장, 이모지 많음, 인사와 마무리가 늘 같음
        self.assertEqual((a["endings"][0]["form"], a["tails"]), ("어요", [{"form": "요", "share": 1}]))
        self.assertGreaterEqual(a["marks"]["emoji_per_100"], 30)
        self.assertEqual(a["marks"]["favorite_emoji"][0], "😊")
        self.assertEqual((a["opening"], a["closing"]), ("안녕하세요 모카예요 😊", "오늘도 읽어 주셔서 감사해요 💛"))
        self.assertTrue({"진짜", "완전"} <= set(a["phrases"]))
        self.assertFalse({"안녕하세요", "모카예요", "감사해요", "좋았어요"} & set(a["phrases"]))       # 인사말과 문장 끝 낱말은 "자주 쓰는 표현"이 아니에요
        # b: 음슴체, 아주 짧은 문장, ㅋㅋ, 인사 없음
        self.assertEqual(b["tails"][0]["form"], "음")
        self.assertGreater(b["marks"]["laugh_per_100"], 0)
        self.assertEqual((b["marks"]["emoji_per_100"], b["opening"], b["closing"]), (0, "", ""))
        self.assertLess(b["sentence_length"]["median"], 12)
        # c: 합쇼체, 긴 문장, 이모지 없음
        self.assertEqual(c["endings"][0], {"form": "니다", "share": 1})          # 인사·마무리 줄은 빼고 본문 문장만 세요 (2026-12-02 저녁)
        self.assertGreater(c["sentence_length"]["median"], 25)
        self.assertEqual(c["marks"]["emoji_per_100"], 0)
        self.assertGreater(c["between_photos"]["chars_median"], a["between_photos"]["chars_median"])
        for card in (a, b, c):
            self.assertEqual((card["version"], card["made_from"]), ("0.5", 3))

    def test_greeting_and_closing_lines_are_not_counted_as_endings(self):
        """훈님 확인 (2026-12-02 저녁): 마무리 "오늘 기록 끝 ✌️"의 "끝"을 끝맺음으로 셌어요. 인사·마무리 줄은 빼고 본문 문장만 세요.
        마침표 습관과 본문 이모지(인사·마무리 줄 빼고)도 따로 세요."""
        card = self.got["d"]
        self.assertEqual((card["opening"], card["closing"]), ("안녕 다들", "오늘 기록 끝 ✌️"))
        self.assertNotIn("끝", [e["form"] for e in card["tails"]] + [e["form"] for e in card["endings"]])
        self.assertEqual(card["tails"][0]["form"], "음")
        self.assertEqual((card["marks"]["period_per_100"], card["marks"]["emoji_body_per_100"]), (0, 0))
        self.assertGreater(card["marks"]["emoji_per_100"], 0)
        # 제목을 첫 줄에 같이 붙여 넣어도(인사가 둘째 줄) 글마다 같은 줄은 끝맺음에 안 들어가요
        self.assertNotIn("들", [e["form"] for e in self.got["dTitled"]["tails"]])

    def test_card_keeps_numbers_and_short_pieces_only(self):
        """원문 문장은 카드에 없어요: 30자를 넘는 줄은 하나도 들어가지 않고, 글자 값은 모두 한도 안이에요."""
        for key in "abc":
            card = json.dumps(self.got[key], ensure_ascii=False)
            long_lines = [line.strip() for text in self.texts[key] for line in text.split("\n") if len(line.strip()) > 30]
            self.assertTrue(long_lines or key != "c")
            self.assertFalse([line for line in long_lines if line in card], key)
            strings = [v for v in self.got[key]["phrases"]] + [self.got[key]["opening"], self.got[key]["closing"]]
            self.assertTrue(all(len(v) <= 30 for v in strings))
        self.assertTrue(all(len(p) <= 12 for card in (self.got["a"], self.got["b"], self.got["c"]) for p in card["phrases"]))

    def test_one_post_makes_a_thinner_card_and_no_text_makes_none(self):
        one = self.got["one"]
        self.assertEqual((one["made_from"], one["phrases"], one["opening"], one["closing"]), (1, [], "", ""))    # 글 하나로는 버릇인지 알 수 없어요
        self.assertEqual(one["endings"][0]["form"], "어요")
        self.assertIsNone(self.got["none"])

    def test_edited_card_is_cut_to_the_limits(self):
        clean = self.got["clean"]
        self.assertEqual(len(clean["phrases"]), 10)
        self.assertEqual(clean["phrases"][0], "가" * 12)
        self.assertEqual(clean["opening"], "나" * 30)
        self.assertEqual(clean["marks"]["emoji_per_100"], 0)
        self.assertEqual(len(clean["marks"]["favorite_emoji"]), 3)
        self.assertEqual(clean["endings"], [{"form": "했어요요", "share": 1}])

    def test_gap_says_how_far_a_text_is_from_the_card(self):
        """말투 수치 차이: 같은 말투의 글은 0에 가깝고, 다른 말투의 카드와는 멀어요. 빈칸(○○) 줄은 빼고 봐요."""
        gap = self.got["gap"]
        self.assertLess(gap["same"]["total"], 0.15)
        self.assertLess(gap["same"]["ending"], 0.1)
        self.assertGreater(gap["other"]["total"], gap["same"]["total"] + 0.3)
        self.assertGreater(gap["other"]["ending"], 0.7)              # 해요체 글과 합쇼체 카드
        self.assertGreater(gap["other"]["emoji"], 0.3)
        self.assertIsNone(gap["blankOnly"])
        self.assertEqual(gap["skipsBlank"], gap["same"])

    def test_style_code_never_leaves_the_device(self):
        """말투를 세는 코드에는 서버·저장·화면 코드가 없어요. 받은 글자만 봐요."""
        code = read("style.js")
        for word in ("fetch(", "Api.", "XMLHttpRequest", "sendBeacon", "WebSocket", "chrome.", "localStorage", "document", "window"):
            self.assertNotIn(word, code, word)
        self.assertIsNone(re.search(r"\bS\.", code))


class DraftBox(unittest.TestCase):
    """초안 칸 (apps/web-legacy/draft.js): AI 말투 초안 단추 하나, AI 금지 캠페인의 경고, 가이드 확인 칸.
    2026-12-04 밤 카티 결정: 금지 캠페인에서 AI 없이 만들던 가이드 뼈대는 없앴어요. 금지 캠페인도 경고를 본 뒤 AI 초안을 만들어요."""

    @classmethod
    def setUpClass(cls):
        named = {"conditions": [{"id": "x", "type": "outside_draft", "label": "추가 안내사항 (생성형 AI 금지)", "countable": False, "params": {},
                                 "guide_quote": {"text": "", "start": 0, "end": 0}}]}        # ai_ban 칸이 없는 옛 저장 캠페인
        quote = {"text": "  - 생성형 AI는 글 작성에 이용 불가 ", "start": 0, "end": 22}
        doc = json.loads((ROOT / "packages/contracts" / "conditions.example-3.json").read_text(encoding="utf-8"))
        cases = [doc, {**named, "ai_ban": {"banned": True, "quotes": [quote]}}, {**named, "ai_ban": {"banned": False, "quotes": []}}, named,
                 {**named, "ai_ban": {"banned": True, "quotes": []}}]
        made = {"title": "[예시] 지어낸 제목", "blocks": [{"kind": "text", "text": "[예시] 지어낸 문장이에요.", "parts": []}]}      # 서버가 돌려준 AI 초안 모양
        expr = ("(() => { const made = " + json.dumps(made, ensure_ascii=False) + ";"
                " const cases = " + json.dumps(cases, ensure_ascii=False) + ";"
                " const hold = n => Array.from({ length: n }, () => ({ status: 'hold', label: '지어낸 항목', note: '직접 봐 주세요' }));"
                " const p9 = { status: 'missing', rule_id: 'p9', label: 'x', note: 'x' }, miss = { status: 'missing', label: 'y', note: 'y' };"
                " const say = list => list.map(t => `${t.key}:${t.do}:${t.what}`);"
                " const todos = [say(Draft.todo({ items: 9, kept: 7, examples: 3, chars_short: 1240, photos: 12 }, [p9, miss, miss, ...hold(2)])),"
                " say(Draft.todo({ items: 0, kept: 0, examples: 21, chars_short: 0, photos: 10 }, [p9, ...hold(10)])),"
                " say(Draft.todo({ items: 4, kept: 4, examples: 0, chars_short: 0, photos: 0 }, []))];"
                " const mixed = { title: '[예시] 지어낸 제목', blocks: [{ kind: 'text', text: 'a', fixed: true, parts: [{ text: 'a', from: ['guide'], example: false }] },"
                " { kind: 'text', text: 'b c', parts: [{ text: 'b', from: ['style'], example: false }, { text: '[예시] c', from: ['example'], example: true }] },"
                " { kind: 'photo', text: '[사진 1: 입구]', parts: [] }, { kind: 'text', text: '가는 길', parts: [{ text: '가는 길', from: ['head'], example: false }] },"
                " { kind: 'text', text: 'd e', parts: [{ text: '[예시] d', from: ['example'], example: true }, { text: '[예시] e', from: ['example'], example: true }] },"
                " { kind: 'text', text: 'f', parts: [{ text: 'f', from: ['memo'], example: false }] }] };"
                " const where = Draft.places(mixed).map(p => `${p.n}:${p.name}:${p.examples}`);"
                " const says = [Draft.placeSay(Draft.places(mixed)), Draft.placeSay(Draft.places({ ...mixed, title: '제목' })), Draft.placeSay(Draft.places({ title: '[예시] 제목', blocks: [] })), Draft.placeSay([])];"
                " const tile = say(Draft.todo({ items: 2, kept: 2, examples: 4, chars_short: 0, photos: 0 }, [p9], says[0]));"
                " return { where, says, tile, todos, text: Draft.textOf(made), ban: cases.map(c => Draft.banned(c)), why: cases.map(c => Draft.banReason(c)), request: Draft.requestOf(null),"
                " mark: Draft.AI_MARK, copied: Draft.AI_COPIED, left: Draft.examplesLeft(3) }; })()")
        cls.got = run_js(("draft.js",), expr)

    def setUp(self):
        if self.got is None:
            self.skipTest("node가 없어요")

    def test_ban_comes_only_from_the_ai_ban_field(self):
        # 생성형 AI 금지는 조건 목록의 ai_ban 칸으로만 알아요 (2026-12-03). 화면은 판단하지 않아요: 항목 이름에 금지라는 말이 있어도 칸이 없으면 아니에요
        self.assertEqual(self.got["ban"], [False, True, False, False, True])
        # 금지로 본 까닭: 걸린 가이드 문장 (결정 21). 문장 없이 금지로 온 캠페인은 직접 보라고 해요
        self.assertEqual(self.got["why"], ["", '금지로 본 까닭: "- 생성형 AI는 글 작성에 이용 불가"', "", "", "금지로 본 문장은 못 찾았어요. 가이드를 직접 봐 주세요."])
        # 칸이 없는 옛 저장 캠페인을 화면이 옛 규칙으로 채우지 않아요 (2026-12-04). AI 초안·제목을 청할 때 가이드 글을 같이 보내고,
        # 서버가 금지로 보면 돌려준 칸(ai_ban)을 조건 목록에 받아 적어요
        draft_js, app_js = read("draft.js"), read("app.js")
        for gone in ("withBan", "LEGACY_AI_BAN", "tools.guide"):
            self.assertNotIn(gone, draft_js + app_js, gone)
        self.assertIn("const d = await askAi(Api.draft, request);", app_js)
        self.assertIn("return askAi(Api.title, {", app_js)
        ask = app_js[app_js.index("async function askAi("):app_js.index('// "추천 제목 받기"')]
        self.assertIn("{ ...asked, guide_text: guide }", ask)
        # 금지 캠페인에서 "알겠습니다"를 눌렀을 때만 확인 칸(ban_ack)을 같이 보내요 (2026-12-04 밤)
        self.assertIn("const asked = typeof Draft === 'object' && Draft.banned(S.doc) && Draft.banAck() ? { ...request, ban_ack: true } : request;", ask)
        self.assertEqual((draft_js + app_js + read("results.js")).count("ban_ack"), 2)       # 보내는 곳은 한 곳뿐이에요 (설명 한 줄과 코드 한 줄)
        self.assertIn("if (why.ai_ban) for (const doc of [S.doc, S.original]) if (doc) doc.ai_ban = why.ai_ban;", ask)
        self.assertIn("data.ai_ban ? { ai_ban: data.ai_ban } : {}", read("api.js"))

    def test_ai_mark_stays_on_the_screen_and_out_of_the_copied_text(self):
        """2026-12-01 카티 결정: "AI로 만든 초안이에요"는 화면의 초안 위에만 보여 주고, 복사하는 글에는 넣지 않아요 (그대로 올리면 발행 글에 남아요).
        대신 AI 초안을 복사할 때 안내를 띄워요. 근거와 남은 확인은 solo의 근거 문서에 있어요 (원문 확인 전)."""
        mark = self.got["mark"]
        self.assertEqual(mark, "AI로 만든 초안이에요.")
        self.assertEqual(self.got["copied"], "AI로 만든 초안을 복사했어요. 내 경험으로 고쳐 쓴 뒤 올려 주세요.")
        self.assertNotIn(mark, self.got["text"])
        shown = read("draft.js")
        self.assertNotIn("aiTextOf", shown)                                                    # 표시 줄을 끼워 넣던 코드는 없어요
        self.assertIn("tools.copy(textOf(d), btn, '복사했어요');", shown)                      # 초안 글 그대로 복사해요
        self.assertIn("const [topCopy, ...topSaid] = d ? copier() : [];", shown)        # 복사 단추는 초안 위에 하나예요 (2026-12-06)
        self.assertIn("copied.textContent = AI_COPIED;", shown)                                  # 복사하면 안내를 띄워요
        self.assertIn("d ? aiMark(d, doc) : null,", shown)
        self.assertIn("h('p', { class: 'ai-mark', id, text: AI_MARK })", shown)      # 금지 캠페인이 아니면 그대로예요 (2026-12-11: 금지면 경고 줄)      # 화면의 표시는 그대로 (2026-12-06: 초안 제목 옆. 리릭님 화면: 그 옆에 복사 단추)
        code = read("draft.js")
        self.assertIn("이 기능은 생성형 AI(Claude)로 초안을 만들어요.", code)                 # 처음 누를 때 먼저 알리는 문구
        for words in ("생성형 AI(Anthropic의 Claude)", "가이드 항목 읽기", "AI로 확인하기", "AI 말투 초안", "AI로 만든 초안이에요"):
            self.assertIn(words, read("privacy.html"), words)                                  # 사전 고지: 생성형 AI를 쓰는 네 곳

    def test_one_ai_button_and_the_ban_campaign_warns_first(self):
        """금지 캠페인도 보통 캠페인도 초안을 만드는 길은 하나예요. 금지 캠페인의 뼈대 길은 없어요 (2026-12-04 밤 카티 결정).
        2026-12-05 카티 결정: 초안 탭과 AI 단추는 없어요. "점검하기"에서 "초안 만들기"를 고르면 확인 창(Draft.confirm)을 하나씩 지난 뒤 만들어요."""
        code, web = read("draft.js"), read("web.js")
        self.assertIn("h('h2', { id: 'draft-box-title', text: banned(doc) ? '초안 · 이 캠페인은 AI 사용이 금지돼 있어요' : '초안' }),", code)
        for gone in ("skeleton", "뼈대 만들기", "draft-make", "소제목 자리", "draft-ai'", "makeAi", "banOkBox", "banWarn("):
            self.assertNotIn(gone, code + web, gone)
        self.confirm_step(code)
        self.warn_step(code)

    def chain(self, code):
        return code[code.index("async function confirm("):code.index("// AI 말투 초안: AI를 한 번 불러요")]

    def warn_step(self, code):
        """2026-12-04 밤 카티 결정: 금지로 잡힌 캠페인도 AI 초안·추천 제목을 막지 않아요. 고르면 금지로 본 가이드 문장과 함께 먼저 경고하고,
        "알겠습니다"를 눌러야 만들어요. 누른 것은 저장하지 않고, 다른 가이드·캠페인으로 가면 다시 물어요. 2026-12-05부터 가운데 뜨는 창이에요."""
        self.assertIn("const BAN_WARN = '이 캠페인은 가이드가 AI 사용을 막고 있어요.';", code)
        chain = self.chain(code)
        # 경고 창은 warnBan 한 곳이에요 (2026-12-06 밤: 초안을 쓰기 전 독자 엔진을 돌릴 때도 같은 창을 써요)
        self.assertIn("if (!await warnBan(doc)) return false;", chain)
        warn = code[code.index("async function warnBan(doc) {"):code.index("async function confirm(doc, at, notice = null) {")]
        self.assertIn("modal({ id: 'ban-warn', title: BAN_WARN, lines: [banReason(doc), BAN_WARN_MORE], opener, ok: { label: '알겠습니다', id: 'ban-warn-ok' } })", warn)
        self.assertIn("if (!banned(doc) || banAck) return true;", warn)
        self.assertLess(chain.index("if (banned(doc)) {"), chain.index("} else if (!banOk) {"))     # 금지 캠페인에는 확인 칸 대신 경고
        self.assertIn("banAck = true;", warn)
        self.assertIn("banOk = false; banAck = false; nameOk = false; },", code)       # forget(): 캠페인마다 다시 물어요
        for kept_nowhere in ("store.js", "vault.js"):
            self.assertNotIn("banAck", read(kept_nowhere))                                # 저장하지 않아요
        self.assertNotIn("뼈대와 점검만 드려요", code)                                    # 이제 막지 않아요
        app, results = read("app.js"), read("results.js")
        # 추천 제목·글 방향 추천도 같은 확인 창을 써요. 창을 다 지나야 AI를 불러요
        self.assertIn("const confirmAi = (notice = null) => Draft.confirm(S.doc, { product: productNow, setProduct }, notice);", app)
        self.assertEqual(app.count("confirm: () => confirmAi()"), 1)      # 추천 제목만이에요. 글 방향 추천은 단추 없이 자동으로 받아요 (2026-12-06 밤)
        auto = app[app.index("function autoReader(making = false) {"):app.index("// 초안 화면의 한 줄: 추천 없이 만든 까닭")]
        # 부르는 자리는 셋이에요: 가이드를 다 읽은 뒤, 같은 가이드로 다시 점검할 때, 초안을 쓰기 전 (2026-12-06 밤 카티 결정)
        self.assertIn("  await check({ quiet: true });\n  if (S.view === 'result' && S.readGuide === guide) autoReader();", app.replace("\r\n", "\n"))
        self.assertIn("else if (S.aiState === 'done') autoReader();", app)
        self.assertIn("prepare: () => autoReader(true), readerNote,", app)
        self.assertIn("if (S.reader && S.reader.guide === guide) return Promise.resolve(S.reader.result);", auto)      # 받아 뒀으면 다시 부르지 않아요
        self.assertIn("if (last && last.state === 'busy') return last.promise;", auto)                                  # 받는 중이면 같은 요청을 기다려요
        self.assertIn("Api.readerOn() ? h('p', { class: 'hint', id: 'reader-sends', text: READER_SENDS }) : null,", app)   # 무엇이 가는지 먼저 알려요
        # 금지 캠페인 (2026-12-06 밤 카티 결정): 점검만 할 때는 창 없이 받지 않고 한 줄로 알려요. 경고 창은 초안을 만들 때만 떠요
        ban = "if (!(making ? await Draft.warnBan(S.doc) : !Draft.banned(S.doc) || Draft.banAck())) return stop('declined', READER_SAY.declined);"
        self.assertIn(ban, auto)
        self.assertLess(auto.index(ban), auto.index("askAi(Api.reader, request)"))
        self.assertNotIn("READER_BAN_MORE", app)
        self.assertIn("if (onTitle.confirm && !await onTitle.confirm()) return;", results)
        self.assertLess(results.index("if (onTitle.confirm && !await onTitle.confirm()) return;"), results.index("const got = await onTitle();"))
        for gone in ("onReader.confirm", "await onReader()", "reader-ask", "reader-keywords"):      # 받기 단추와 키워드 칸은 없어요 (2026-12-06 밤 카티 결정)
            self.assertNotIn(gone, results + app, gone)

    def confirm_step(self, code):
        """2026-12-04 카티 결정: AI 금지로 잡히지 않은 캠페인에서도, 초안·추천 제목을 만들기 전에 블로거가 가이드를 확인했다고 눌러요.
        금지로 잡힌 캠페인에는 이 칸 대신 경고가 떠요 (warn_step). 눌렀다는 것은 저장하지 않고, 다른 가이드·캠페인으로 가면 잊어요.
        2026-12-05: 확인 칸은 창 안에 있고, 누르기 전에는 확인 단추가 꺼져 있어요. 제품 이름도 창으로 먼저 물어요 (#142)"""
        self.assertIn("const BAN_OK = '가이드에 AI 사용 금지가 없는지 확인했어요';", code)
        chain = self.chain(code)
        self.assertIn("ok: { label: '확인', id: 'ban-ok-go', on: () => box.checked } }", chain)      # 누르기 전에는 확인 단추가 꺼져 있어요
        self.assertIn("const box = h('input', { type: 'checkbox', id: 'draft-ban-ok' });", chain)      # 처음에는 비어 있어요
        self.assertIn("ok: { label: '이 이름으로', id: 'product-ok', on: () => !!at.product().trim() } }", chain)     # 이름을 적어야 다음으로
        self.assertLess(chain.index("product-ask"), chain.index("if (banned(doc)) {"))
        self.assertNotIn("banOk", read("store.js"))                                       # 저장하지 않아요
        self.assertNotIn("innerHTML", code)

    def test_check_result_is_shown_with_the_ai_draft(self):
        """초안을 점검기로 본 결과(초안 결과의 left)를 초안 옆에 같이 보여 줘요. 잘 지킨 것은 빼고, 쉬운 말로.
        2026-12-07 카티 결정: 남은 일은 목록 위의 칩이고, 칩을 누르면 그 묶음만 보여요. 0인 칩은 없어요.
        2026-12-08 카티 결정: 고칠 것 · 사진에서 확인할 것 · 직접 확인할 것 · 더 다듬기 네 묶음이고, 묶음 이름은 묶음 제목에만 써요."""
        code = read("draft.js")
        # 남은 [예시](p9)는 초안 결과에서 고칠 것이 아니라 바꿀 곳이에요 (2026-12-06 카티 결정). 상태 값은 그대로이고 화면에서만 따로 보여 줘요
        self.assertIn("const miss = of('missing').filter(x => x.rule_id !== 'p9'), holds = of('hold');", code)
        self.assertIn("const groupOf = x => (typeof checkGroup === 'function' ? checkGroup(x, conds) : 'look');", code)      # 나누는 규칙은 점검 결과 화면과 같은 것
        self.assertIn("`바꿀 곳 ${placeSay(where)} · 예시 문장 ${d.examples}곳`", code)
        self.assertIn("basisGroup('principle', x) === 'ours' ? h('span', { class: 'hint', text: ' · 참고 (우리 기준)' })", code)     # 결과 화면과 같은 묶음 이름표
        self.assertNotIn("x.status === 'missing' ? '고칠 것' : '직접 볼 것'", code)                  # 항목 앞에 묶음 이름을 붙이지 않아요
        self.assertIn("h('strong', { text: x.label }), ours(x), h('br'), x.note);", code)
        self.assertIn("if (!Array.isArray(d.left)) return [reader, tips];", code)
        self.assertIn("groupChips('draft', '남은 일', groups.map(([id, label, cls]) => ({ id, label, cls }))),", code)
        self.assertIn("groups.map(([id, , , ...kids]) => groupPanel('draft', id, kids)))];", code)   # 점검했다는 줄은 맨 위에 한 번만 (2026-12-10)
        self.assertEqual(code.count("text: '초안을 그대로 점검한 결과예요"), 1)
        self.assertNotIn("같은 말 ${", code)                                                # 묶음 이름 "같은 말 N개"는 쓰지 않아요 (2026-12-10)
        self.assertNotIn("todoStrip", code)
        # 직접 볼 것은 접어 두고 같은 말은 묶어요 (2026-12-06). 묶는 코드는 점검 결과 화면과 같은 것이에요
        self.assertIn("sameNote(look.map(r => ({ r }))).map(same)", code)
        self.assertIn("function sameNote(entries) {", read("results.js"))
        self.assertNotIn("function sameNote", read("app.js"))
        self.assertNotIn("innerHTML", code)

    def test_places_count_paragraphs_not_sentences(self):
        """바꿀 곳 (2026-12-06 카티 결정): 예시 문장이 든 문단마다 하나로 세요 (예시인 제목도 하나). 이름은 바로 위 소제목이에요.
        인사만 있는 문단, 메모와 맞는 문장만 있는 문단, 코드가 넣은 줄, 사진 자리는 바꿀 곳이 아니에요."""
        self.assertEqual(self.got["where"], ["1:제목:1", "2:첫머리:1", "3:가는 길:2"])
        self.assertEqual(self.got["says"], ["2문단과 제목", "2문단", "제목", ""])
        self.assertEqual(self.got["tile"], ["examples:내 경험으로 바꾸기:바꿀 곳 2문단과 제목 · 예시 4곳"])

    def test_todo_and_draft_request(self):
        """"가이드 점검 통과" 표시 대신 남은 일을 칸으로 보여 줘요 (2026-12-06 카티 결정. 전에는 "가이드 항목 N개 중 M개 반영 · 남은 일" 한 줄).
        0인 것은 빼요. 고칠 것은 남은 예시(p9)를 빼고 세고, 모자란 글자 수는 같은 칸에 붙여요. 가이드 항목이 모두 직접 볼 것이어도 "0개 중 0개"가 나오지 않아요."""
        self.assertEqual(self.got["todos"], [
            ["fix:가이드에 맞게 고치기:고칠 것 2개 · 글 1,240자 더", "examples:내 경험으로 바꾸기:예시 문장 3곳", "photos:사진 넣기:사진 자리 12곳", "look:직접 확인하기:직접 볼 것 2개"],
            ["examples:내 경험으로 바꾸기:예시 문장 21곳", "photos:사진 넣기:사진 자리 10곳", "look:직접 확인하기:직접 볼 것 10개"],
            ["none:할 일:남은 일 없음"]])
        self.assertNotIn("개 반영", read("draft.js").split("function todo(")[1])
        self.assertNotIn("통과", read("draft.js"))
        self.assertEqual(self.got["left"], "예시 문장이 3곳 남아 있어요. 내 경험으로 바꿔 주세요.")      # 복사할 때 (서버의 p9와 같은 말)
        request = self.got["request"]
        self.assertEqual(request, {"version": "0.7", "style_card": None})            # 메모는 보내지 않아요 (2026-12-02)
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema가 없어요")
        schema = json.loads((ROOT / "packages/contracts" / "draft-request.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(request)), [])

    def test_promreader_strip_names_and_faces(self):
        """PromReader 띠 (2026-12-06 카티 결정): 저장된 옛 추천에는 서버가 준 이름표로 글자·이름을 다시 붙여요 (AI를 부르지 않아요).
        캐릭터 그림은 이 서버에 둔 16장뿐이고, 글자가 16가지 꼴일 때만 주소를 만들어요."""
        names = ("{ order: ['read', 'time', 'value', 'shape'], axes: {"
                 " read: { title: '읽는 법', sides: { skim: { letter: 'Q', label: '훑어봐요' }, full: { letter: 'T', label: '끝까지 읽어요' } } },"
                 " time: { title: '찾는 때', sides: { now: { letter: 'G', label: '지금 쓸 것' } } },"
                 " value: { title: '고르는 기준', sides: { worth: { letter: 'V', label: '실속' } } },"
                 " shape: { title: '글 꼴', sides: { story: { letter: 'J', label: '겪어 본 듯이' } } } },"
                 " types: { 'skim.now.worth.story': '지금 이름' } }")
        expr = ("(() => { const names = " + names + ";"
                " const old = { code: 'GHWV', name: '옛 이름', size: 1, axes: [['read', 'skim'], ['time', 'now'], ['value', 'worth'], ['shape', 'story']]"
                ".map(([axis, side]) => ({ axis, side, title: '옛 축', label: '옛 말', say: '받을 때의 까닭' })) };"
                " const got = renamed(old, names), odd = { ...old, axes: old.axes.map((a, i) => (i ? a : { ...a, side: 'unknown' })) };"
                " return { code: got.code, name: got.name, labels: got.axes.map(a => a.label), says: got.axes.map(a => a.say), kept: [old.code, got.size],"
                " none: renamed(old, null).code, odd: renamed(odd, names).code, full: renamed({ ...old, axes: old.axes.map((a, i) => (i ? a : { ...a, side: 'full' })) }, names),"
                " empty: renamed(null, names) }; })()")
        got = run_js(["analyze.js", "results.js"], expr)
        self.assertEqual((got["code"], got["name"]), ("QGVJ", "지금 이름"))
        self.assertEqual(got["labels"], ["훑어봐요", "지금 쓸 것", "실속", "겪어 본 듯이"])
        self.assertEqual(got["says"], ["받을 때의 까닭"] * 4)                      # 까닭 문장은 받을 때 그대로예요
        self.assertEqual(got["kept"], ["GHWV", 1])                               # 저장된 것은 고치지 않아요
        self.assertEqual((got["none"], got["odd"]), ("GHWV", "GHWV"))            # 이름표가 없거나 모르는 값이 있으면 받은 그대로
        self.assertEqual((got["full"]["code"], got["full"]["name"]), ("TGVJ", "옛 이름"))      # 이름표에 그 유형 이름이 없으면 받은 이름을 둬요
        self.assertIsNone(got["empty"])
        code = read("results.js")
        self.assertIn("const READER_CODE = /^[QT][GP][VM][JB]$/;", code)
        self.assertIn("src: `assets/promreader/${code}.png`, alt: ''", code)
        self.assertEqual(code.count("h('img'"), 1)                              # 화면의 그림은 이 캐릭터 하나뿐이에요
        faces = sorted(p.name for p in (FE / "assets" / "promreader").iterdir())
        self.assertEqual(faces, sorted("".join(c) + ".png" for c in itertools.product("QT", "GP", "VM", "JB")))
        for name in faces:                                                     # 글자·위치 같은 덧붙은 정보가 없는 PNG예요
            data, kinds, at = (FE / "assets" / "promreader" / name).read_bytes(), set(), 8
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", name)
            while at < len(data):
                kinds.add(data[at + 4:at + 8])
                at += 12 + int.from_bytes(data[at:at + 4], "big")
            self.assertEqual(kinds, {b"IHDR", b"IDAT", b"IEND"}, name)
            self.assertLess(len(data), 80_000, name)

    def test_number_badges_link_text_and_cards(self):
        """번호표 (2026-12-06 카티 결정): 글 속 번호는 자리마다 붙는 단추이고, 이 화면 안의 글에서만 움직여요.
        추천의 글자표(가·나·다)는 추천에 그 칸이 있고 내 글에도 그 자리가 있을 때만 붙어요."""
        code = read("results.js")
        self.assertIn("if (r.n && r.start === a) out.push(numBadge(r.n));", code)
        self.assertNotIn("h('sup'", code)
        self.assertIn("onclick: badgeClick }", code)
        moves = code[code.index("const REC = "):code.index("function paint(")]
        for word in ("chrome.", "Panel.", "fetch(", "window.scrollTo", "innerHTML"):      # 확장에서도 패널 안의 글만: 네이버 화면을 움직이지 않아요
            self.assertNotIn(word, moves, word)
        expr = ("(() => { const r = { click: { title: { text: 't', locked: false }, first_lines: { lines: [{ text: 'a', from: 'guess' }], locked: false },"
                " cover_photo: { text: 'p', locked: false } } };"
                " const at = (text, rr = r) => [...recPlaces({ title: 'x', draft_text: text }, rr)].join();"
                " return [at('첫 줄\\n[사진]\\n둘째 줄'), at('사진 없는 글'), at(''), at('글\\n[사진]', { click: { title: { locked: true, text: null } } }), at('글', null)]; })()")
        got = run_js(["analyze.js", "results.js"], expr)
        self.assertEqual(got, ["title,first_lines,cover_photo", "title,first_lines", "title", "title", ""])

    def test_draft_code_never_sends_or_stores(self):
        code = read("draft.js")
        for word in ("fetch(", "Api.", "XMLHttpRequest", "chrome.", "localStorage", "sessionStorage", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertIsNone(re.search(r"\bS\.", code))


class VoiceAndDraftOnTheScreen(unittest.TestCase):
    """2026-12-01에 되살린 말투 카드·초안 틀이 화면에 붙는 모양. 로그인·결제·플랜은 되살리지 않았어요."""

    def test_voice_card_reads_own_posts_only_and_keeps_the_card_only(self):
        """말투 카드: 원문을 서버로 보내거나 저장하지 않아요. 저장하는 것은 쌓인 카드(글 지문·가이드 지문·날·카드), 합친 카드, 내 블로그 아이디뿐이에요.
        2026-12-05 카티 결정: 점검이나 초안을 고를 때 넣은 글로 한 장씩 쌓여요. 확장의 "내 말투로 등록"도 같은 목록에 쌓아요:
        확장(chrome.tabs가 있을 때)에서만, 누를 때만, 본인 블로그 글일 때만 읽어요. 카드 고치기와 다시 만들기는 없어요."""
        code = re.sub(r"//.*", "", read("voice.js"))
        self.assertEqual(sorted(set(re.findall(r"chrome\.[\w.]+", code))), [
            "chrome.scripting", "chrome.scripting.executeScript", "chrome.tabs", "chrome.tabs.onActivated.addListener",
            "chrome.tabs.onUpdated.addListener", "chrome.tabs.query"])
        for word in ("fetch(", "Api.", "XMLHttpRequest", "sendBeacon", "WebSocket", "innerHTML", "voice-agree", "voice-edit", "voice-again", "voice-paste"):
            self.assertNotIn(word, code, word)
        self.assertEqual(re.findall(r"Store\.set\(\{([^}]+)\}", code), [" [ME]: { blogId: id ", " [LIST]: items.length ? items : null, [KEY]: merged "])
        self.assertIn("const KEY = 'pp.style', LIST = 'pp.voices', ME = 'pp.me';", code)
        self.assertIn("const MAX = 10;", code)
        stack = code[code.index("async function stack("):code.index("async function readHere(")]
        self.assertLess(stack.index("if (fromOurDraft(body))"), stack.index("Style.card("))          # 우리 초안과 거의 같은 글은 카드를 만들지 않아요
        self.assertIn("const card = Style.card([body], [String(title || '').trim()]);", stack)
        self.assertIn("items = [{ id, guide: g, at: Calendar.today(), card }, ...items.filter(x => x.id !== id && !(g && x.guide === g))].slice(0, MAX);", stack)
        self.assertNotIn("text", re.sub(r"bodyOnly\(text\)", "", stack.split("\n", 1)[1]))      # 원문은 카드만 만들고 남기지 않아요
        self.assertIn("'내 글이 아니면 지워 주세요.'", code)
        grab = code[code.index("function grabPost("):code.index("const PromPatchVoice")]
        self.assertEqual(sorted(set(re.findall(r"\.(\w+)\(", grab))), ["querySelector"])               # 찾기만 해요
        self.assertIn("'.se-viewer .se-main-container'", grab)
        self.assertEqual(code.count("executeScript"), 1)
        read_here = code[code.index("async function readHere"):code.index("async function drop(")]
        self.assertLess(read_here.index("if (!here.can)"), read_here.index("executeScript"))          # 누른 지금 본인 글인지 다시 보고 읽어요
        self.assertIn("await stack(got.request.draft_text, found.title || got.request.title)", read_here)   # 같은 목록·같은 지문·같은 한도
        self.assertIn("if (!TABS) return;", code)                                  # 웹에서는 탭을 보지 않아요
        self.assertIn("TABS ? button('내 말투로 등록', 'quiet', readHere, { id: 'voice-read', disabled: !here.can }) : null,", code)
        self.assertIn("if (id !== me) return { can: false, why: '다른 사람의 글이에요. 내 블로그 글에서만 등록할 수 있어요.' };", code)
        app = read("app.js")
        self.assertIn("if (VOICE && S.draft.trim()) await VOICE.stack(S.draft, S.extra.title, currentGuide()).catch(() => {});", app)
        self.assertIn("if (found && typeof PromPatchVoice === 'object') PromPatchVoice.rememberMe(tab.url || '');", (ROOT / "apps/extension" / "panel.js").read_text(encoding="utf-8"))

    def test_no_card_from_a_post_that_is_nearly_our_draft(self):
        """우리가 만든 초안을 거의 그대로 점검하면 말투 카드를 쌓지 않아요 (2026-12-05 카티 결정). 보관함에는 초안 지문만 있어요 (지어낸 글)."""
        draft = ("[예시] 지어낸 바다숲 녹차 스틱을 아침마다 한 잔씩 타 마셨어요. 물에 잘 풀려서 출근 준비할 때 편했어요. "
                 "[예시] 쌉쌀한 맛이 적어서 처음 마시는 분도 괜찮을 것 같아요. 한 포에 한 잔이라 양을 맞추기 쉬웠어요. "
                 "[예시] 작은 스틱이라 서랍에 챙겨 두기 좋았어요. 회사에서도 뜨거운 물만 있으면 바로 마실 수 있었어요.")
        edited = (draft.replace("[예시] ", "").replace("아침마다", "매일 아침").replace("편했어요", "정말 편했어요")
                  .replace("괜찮을 것 같아요", "괜찮겠어요"))
        mine = ("주말에 동네 빵집에 다녀왔어요. 갓 나온 소금빵이 따뜻해서 바로 하나 먹었어요. "
                "창가 자리에 앉아 커피를 마시며 책을 조금 읽었어요. 다음에는 친구랑 같이 가 보려고요.")
        got = run_js(("calendar.js", "reader.js", "style.js", "voice.js"),
                     "(async () => { const saved = {}; globalThis.Store = { web: true, get: async () => ({}), set: async o => Object.assign(saved, o) };"
                     " globalThis.document = { getElementById: () => null };"
                     " const print = Style.sketch(%s); globalThis.PromPatchVault = { prints: () => [print] };"
                     " const V = PromPatchVoice; await V.load();"
                     " const same = await V.stack(%s, '', 'g1'); const light = await V.stack(%s, '', 'g2'); const own = await V.stack(%s, '', 'g3');"
                     " return { same, light, own, n: V.list().length, near: Style.overlap(print, %s), far: Style.overlap(print, %s),"
                     " print, kept: JSON.stringify(print) }; })()"
                     % tuple(json.dumps(x, ensure_ascii=False) for x in (draft, draft, edited, mine, edited, mine)))
        if got is None:
            self.skipTest("node 없음")
        self.assertEqual((got["same"], got["light"], got["own"], got["n"]), (False, False, True, 1))
        self.assertGreaterEqual(got["near"], 0.5)                 # 조금 고친 초안도 기준(0.5) 위예요
        self.assertLess(got["far"], 0.1)
        self.assertLessEqual(len(got["print"]), 64)               # 지문은 숫자 64개까지
        self.assertTrue(all(isinstance(x, int) for x in got["print"]))
        self.assertNotIn("녹차", got["kept"])                      # 지문에 글자가 없어요
        code, app = read("vault.js"), read("app.js")
        self.assertIn("items[id] = { ...c, aiPrints: [print, ...(c.aiPrints || [])].slice(0, PRINTS) };", code)      # 캠페인에 두니 같이 지워져요
        self.assertIn("draft: draftAndPrint,", app)
        self.assertIn("await VAULT.addPrint(id, Style.sketch(", app)
        # 마지막 초안과 메모 (2026-12-06 카티 결정): 그 캠페인에 같이 둬요. 캠페인을 지우면 같이 지워지고, 그릴 수 없는 모양은 두지도 돌려주지도 않아요
        self.assertIn("items[id] = { ...c, made: madeOf({ made: { result, memo, ...(same ? { edited: c.made.edited } : {}) } }) };", code)
        self.assertIn("if (!c || !madeOk(result)) return;", code)
        self.assertIn("...(madeOf(c) ? { made: madeOf(c) } : {}),", code)                                 # 가져오기도 그릴 수 있는 모양만
        self.assertIn("if (mine !== turn) return;", read("draft.js"))                                    # 늦게 온 초안은 다른 캠페인에 두지 않아요
        self.assertIn("const id = S.campaign;", app)
        self.assertIn("keep: (draft, memo) => { if (VAULT && S.campaign) VAULT.keepMade(S.campaign, draft, memo).catch(() => {}); },", app)
        self.assertIn("if (S.campaign === id && typeof Draft === 'object') Draft.forget();", app)
        self.assertIn("NEAR: 0.5,                         // 우리 기준", read("style.js"))

    def test_stacked_cards_dedupe_cap_and_merge(self):
        """같은 글이나 같은 가이드면 새로 쌓지 않고 바꿔요. 10장까지만 둬요. 초안은 합친 카드 한 장을 써요 (지어낸 글)."""
        post = lambda n: f"지어낸 글 {n}번이에요. 오늘 다녀온 곳이 좋았어요! 다음에 또 갈게요 😊"
        got = run_js(("calendar.js", "reader.js", "style.js", "voice.js"),
                     "(async () => { const saved = {}; globalThis.Store = { web: true, get: async () => ({}), set: async o => Object.assign(saved, o) };"
                     " globalThis.document = { getElementById: () => null };"
                     " const V = PromPatchVoice; await V.load();"
                     " await V.stack(%s, '', 'g1'); await V.stack(%s, '', 'g1'); const sameGuide = V.list().length;"
                     " await V.stack(%s, '', 'g2'); await V.stack(%s, '', 'g3'); const same = V.list().length;"
                     " for (let i = 0; i < 12; i++) await V.stack('다른 글 ' + i + '번이에요. 좋았어요.', '', 'x' + i);"
                     " const capped = V.list().length; const merged = V.get();"
                     " await V.drop(V.list()[0].id);"
                     " return { sameGuide, same, capped, after: V.list().length, merged, keys: Object.keys(saved).sort(),"
                     " one: Style.merge([V.list()[0].card]), words: JSON.stringify(saved) }; })()"
                     % tuple(json.dumps(x, ensure_ascii=False) for x in (post(1), post(2), post(3), post(3))))
        if got is None:
            self.skipTest("node 없음")
        self.assertEqual(got["sameGuide"], 1)                  # 같은 가이드로 고쳐서 다시 → 바꿔요
        self.assertEqual(got["same"], 2)                       # 같은 글 → 바꿔요
        self.assertEqual(got["capped"], 10)
        self.assertEqual(got["after"], 9)
        self.assertEqual(got["keys"], ["pp.style", "pp.voices"])
        self.assertEqual(got["merged"]["made_from"], 10)
        self.assertNotIn("지어낸 글", got["words"])            # 저장한 것에 글이 없어요
        self.assertNotIn("다른 글", got["words"])

    def test_merge_weights_by_sentences(self):
        a = {"made_from": 1, "sentences": 30, "endings": [{"form": "요", "share": 1}], "tails": [], "sentence_length": {"median": 20},
             "marks": {"emoji_per_100": 10, "laugh_per_100": 0, "exclaim_per_100": 0, "favorite_emoji": ["😊"]}, "phrases": [], "opening": "", "closing": ""}
        b = {**a, "sentences": 10, "endings": [{"form": "다", "share": 1}], "sentence_length": {"median": 40}, "marks": {**a["marks"], "emoji_per_100": 50}}
        got = run_js(("style.js",), "Style.merge(%s)" % json.dumps([a, b], ensure_ascii=False))
        if got is None:
            self.skipTest("node 없음")
        self.assertEqual(got["sentence_length"]["median"], 25)          # (20×30 + 40×10) / 40
        self.assertEqual(got["marks"]["emoji_per_100"], 20)
        self.assertEqual(got["endings"], [{"form": "요", "share": 0.75}, {"form": "다", "share": 0.25}])
        self.assertEqual((got["made_from"], got["sentences"]), (2, 40))

    def test_screens_load_the_shared_files_and_nothing_for_login_or_plans(self):
        for page in (read("index.html"), (ROOT / "apps/extension" / "panel.html").read_text(encoding="utf-8")):
            order = re.findall(r'<script src="([^"]+)"', page)
            for name in ("style.js", "draft.js", "store.js", "vault.js", "voice.js"):
                self.assertLess(order.index(name), order.index("app.js"), name)
            self.assertLess(order.index("store.js"), order.index("voice.js"))
            self.assertFalse({"plan.js", "account.js", "billing.js"} & set(order))
        for name in ("plan.js", "account.js", "billing.js"):
            self.assertFalse((ROOT / "apps/web-legacy" / name).exists(), name)

    def test_draft_box_has_no_paid_or_login_parts_and_asks_before_the_first_ai_draft(self):
        code = re.sub(r"//.*", "", read("draft.js"))                     # 설명 줄은 빼고 봐요
        for word in ("plan", "login", "로그인", "유료", "무료", "점검 패스", "pass_"):
            self.assertNotIn(word, code, word)
        make = read("app.js")[read("app.js").index("async function makeDraft()"):]
        self.assertLess(make.index("if (!await confirmAi(AI_NOTICE_SEEN)) return;"), make.index("await Draft.make("))      # 확인 창과 안내를 지나기 전에는 AI를 부르지 않아요
        self.assertIn("if (notice && !notice.seen()) {", code)
        self.assertIn("가이드와 제품 이름, 말투 카드가 AI 서비스(Anthropic)로 가요.", code)      # 독자 엔진이 먼저 돌아서 가이드 글과 제품 이름도 가요 (2026-12-06 밤)
        # 경험 메모로 다듬기 (2026-12-06 카티 결정): 메모는 초안 아래에서만 받고, "메모로 다듬기"를 누를 때만 지난 초안과 같이 가요. 처음 만들 때는 보내지 않아요
        self.assertIn("notice.memo ? '가이드 항목과 말투 카드, 이 초안과 메모가 AI 서비스(Anthropic)로 가요.'", code)
        self.assertIn("const MEMO_SENT = '누를 때만 이 초안과 메모가 AI 서비스(Anthropic)로 가요.';", code)
        # 예시 문장을 바꾸지 않고 메모의 경험을 새 문장으로 넣었을 때의 한 줄 (2026-12-06 밤)
        self.assertIn(": added > 0 ? `메모의 경험을 ${added}곳에 넣었어요. 예시 문장은 ${got.examples}곳 남아 있어요.`", code)
        self.assertIn("requestOf(card, { ...productPart(tools.product()), ...reader, ...sizePart(tools.doc && tools.doc()) })", code)      # 확인한 제품 이름도 실어요 (#142). 메모는 없어요. 고른 길이는 가이드에 글자 수가 없을 때만 (2026-12-11)
        self.assertIn("...sizePart(doc), grow: true,", code)                                              # "더 길게 쓰기"는 지금 초안과 grow를 보내요 (2026-12-11)
        self.assertIn("requestOf(card, { ...memoPart(), ...productPart(tools.product()), previous: { title: d0.title, blocks: d0.blocks } })", code)
        self.assertIn("if (tools.ask && !await tools.ask()) return;", code)                              # 다듬기 전에도 확인 창을 지나요 (금지 경고 등)
        self.assertIn("ask: () => confirmAi({ ...AI_NOTICE_SEEN, memo: true }),", read("app.js"))
        # 없앤 것은 "더 다듬기" 단추예요. 2026-12-08부터 같은 이름의 묶음(우리 기준 알림)은 있어요
        for gone in ("button('더 다듬기'", "id: 'draft-polish'", "polished", "fix: d0.fix"):
            self.assertNotIn(gone, code, gone)
        self.assertEqual(code.count("button('복사', 'quiet',"), 1)                                       # 복사 단추는 초안 위에 하나
        self.assertNotIn("memoBox", read("app.js") + read("web.js"))                                    # 입력 화면에는 메모 칸이 없어요
        self.assertIn("    withCheckButton(Draft.memoBar(), !!box),", read("app.js"))                                           # 2026-12-07 카티 결정: 메모는 초안 화면의 아래 막대에서만
        self.assertIn("return h('section', { class: 'bar draft-memo', id: 'draft-memo', 'aria-labelledby': 'draft-memo-title', 'data-open': memoOpen },", code)
        self.assertIn("const reader = readerPart(tools);", code)
        app = read("app.js")                                                  # 받은 글 방향 추천은 추천 제목 요청에도 같은 모양으로 실어요 (#162)
        self.assertIn("...readerForTitle() });", app)
        self.assertIn("...(readerOk(c.reader) ? { reader: c.reader } : {}), ...(madeOf(c) ? { made: madeOf(c) } : {}),", read("vault.js"))      # 가져오기는 그릴 수 있는 모양만
        self.assertIn("c.aiPrints.filter(p => Array.isArray(p) && p.length > 0 && p.length <= 64 && p.every(Number.isInteger)).slice(0, PRINTS)", read("vault.js"))      # 초안 지문은 숫자 모음만
        self.assertIn("['0.1', '0.2', ai_reader.VERSION].includes(r.version)".replace("ai_reader.VERSION", repr(ai_reader.VERSION)), read("vault.js"))      # 옛 추천(0.1)은 PromReader 줄 없이 그려요 (2026-12-05). 지금 서버 판도 가져와요 (2026-12-10)
        # 단계 단추는 서버가 다시 만들기로 받는 판일 때만 (2026-12-10: 서버가 0.3을 내는데 화면은 0.2만 봐서 단추가 안 보였어요)
        self.assertIn(f"const READER_VERSION = '{ai_reader.VERSION}';", read("results.js"))      # 서버 판과 같아야 해요 (2026-12-11: 다른 판 추천은 다시 받아요)
        self.assertIn("r.version !== READER_VERSION) return null;", read("results.js"))
        self.assertNotRegex(read("results.js"), "'(가설|성립|임시|못 세움|추정)")                     # 안에서 쓰는 이름은 화면 글자에 없어요
        self.assertIn("forget() { turn += 1; made = null; error = ''; busy = ''; memo = ''; said = null; grown = null; banOk = false; banAck = false; nameOk = false; },", code)      # 다른 캠페인으로 가면 화면의 초안과 메모를 잊어요
        self.assertIn("if (typeof Draft === 'object') Draft.forget();", read("web.js"))
        self.assertIn("\"메모로 다듬기\"를 누르면", read("privacy.html"))
        voice = read("voice.js")
        self.assertIn("(협찬 글에는 안 써요)", voice)                              # 내돈내산 같은 제목 습관은 모아도 협찬 글에 안 써요
        self.assertIn("const card = Style.card([body], [String(title || '').trim()]);", voice)
        # 예시 문장: 노란색 표시, 복사 글에 "[예시]"가 남고, 남았으면 복사할 때 한 줄 더 알려요
        self.assertIn("p.example ? exampleMark(p.text, words) : p.text", code)
        self.assertIn("return h('mark', { class: 'example', title: EXAMPLE_NOTE }, at.map(s => words.includes(s) ? h('strong', { class: 'keyword', text: s }) : s));", code)
        self.assertIn("const KEYWORD_KEEP = '굵은 글자는 가이드 키워드예요. 바꿔 쓸 때도 남겨 주세요.';", code)      # [예시] 안의 키워드는 굵게, 남겨 달라는 안내 (2026-12-02 저녁)
        self.assertIn("if (d.examples) still.textContent = examplesLeft(d.examples);", code)
        app = read("app.js")
        self.assertIn("const AI_NOTICE_SEEN = { seen: () => S.aiNotice, see: async () => { S.aiNotice = true; if (typeof Store === 'object') await Store.set({ [AI_NOTICE_KEY]: true }); } };", app)
        self.assertIn("if (typeof Draft === 'object') { Draft.forget(); Draft.restore(VAULT && VAULT.made(c.id)); }", app)      # 다른 캠페인을 열면 그 캠페인에 둔 초안을 보여 줘요
        self.assertNotIn("PLAN", app)
        api = read("api.js")
        self.assertIn("return post('draft', { conditions: doc, request }, 60000);", api)
        self.assertIn("credentials: 'omit'", api)                                                       # 쿠키를 싣지 않아요 (로그인이 없어요)

    def test_file_and_wipe_carry_the_voice_card_too(self):
        code = read("vault.js")
        self.assertIn("await Store.set({ [STYLE_KEY]: Style.clean(data.style), [VOICES_KEY]: null });", code)      # 가져온 카드는 한도에 맞게 잘라요
        self.assertIn("await Store.set({ [KEY]: null, [STYLE_KEY]: null, [VOICES_KEY]: null });", code)          # 쌓인 카드도 지워요
        self.assertIn("const KEY = 'pp.style', LIST = 'pp.voices', ME = 'pp.me';", read("voice.js"))
        self.assertIn("VOICES_KEY = 'pp.voices'", code)
        self.assertIn("STYLE_KEY = 'pp.style'", code)
        page = read("privacy.html")
        for line in ("카드를 만들려고 따로 보내는 것은 없어요.", "내 글이 아니면 지워 주세요.",
                     "마지막으로 만든 초안과 그 아래에 적은 경험 메모는 그 캠페인과 같이 이 기기 안에만 둬요.",
                     "캠페인을 지우면 같이 지워지고, 마감일이 14일 지나 캠페인이 지워질 때도 같이 지워져요. 우리 서버에는 저장하지 않아요.",
                     "다 쓴 뒤 보관함의 캠페인과 말투 카드를 하나씩 지울 수 있어요.", '크롬 확장에서 "파일로 내보내기"를 누르면',
                     "다른 사람의 글 화면에서는 버튼이 꺼져 있어요. 이렇게 읽은 글은 이 기기 밖으로 나가지 않아요.",
                     "만든 초안에서 뽑은 짧은 지문(글로 되돌릴 수 없는 숫자)도 그 캠페인과 같이 두고 같이 지워요."):
            self.assertIn(line, page, line)


class WebShell(unittest.TestCase):
    """웹 화면의 틀 (2026-12-01 시안, apps/web-legacy/web.js와 apps/web-legacy/web.css): 점검 카드와 보관함 목록. 위쪽 탭과 왼쪽 메뉴는 머리의 단추로 옮겼어요 (2026-12-07 카티 결정)."""

    def test_only_the_web_page_loads_the_new_shell(self):
        page = read("index.html")
        order = re.findall(r'<script src="([^"]+)"', page)
        self.assertLess(order.index("web.js"), order.index("app.js"))
        self.assertIn('<link rel="stylesheet" href="web.css">', page)
        self.assertIn('<nav class="tabs" id="tabs" aria-label="큰 메뉴"></nav>', page)
        panel = (ROOT / "apps/extension" / "panel.html").read_text(encoding="utf-8")
        make = (ROOT / "apps/extension" / "make.py").read_text(encoding="utf-8")
        for name in ("web.js", "web.css"):                                         # 확장 패널은 새 틀을 불러오지 않아요 (이번에 안 바꿔요)
            self.assertNotIn(name, panel)
            self.assertNotIn(name, make)
        app = read("app.js")
        self.assertIn("const WEBUI = typeof PromPatchWeb === 'object' ? PromPatchWeb : null;", app)
        self.assertIn("if (WEBUI) return [WEBUI.input({", app)

    def test_shell_makes_no_new_feature_and_sends_nothing(self):
        """새 틀은 자리만 잡아요: 서버로 보내는 코드, 저장소를 만지는 코드, 그림·바깥 주소, 로그인·알림·프로필이 없어요."""
        code = re.sub(r"//.*", "", read("web.js"))
        for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "Api.check", "Api.extract", "Api.draft", "Store.", "localStorage", "chrome.",
                     "innerHTML", "<img", "http://", "https://", "로그인", "알림", "프로필"):
            self.assertNotIn(word, code, word)
        # 2026-12-04 카티 결정: 데이터 탭은 가리고(코드는 둬요), 설정 탭은 비어서 없앴어요. 2026-12-07: 하나 남은 탭도 없애고 머리의 단추로 바꿨어요
        self.assertNotIn("function tabs()", code)
        self.assertIn("const tab = 'campaign';", code)
        self.assertIn("menuOf(VAULT.files())", code[code.index("function dataPage()"):])
        self.assertNotIn("settingsPage", code)
        self.assertNotIn("p.options", code)
        css = read("web.css")
        self.assertNotIn("url(", css)                                             # 그림을 불러오지 않아요
        self.assertNotIn("@import", css)

    def test_phone_folds_the_shelf_behind_the_header_button(self):
        """2026-12-02 카티 결정: 휴대폰에서는 보관함을 접어 두고, 가이드 | 내 글 칸과 할 일 단추를 먼저 보여 줘요.
        2026-12-07 카티 결정: 왼쪽 메뉴와 휴대폰의 단추 둘을 없애고, 머리의 "보관함 N개" 하나로 펴고 접어요 (PC와 휴대폰이 같은 단추)."""
        code, css, app = read("web.js"), read("web.css"), read("app.js")
        self.assertIn("return h('div', { class: 'web', id: 'web' }, work(p));", code)
        self.assertIn("const NARROW = '(max-width: 860px)';", app)
        self.assertIn("let shelfOpen = !matchMedia(NARROW).matches;", app)                 # 좁은 화면은 접힌 채로 시작해요
        self.assertIn("  box.hidden = !shelfOpen;", app)                                    # 접어도 화면에는 있어요 (고른 표시와 찾는 말이 그대로)
        self.assertIn("VAULT ? h('button', { type: 'button', class: 'top-btn', id: 'side-vault', 'aria-expanded': String(S.view === 'input' && shelfOpen), 'aria-controls': 'vault', onclick: toggleShelf },", app)
        self.assertIn("      `보관함 ${VAULT.all().length}개`) : null,", app)
        self.assertIn(".shelf[hidden] { display: none; }", css)
        self.assertIn(".vault[hidden] { display: none; }", read("style.css"))               # 확장 패널의 보관함도 같은 단추로 접어요
        for gone in ("web-toggles", "web-side", "data-shelf", "side-menu"):
            self.assertNotIn(gone, code + css, gone)
        self.assertIsNone(re.search(r"data-open(?!-)", code + css))                       # 랜딩의 data-open-dashboard·data-open-app은 접기와 상관없어요
        # 결과 화면의 결과 칸(app.js의 .side)과 같은 이름을 웹 틀에서 쓰면 휴대폰에서 결과 칸까지 숨어요 (2026-12-02에 찾은 버그)
        self.assertEqual(re.findall(r"[^{}\n]*\.side(?![-\w])", css), [".draft-proof > .side", "  .draft-proof > .side"])      # 초안 결과 칸을 붙이지 않는 리릭님 규칙뿐 (숨기지 않아요)
        self.assertEqual(re.findall(r"([^{}\n]*)\{[^}]*sticky", css), [".landing-first .top "])      # 붙어 있는 것은 아래 막대(style.css의 .bar)와 리릭님 화면의 머리 띠뿐이에요
        # 머리 띠가 붙어 있으니 따라오는 결과 칸과 자리로 가기는 띠 높이(--top-h, app.js가 재요)만큼 띄워요. 빠지면 결과 칸 위쪽과 간 자리가 띠에 가려요 (2026-12-09).
        # 실제로 가리는지는 화면 자체 시험이 좁은 창과 넓은 창에서 재요 (Browser)
        self.assertIn("html { scroll-padding-top: calc(var(--top-h, 0px) + var(--s-4)); }", css)
        self.assertIn(".side { position: sticky; top: calc(var(--top-h, 0px) + var(--s-4)); max-height: calc(100vh - var(--s-6) - var(--bar-h, 0px) - var(--top-h, 0px));",
                      read("style.css"))
        self.assertIn("const topBand = document.querySelector('.top');", app)
        self.assertIn("document.documentElement.style.setProperty('--top-h',", app)
        self.assertIn("h('aside', { class: 'margin side', id: 'side', 'aria-label': '확인 결과' },", app)

    def test_no_try_a_sample_and_no_data_menu_on_the_site(self):
        """2026-12-04 카티 결정: "예시로 해 보기"는 단추, 안내 글, 예시 실행을 모두 뺐어요. 예시 데이터(mock-data.js)는 시험이 쓰니 남겨요.
        사이트의 파일로 내보내기·가져오기·모두 지우기는 가려요. 코드(vault.js, menuOf, dataPage)는 그대로 두고 가린 자리에 짧게 적어요."""
        app, web = read("app.js"), read("web.js")
        for word in ("runSample", "trySample", "sampleGuide", "예시로 해 보기", "try-sample", "data-sample"):
            self.assertNotIn(word, app + web, word)
        self.assertIn("if (!VAULT) return;", app)
        self.assertTrue(all("doc" in s and s["doc"]["conditions"] for s in make_mock.scenarios()[:1]))      # 예시 데이터는 그대로예요
        top = app[app.index("function topButtons()"):app.index("// 고른 캠페인의 머리")]
        self.assertNotIn("menuOf(", top)
        self.assertNotIn("VAULT.files()", top)
        self.assertEqual(web.count("menuOf(VAULT.files())"), 1)                        # 가려 둔 "데이터" 쪽에만 있어요
        self.assertIn("모두 지우기(vault.js의 files)는 사이트에서 가려요", web)
        self.assertIn("\"데이터\" 탭(파일로 내보내기·가져오기·모두 지우기)은 사이트에서 가려요", web)
        self.assertIn("function fileTools()", read("vault.js"))                        # 지우지 않았어요 (크롬 확장은 내보내기·가져오기를 그대로 써요)

    def test_captions_always_count_and_tips_always_show(self):
        """2026-12-04 카티 결정: 사진 설명은 늘 글자 수에 넣고 팁은 늘 보여 줘요. 웹과 크롬 확장 모두 두 설정 칸을 없앴어요 (확장 패널도 app.js를 써요)."""
        app = read("app.js")
        for word in ("opt-captions", "opt-tips", "S.captions", "count_captions", "'점검 설정'"):
            self.assertNotIn(word, app + read("web.js"), word)
        self.assertIsNone(re.search(r"S\.tips\b", app))
        self.assertIn("function shownTips() {\n  const now = new Set(", app.replace("\r\n", "\n"))

    def test_draft_area_is_easy_to_find(self):
        """결과 화면에 "이 가이드로 초안 만들기" (웹과 확장 모두, 2026-12-05). 가이드를 고치면 초안 칸이 말없이 사라지지 않고 한 줄을 남겨요.
        가이드를 아직 읽지 않았으면 보관함 저장과 같은 길로 읽은 뒤에 확인 창을 띄워요. 머리의 단추는 늘리지 않아요."""
        app, web = read("app.js"), read("web.js")
        self.assertIn("const draftReady = () => !!S.doc && (!!S.campaign || (!!S.readGuide && S.readGuide === currentGuide()));", app)
        self.assertIn("'가이드가 바뀌었어요. 다시 읽은 뒤 초안을 만들 수 있어요.'", app)
        self.assertIn("h('button', { type: 'button', class: 'quiet', id: 'draft-go-result', onclick: makeDraft }, h('span', { class: 'long', text: '이 가이드로 ' }), '초안 만들기'),", app)
        maker = app[app.index("async function makeDraft()"):app.index("// 가이드의 나머지 조건(AI가 읽는 것)을 받아")]
        self.assertLess(maker.index("if (!draftReady()) {"), maker.index("await VAULT.save("))          # 이미 읽은 가이드면 다시 읽지 않아요
        self.assertLess(maker.index("await VAULT.save("), maker.index("confirmAi("))
        for word in ("Api.draft", "Api.extract", "Api.judge"):                       # 가이드 읽기는 보관함 저장과 같은 길로만
            self.assertNotIn(word, maker, word)
        top = app[app.index("function topButtons()"):app.index("// 고른 캠페인의 머리")]
        self.assertEqual(top.count("class: 'top-btn'"), 4)                           # 보관함, 말투 카드, 크롬 확장, 사용 가이드(가림, 12/5) (늘리지 않아요)
        self.assertNotIn("draft-go", top)

    def test_shelf_opens_and_closes_and_is_remembered(self):
        """2026-12-02 카티 결정: "캠페인 보관함"을 누르면 보관함 칸이 열리고 닫혀요 (PC). 이 브라우저에 기억해요.
        저장은 app.js가 store.js로만 해요 (web.js는 저장소를 만지지 않아요). 저장이 안 되면 열린 채로 시작해요. "새 캠페인 만들기"는 "칸 비우기"로 옮겼어요.
        2026-12-07 카티 결정: 단추는 머리의 "보관함 N개"이고 보관함 칸은 점검 카드 아래에 있어요 (가운데 칸이 없어져 "닫으면 점검 카드가 넓어져요"는 뺐어요)."""
        app, web, css = read("app.js"), read("web.js"), read("web.css")
        self.assertIn("const SHELF_KEY = 'pp.shelfOpen';", app)
        self.assertIn("if (!away && !matchMedia(NARROW).matches && typeof Store === 'object') Store.set({ [SHELF_KEY]: shelfOpen }).catch(() => {});", app)      # 넓은 화면에서만 기억해요
        self.assertIn("if (got[SHELF_KEY] === false && !matchMedia(NARROW).matches) shelfOpen = false;", app)               # 닫아 둔 것만 기억해서 닫아요 (없으면 열림)
        self.assertIn("'aria-expanded': String(S.view === 'input' && shelfOpen), 'aria-controls': 'vault', onclick: toggleShelf },", app)
        self.assertIn("  if (shelfOpen && box) box.scrollIntoView({ block: 'nearest' });", app)                              # 펴면 보관함이 보이는 자리로 가요
        self.assertNotIn("id: 'new-campaign'", web)                                     # 옛 메뉴의 "새 캠페인 만들기". 대시보드의 "새 캠페인 작성"(data-new-campaign)은 다른 단추예요
        self.assertIn("button('칸 비우기', 'link clear-fields', clearFields, { id: 'clear-fields' })", web)

    def test_one_flow_without_tabs(self):
        """2026-12-05 카티 결정: 점검·초안·말투 탭을 없앴어요. 가이드(꼭)와 내 글(있으면)을 넣어요.
        2026-12-07 카티 결정: 고르는 창 없이, 아래 막대에 "가이드 지켰는지 점검하기"와 "초안 만들기" 두 단추가 늘 있어요 (12/6에는 "점검하기"를 누르면 "무엇을 할까요?" 창이 떴어요).
        내 글이 없으면 점검은 꺼지고 까닭을 한 줄 보여 줘요. 초안은 내 글 없이도 만들 수 있어요.
        화면은 입력 → 결과(점검 결과 또는 초안 결과)로 넘어가고, 결과 화면에는 "입력으로 돌아가기"가 있어요."""
        app, web, css = read("app.js"), read("web.js"), read("web.css")
        for gone in ("PANES", "pane-", "draftStart", "draft-start", "openDraftArea", "askFirst", "voice-area"):
            self.assertNotIn(gone, app + web + css, gone)
        pick = app[app.index("async function choose(what)"):app.index("// 세부 항목 점검 동의")]
        self.assertIn("if (!S.guide.trim()) return fail('가이드를 붙여 넣어 주세요.', 'guide');", pick)
        bar = app[app.index("function chooseBar("):app.index("function viewInput()")]
        self.assertIn("one('choose-check', [h('span', { class: 'long', text: '가이드 지켰는지 ' }), '점검하기'], 'primary', 'check', why || CHECK_WHY, !!why && !SOURCE),", bar)
        self.assertIn("one('choose-draft', '초안 만들기', 'quiet', 'draft', DRAFT_WHY),", bar)
        self.assertIn("const CHECK_WHY = '내 글이 가이드 항목을 지켰는지 봐요.', DRAFT_WHY = '가이드에 맞춘 초안을 AI로 만들어요.';", app)
        self.assertIn("'aria-disabled': off ? 'true' : null, onclick: () => choose(what) }, label),", bar)      # 꺼진 단추도 초점을 받고, 누르면 까닭 줄을 읽어 줘요
        for gone in ("title: '무엇을 할까요?'", "choose-cancel", "id: 'choose',", "id: 'check',", "check-help"):
            self.assertNotIn(gone, app + web, gone)
        self.assertNotIn("viewChoose", app)                                              # 고르는 화면은 없어요
        self.assertIn("if (from !== 'input') show('input');", app)                        # 결과 화면에서 초안을 만들 때: 가이드를 읽는 안내는 처음 화면에
        self.assertNotIn("choose-page", app + css + read("style.css"))
        self.assertIn("S.chooseWhy = SOURCE ? await readPost() : S.draft.trim() ? '' : NO_POST;", pick)
        self.assertIn("const NO_POST = '내 글이 없어서 점검은 할 수 없어요. 글을 넣으면 켜져요.';", app)
        self.assertIn("const view = { input: viewInput, busy: viewBusy, result: viewResult, draft: viewDraft }[S.view];", app)
        # "입력으로 돌아가기": 점검 결과·초안 결과 화면 둘에 있어요. 적은 칸(S.guide, S.draft)은 비우지 않아요
        self.assertEqual(app.count("campLine("), 3)                                     # 2026-12-07: 캠페인 줄(campLine) 안에 있어요 (만드는 곳 하나 + 화면 둘)
        self.assertEqual(app.count("backButton(),"), 1)
        # 칸 이름 옆 이름표는 뺐어요 (2026-12-06 카티 결정). 없어도 되는 칸은 이름에 "(있으면)"을 붙여요
        for src in (app, web, css, read("style.css")):
            self.assertNotIn("needTag", src)
            self.assertNotIn("tag need", src)
        self.assertIn("head('doc', 'guide', '캠페인 가이드', true),", web)
        self.assertIn("head('pencil', 'draft', '내 글', false),", web)                  # 2026-12-06 밤 카티 결정: "(있으면)"은 뺐어요
        self.assertNotIn("내 글 (있으면)", web + read("app.js"))
        # 만든 초안이 있는 캠페인을 보관함에서 눌러 열면 초안 화면으로 바로 가요. 가이드를 읽어 넣는 길은 처음 화면 그대로
        self.assertIn("if (toDraft && typeof Draft === 'object' && Draft.has()) show('draft', 'draft-page-title');", app)
        self.assertIn("() => openSaved(c, true), {", web)
        self.assertIn("    openSaved(items[id]);\n", read("vault.js"))
        # 캠페인 보관함을 눌러도 화면이 제자리에 있어요
        self.assertIn("    const y = window.scrollY;", app)                              # 2026-12-07: 단추가 머리로 가서 app.js의 toggleShelf에 있어요
        self.assertIn("    render();\n    window.scrollTo(0, y);\n", app.replace("\r\n", "\n"))
        # 결과·초안 화면은 스크롤 막대 자리를 늘 비워 둬요 (칸을 펼쳐도 줄 폭이 그대로)
        self.assertIn('html:has(body[data-view="result"]), html:has(body[data-view="draft"]) { scrollbar-gutter: stable; }', read("style.css"))
        self.assertIn("overflow-y: auto; scrollbar-gutter: stable;", read("style.css"))
        self.assertIn(".bar { position: sticky; bottom: 0;", read("style.css"))              # 할 일 단추는 화면 아래 막대에 붙어 있어요 (웹과 확장 모두, 2026-12-07)
        self.assertIn("main > .bar { grid-column: 1 / -1; }", read("style.css"))
        self.assertIn("const backButton = () => button('입력으로 돌아가기', 'link back-input', () => { S.error = null; show('input', 'guide'); }, { id: 'back-input' });", app)
        self.assertIn("ext: getExtension(), shelf: shelfBox() }), chooseBar()];", app)      # "칸 비우기"는 편집 머리에 있어요 (리릭님 화면)
        self.assertIn("  return VAULT ? [shelfBox(), h('div', { class: 'page', id: 'page' }, page), chooseBar()] : [page, chooseBar()];", app)          # 확장 패널도 같은 막대예요
        self.assertIn("      editorHead(),", web)                                           # 편집 머리 (리릭님 화면)
        self.assertIn("      p.draftBox,\n      flow(p),", web.replace("\r\n", "\n"))     # "만든 초안 보기"는 칸 위에 (2026-12-06), 쌓인 말투 카드는 점검하기 아래
        self.assertNotIn("p.memo", web)                                                # 경험 메모는 초안 아래에서만 받아요 (2026-12-06)

    def test_one_dialog_helper(self):
        """2026-12-05 카티 결정: 확인은 모두 가운데 뜨는 같은 창이에요. 브라우저의 <dialog>와 showModal()로, 글은 textContent로만 넣어요.
        옆 패널(360px)에서도 잘리지 않게 화면 너비 안에 두고 창 안에서 내려요."""
        results, css = read("results.js"), read("style.css")
        helper = results[results.index("function modal("):results.index("const STATUS = {")]
        self.assertIn("dlg.showModal();", helper)
        self.assertIn("dlg.addEventListener('cancel', e => { if (!cancel) e.preventDefault(); });", helper)      # 열쇠 창만 Esc가 없어요
        self.assertIn("if (el && !document.querySelector('dialog.modal[open]')) el.focus({ preventScroll: true });", helper)
        self.assertIn("dlg.addEventListener('close', end);", helper)      # 연 단추로 초점을 돌려줘요
        self.assertNotIn("innerHTML", helper)
        self.assertIn("dialog.modal { width: min(480px, calc(100vw - 2rem)); max-width: calc(100vw - 2rem); max-height: calc(100vh - 2rem); overflow: auto;", css)
        app = read("app.js")
        self.assertEqual(len(re.findall(r"\bmodal\(\{ id: '(ask-ai|key-gate)'", app)), 2)      # 할 일 고르기는 창이 아니라 다음 화면이에요 (2026-12-05)
        self.assertEqual(len(re.findall(r"modal\(\{ id: '(product-ask|ban-warn|ban-ok|ai-notice)'", read("draft.js"))), 4)
        self.assertNotIn("viewKey", app)
        self.assertIn("return modal({ id: 'key-gate', title: KEY_LOCKED, cancel: null, opener: 'main',", app)

    def test_ai_switch_keeps_saying_what_is_sent(self):
        """"세부 항목까지 함께 점검하기"는 내 글을 AI 서비스로 보내는 체크예요. 무엇이 가는지 체크 옆에 꼭 적어요. 웹에서는 글만 가요 (사진은 확장에서만).
        2026-12-04 카티 결정: 점검하기를 누르면 먼저 묻는 칸으로 옮겼어요. 기본은 켬이고, 금지 경고와는 상관없어요. 예시 모드는 묻지 않아요.
        2026-12-05: "가이드 지켰는지 점검하기"를 고르면 뜨는 가운데 창이에요."""
        app, web = read("app.js"), read("web.js")
        box = app[app.index("async function askCheck()"):app.index("// 말투 카드 쌓기")]
        self.assertIn("h('strong', { text: WEBUI ? '세부 항목까지 함께 점검하기' : '세기 어려운 항목도 AI로 확인하기' })", box)
        self.assertIn(": '세기 어려운 항목을 AI로 확인해요. 켜면 내 글이 AI 서비스(Anthropic)로 전송돼요. 결과는 참고용이에요.';", box)     # 웹: 사진을 말하지 않아요
        self.assertIn("const help = PHOTOS ? '켜면 내 글과 글 속 사진이", box)                                                  # 확장: 사진도 간다고 적어요
        self.assertIn("if (!Api.mock) {", box)
        self.assertIn("ok: { label: '점검 시작', id: 'check-go' } });", box)
        self.assertLess(box.index("if (!ok) return;"), box.index("return start();"))
        self.assertNotIn("ban", box.lower())                                                 # 금지 경고와는 상관없어요
        self.assertIn("ai: true, aiOff: '',", app)                                            # 기본은 켬
        self.assertNotIn("p.useAi", web)
        # 서버가 "너무 자주"(429)라고 답하면 체크를 끄고 까닭을 한 줄 (화면만 고쳐요)
        self.assertIn("const tooOften = why => !!why && why.status === 429;", app)
        self.assertIn("if (tooOften(why)) { S.ai = false; S.aiOff = `세부 항목 점검을 껐어요. ${why.message}`; }", app)
        self.assertIn("{ status: res.status, key: data.key === true }", read("api.js"))
        self.assertIn('"세부 항목까지 함께 점검하기"(크롬 확장에서는 "세기 어려운 항목도 AI로 확인하기")', read("privacy.html"))

    def test_photo_count_is_typed_by_the_blogger_and_empty_means_unknown(self):
        code = read("web.js")
        field = code[code.index("function photoField("):code.index("  function work(")]
        self.assertIn("S.extra.photo = Number.isFinite(n) && n >= 0 ? n : null;", field)      # 비우면 모르는 것 (0으로 보내지 않아요)
        self.assertIn("input.disabled = counted;", field)                                    # 서식째 붙여 넣어 이미 셌으면 그 수를 보여 줘요
        app = read("app.js")
        self.assertIn("extra: { ...fresh(), title: S.extra.title, photo: WEBUI ? S.extra.photo : null }", app)   # 점검을 시작해도 적은 수를 남겨요
        self.assertIn("counter(p.guide, MAX_GUIDE, 'guide-count', v => v.replace(/\\r\\n?/g, '\\n').length)", code)     # 글자 수는 점검할 때와 같게 세요
        self.assertIn("counter(p.draft, MAX_DRAFT, 'draft-count', v => Array.from(v).length)", code)

    def test_colours_keep_enough_contrast(self):
        """새 색 값의 대비 (WCAG): 글자는 4.5:1, 입력칸 테두리는 3:1 이상."""
        css = read("web.css")
        value = lambda name: re.search(rf"--{name}: (#[0-9A-Fa-f]{{6}});", css).group(1)

        def light(color):
            parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, b = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        def ratio(a, b):
            hi, lo = sorted((light(a), light(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)
        for text in ("c-text", "c-text-2", "c-text-3", "c-brand"):
            for back in ("c-bg", "c-surface", "c-field", "c-sunken"):
                self.assertGreaterEqual(ratio(value(text), value(back)), 4.5, (text, back))
        self.assertGreaterEqual(ratio("#FFFFFF", value("c-brand")), 4.5)             # 단추 글자
        self.assertGreaterEqual(ratio("#FFFFFF", value("c-brand-hover")), 4.5)
        self.assertGreaterEqual(ratio(value("c-brand"), value("c-brand-wash")), 4.5)  # 고른 메뉴와 고른 캠페인의 글자
        self.assertGreaterEqual(ratio(value("c-text-2"), value("c-brand-wash")), 4.5)
        self.assertGreaterEqual(ratio(value("c-line-strong"), value("c-surface")), 3)
        self.assertGreaterEqual(ratio(value("c-line-strong"), value("c-field")), 3)


if __name__ == "__main__":
    unittest.main()


class TitleHabitCard(unittest.TestCase):
    """말투 카드의 제목 습관 (2026-12-02 밤): 길이, 대괄호 종류, 조각 차례, 키워드 수·자리를 코드로 세요. 제목 글자는 남지 않아요. 모두 지어낸 글이에요."""

    def setUp(self):
        body = "솔바람 베이커리에 다녀왔어요. 소금빵 맛집으로 소문난 곳이에요. 소금빵 맛집답게 빵이 바삭했어요. 소금빵 맛집 찾는 분께 좋아요."
        titles = ["[연남동] 소금빵 맛집 솔바람 베이커리 바삭했던 후기", "[연남동] 소금빵 맛집 혼자 가기 좋은 솔바람 베이커리 후기!", ""]
        self.got = run_js(("style.js",), "{ card: Style.card(%s, %s), none: Style.card(%s, ['', '']) }" % (
            json.dumps([body, body, body], ensure_ascii=False), json.dumps(titles, ensure_ascii=False), json.dumps([body, body], ensure_ascii=False)))
        if self.got is None:
            self.skipTest("node 없음")

    def test_counts_shape_not_words(self):
        t = self.got["card"]["title"]
        self.assertEqual(t["made_from"], 2)                                  # 제목이 없는 글은 빼요 (본문과 짝은 그대로)
        self.assertEqual(t["bracket"], 1)
        self.assertEqual(t["bracket_kinds"], ["지역"])
        self.assertEqual(t["order"][:2], ["대괄호", "키워드"])
        self.assertIn("글 종류", t["order"])
        self.assertEqual(t["keyword_front"], 1)
        self.assertEqual(t["length"]["min"], len("[연남동] 소금빵 맛집 솔바람 베이커리 바삭했던 후기"))
        self.assertNotIn("연남동", json.dumps(t, ensure_ascii=False))          # 제목 글자는 카드에 남지 않아요
        self.assertNotIn("소금빵", json.dumps(t, ensure_ascii=False))

    def test_no_titles_means_no_habit(self):
        self.assertNotIn("title", self.got["none"])
        self.assertIn("제목 습관을 찾지 못했어요. 제목이 있는 글로 만들면 초안 제목이 내 스타일로 나와요", read("voice.js"))


class TagHabitCard(unittest.TestCase):
    """말투 카드의 태그 습관 (2026-12-02 밤): 수, 긴 태그 비율, 글 끝에 모아 쓴 비율만. 태그 글자는 남지 않아요. 모두 지어낸 글이에요."""

    def test_counts_only(self):
        body = "솔빛 베이커리에 다녀왔어요. 소금빵이 바삭했어요.\n\n#연남동디저트카페 #솔빛베이커리 #소금빵"
        got = run_js(("style.js",), "{ card: Style.card(%s), none: Style.card(%s) }" % (
            json.dumps([body, body, "태그 없는 글이에요. 다녀왔어요."], ensure_ascii=False), json.dumps(["태그 없는 글이에요. 다녀왔어요."], ensure_ascii=False)))
        if got is None:
            self.skipTest("node 없음")
        t = got["card"]["tags"]
        self.assertEqual((t["made_from"], t["count"], t["end"]), (2, 3, 1))
        self.assertEqual(t["long"], 0.67)
        self.assertNotIn("솔빛", json.dumps(t, ensure_ascii=False))
        self.assertNotIn("tags", got["none"])
        self.assertIn("'태그 습관을 찾지 못했어요'", read("voice.js"))
        self.assertNotIn("초안 태그가 내 습관을 따라요", read("voice.js"))      # 초안 태그는 가이드 필수 태그만이에요 (2026-12-08)


class AdviceScreen(unittest.TestCase):
    """결과 화면 조언 (2026-12-02 밤 카티 결정): 묶음마다 두 개만 펼치고 나머지·일반 조언은 접어요. 제안은 누를 때만, 확장은 복사만."""

    def test_two_open_and_the_rest_folded(self):
        results = read("results.js")
        self.assertIn("const ADVICE_OPEN = 2;", results)
        self.assertIn("summary', { text: more.length ? `조언 ${more.length}개 더` : '흔히 권하는 것' }", results)
        self.assertIn("const ADVICE_LINE = '업계에서 많이 권하는 방법이에요. 효과가 확인된 건 아니에요.';", results)
        # 조언 카드의 제목 후보는 걷었어요 (내 습관 그대로 하나). 초안의 제목 칸은 받은 추천 제목 셋에서 하나 골라요 (2026-12-06 밤 카티 결정)
        self.assertNotIn("suggest.titles", read("draft.js"))
        self.assertIn("titlePicker('draft-title', d.title_picks || (tools.titles ? tools.titles() : []), titleNow(d),", read("draft.js"))      # 만들 때 받은 셋 (2026-12-11)

    def test_suggestions_never_touch_the_naver_screen(self):
        app = read("app.js")
        fn = app[app.index("function applySuggest(t, btn) {"):app.index("// \"자리 보기\"")]
        self.assertIn("if (SOURCE || (s.field === 'body' && !plain)) return copyText(s.text, btn, '복사했어요');", fn)    # 확장은 복사만
        self.assertNotIn("chrome.", fn)
        self.assertIn("adviceGroups(advice, openTip, applySuggest, aiTitle())", app)
        self.assertIn("(r => r && readerCard(r))(aiReader()),", app)          # 글 방향 추천(PromReader)은 결과 칸 맨 위예요 (2026-12-05)
        self.assertIn("if (t.kind === 'title_pick') return copyText(s.text, btn, '복사했어요');", fn)    # 제목 추천은 어디서나 복사만 (2026-12-02 밤)
        ai = app[app.index("function aiTitle() {"):app.index("// \"자리 보기\"")]
        self.assertIn("Api.mock", ai)
        self.assertNotIn("Draft.banned(S.doc)) ||", ai)                       # AI 금지 캠페인에도 단추가 있어요 (누르면 먼저 경고. 2026-12-04 밤)
        results = read("results.js")
        self.assertIn("'추천 제목 받기'", results)
        self.assertNotIn("'이 제목으로 바꾸기'", results[results.index("if (t.kind === 'title_pick') {"):results.index("return h('div', { class: 'suggest', 'data-suggest': s.field }")])
        draft = read("draft.js")
        self.assertIn("id: 'draft-advice'", draft)
        self.assertIn("else tools.copy(t.suggest.text, btn, '복사했어요');", draft)


class TitleHabitLength(unittest.TestCase):
    """2026-12-08: 제목 칸에 문단이 들어가 말투 카드의 제목 길이가 "113~113자"가 됐어요. 70자를 넘는 것은 제목으로 재지 않아요 (우리 기준)."""

    def test_paragraph_in_the_title_box_is_not_a_title(self):
        body = "솔빛 베이커리에 다녀왔어요. 소금빵이 바삭했어요. 창가 자리가 넓었어요."
        long = "가" * 113
        got = run_js(("style.js",), "{ long: Style.card(%s, %s), short: Style.card(%s, %s), max: Style.TITLE_LONG }" % (
            json.dumps([body], ensure_ascii=False), json.dumps([long]), json.dumps([body], ensure_ascii=False), json.dumps(["솔빛 베이커리 소금빵 후기"], ensure_ascii=False)))
        if got is None:
            self.skipTest("node 없음")
        self.assertNotIn("title", got["long"])
        self.assertEqual(got["short"]["title"]["length"]["max"], 14)
        self.assertEqual(got["max"], 70)
