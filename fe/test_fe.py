"""화면(fe) 확인. 실행: python -m unittest fe.test_fe

- 분석 코드가 paste-test와 같은지, 예시 데이터가 엔진 결과와 같은지
- 화면 코드에 밖으로 나가는 요청, 사진 불러오기, 보장 문구가 없는지
- 크롬이 있으면 화면 자체 시험(index.html#selftest)까지 돌려요. 없으면 그 시험만 건너뛰어요.
API를 부르지 않아요.
"""
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from be import engine
from fe import make_analyze, make_mock

FE = Path(__file__).resolve().parent
ROOT = FE.parent
OURS = ("index.html", "privacy.html", "404.html", "style.css", "api.js", "reader.js", "results.js", "calendar.js", "style.js", "draft.js",
        "store.js", "vault.js", "voice.js", "plan.js", "app.js", "account.js", "signup.html", "terms.html", "pass.html", "admin.html", "admin.js", "billing.html", "billing.js", "refund.html", "selftest.js")      # 손으로 쓴 파일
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
TOSS_SDK = "https://js.tosspayments.com/v2/standard"      # 결제 화면(billing.html)만. TODO(카티): 테스트 키로 처음 돌릴 때 주소 확인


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
                         "tools/paste-test.html의 분석 코드와 달라요. python fe/make_analyze.py 를 돌려 주세요")

    def test_mock_data_is_what_the_engine_returns(self):
        self.assertEqual(read("mock-data.js"), make_mock.expected(),
                         "예시 데이터가 엔진 결과와 달라요. python fe/make_mock.py 를 돌려 주세요")

    def test_mock_requests_and_results_match_the_contract(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema가 없어요 (pip install jsonschema)")
        schema = lambda kind: Draft202012Validator(
            json.loads((ROOT / "contracts" / f"{kind}.schema.json").read_text(encoding="utf-8")))
        for s in make_mock.scenarios():
            for kind, data in (("conditions", s["doc"]), ("check-request", s["request"]), ("check-result", s["result"])):
                self.assertEqual([e.message for e in schema(kind).iter_errors(data)], [], f'{s["id"]} {kind}')
        self.assertTrue(any(c["params"].get("needs_review") for s in make_mock.scenarios() for c in s["doc"]["conditions"]))


def run_js(files: tuple[str, ...], expr: str):
    """fe/의 파일을 node에서 읽어 식 하나를 계산해요 (화면이 필요 없는 코드만). node가 없으면 None."""
    node = shutil.which("node")
    if not node:
        return None
    code = "\n".join(read(f) for f in files) + f"\nprocess.stdout.write(JSON.stringify({expr}));"
    done = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr.decode("utf-8", "replace"))
    return json.loads(done.stdout.decode("utf-8"))


class Deadline(unittest.TestCase):
    """리뷰 마감일: 가이드의 등록기간 줄에서 날짜를 코드로 읽어요 (fe/calendar.js)."""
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


class Voice(unittest.TestCase):
    """말투 카드: 지어낸 말투 3종(samples/voice)에서 말투 특징만 코드로 세요 (fe/style.js). AI를 부르지 않아요."""

    @classmethod
    def setUpClass(cls):
        cls.texts = {k: [(ROOT / "samples" / "voice" / f"{k}-{i}.txt").read_text(encoding="utf-8") for i in (1, 2, 3)] for k in "abc"}
        expr = ("(() => { const T = " + json.dumps(cls.texts, ensure_ascii=False) + "; return {"
                " a: Style.card(T.a), b: Style.card(T.b), c: Style.card(T.c), one: Style.card([T.a[0]]), none: Style.card(['', '[사진]']),"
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
        self.assertEqual(c["endings"][0], {"form": "니다", "share": 0.9})
        self.assertGreater(c["sentence_length"]["median"], 25)
        self.assertEqual(c["marks"]["emoji_per_100"], 0)
        self.assertGreater(c["between_photos"]["chars_median"], a["between_photos"]["chars_median"])
        for card in (a, b, c):
            self.assertEqual((card["version"], card["made_from"]), ("0.5", 3))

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


class DeviceStorage(unittest.TestCase):
    """보관함·말투 카드·체험 횟수: 이 기기 안(store.js) 한 곳에만 저장하고, 서버로 보내지 않아요. 웹과 확장이 같은 파일을 써요.
    (extension/test_extension.py에서 옮겨 와 웹까지 넓혔어요, 2026-11-29)"""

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
        """캠페인 보관함은 store.js만 쓰고, 내 글을 받지도 저장하지도 않아요. 화면 상태(S)를 직접 만지지 않아요."""
        code = re.sub(r"//.*", "", read("vault.js"))
        self.assertEqual(re.findall(r"chrome\.[\w.]+", code), [])
        self.assertEqual(sorted(set(re.findall(r"Store\.(\w+)", code))), ["get", "set", "web"])
        for word in ("draft", "request", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertIsNone(re.search(r"S\.", code))
        # 내보낸 파일에 들어가는 것: 보관함과 말투 카드뿐이에요
        self.assertIn("Store.get([KEY, STYLE_KEY])", code)
        self.assertIn("campaigns: got[KEY] || {}, style: got[STYLE_KEY] || null", code)
        self.assertIn("Store.web ? button('이 브라우저에서 모두 지우기'", code)      # 모두 지우기는 웹에서만
        app = read("app.js")
        saved = app[app.index("const savedNow"):app.index("function keepLast")]            # 보관함에 넘기는 것: 가이드 쪽 값뿐이에요
        self.assertEqual(sorted(set(re.findall(r"S\.(\w+)", saved))), ["aiState", "edits", "form", "gone", "last", "original", "readGuide"])

    def test_voice_card_reads_own_posts_only_and_keeps_the_card_only(self):
        """말투 카드: 원문을 서버로 보내거나 저장하지 않아요. 저장하는 것은 카드와 내 블로그 아이디뿐이에요.
        본인 글 화면 읽기는 확장(chrome.tabs가 있을 때)에서만, 누를 때만, 본인 글일 때만이에요."""
        code = re.sub(r"//.*", "", read("voice.js"))
        self.assertEqual(sorted(set(re.findall(r"chrome\.[\w.]+", code))), [
            "chrome.scripting", "chrome.scripting.executeScript", "chrome.tabs", "chrome.tabs.onActivated.addListener",
            "chrome.tabs.onUpdated.addListener", "chrome.tabs.query"])
        for word in ("fetch(", "Api.", "XMLHttpRequest", "sendBeacon", "WebSocket", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertEqual(sorted(re.findall(r"Store\.set\(\{ \[(\w+)\]: ([^}]+?) \}", code)),
                         [("KEY", "card"), ("KEY", "card"), ("KEY", "null"), ("ME", "{ blogId: id")])
        grab = code[code.index("function grabPost("):code.index("const PromPatchVoice")]
        self.assertEqual(sorted(set(re.findall(r"\.(\w+)\(", grab))), ["querySelector"])               # 찾기만 해요
        self.assertIn("'.se-viewer .se-main-container'", grab)
        self.assertEqual(code.count("executeScript"), 1)
        read_here = code[code.index("async function readHere"):code.index("async function make")]
        self.assertLess(read_here.index("if (!here.can)"), read_here.index("executeScript"))
        self.assertIn("texts = [];", code[code.index("async function make"):code.index("async function drop")])   # 카드를 만들면 원문을 버려요
        self.assertIn("if (!TABS) return;", code)                                  # 웹에서는 탭을 보지 않아요
        self.assertIn("if (!agreed)", code)                                        # 붙여 넣기는 "내가 쓴 글만 넣었어요" 뒤에만

    def test_plan_keeps_paid_features_in_one_place_and_locks_nothing_yet(self):
        plan = re.sub(r"//.*", "", read("plan.js"))
        self.assertIn("CONFIG.free_ai_drafts", plan)
        self.assertNotRegex(plan, r"FREE_AI_DRAFTS = \d")                       # 숫자 값은 저장소에 두지 않아요
        self.assertIn("const PAID = ['ai_draft', 'ai_polish', 'ai_check'];", plan)
        self.assertNotIn("ENFORCE = true", plan)
        self.assertIn("const enforce = () => !!(server && server.enforce);", plan)       # 잠글지는 서버가 정해요 (/api/me)
        self.assertEqual(re.findall(r"chrome\.[\w.]+", plan), [])
        self.assertEqual(re.findall(r"Store\.set\(\{ \[KEY\]: ([^}]+\}) \}\)", plan), ["{ ai_draft: used }"])
        for word in ("fetch(", "Api.", "email"):
            self.assertNotIn(word, plan, word)
        app = read("app.js")
        self.assertIn("PLAN && !PLAN.can('ai_check')", app)             # AI로 확인하기도 같은 곳에서 정해요
        self.assertIn("plan: PLAN", app)

    def test_web_page_loads_the_shared_files(self):
        page = read("index.html")
        order = [m for m in re.findall(r'<script src="([^"]+)"', page)]
        for name in ("style.js", "draft.js", "store.js", "vault.js", "voice.js", "plan.js"):
            self.assertIn(name, order)
            self.assertLess(order.index(name), order.index("app.js"))
        self.assertLess(order.index("store.js"), order.index("vault.js"))
        self.assertIn("이 브라우저 안에만", page)


class Skeleton(unittest.TestCase):
    """가이드 뼈대: 가이드 항목 + 말투 카드 + 메모로 코드가 만드는 틀 (fe/draft.js). AI를 부르지 않아요."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "contracts" / "conditions.example-3.json").read_text(encoding="utf-8"))
        case = json.loads((ROOT / "samples" / "voice" / "memo-cream.json").read_text(encoding="utf-8"))
        notes = {k: "\n".join(m["text"] for m in case["memo"] if m["kind"] == k) for k in ("what", "good", "bad", "photo")}
        texts = [(ROOT / "samples" / "voice" / f"a-{i}.txt").read_text(encoding="utf-8") for i in (1, 2, 3)]
        banned = {"conditions": [{"id": "x", "type": "outside_draft", "label": "추가 안내사항 (생성형 AI 금지)", "countable": False, "params": {},
                                  "guide_quote": {"text": "", "start": 0, "end": 0}}]}
        expr = ("(() => { const doc = " + json.dumps(cls.doc, ensure_ascii=False) + ", memo = Draft.memoOf(" + json.dumps(notes, ensure_ascii=False) + ");"
                " const made = Draft.skeleton(doc, Style.card(" + json.dumps(texts, ensure_ascii=False) + "), memo);"
                " return { memo, made, text: Draft.textOf(made), ban: [Draft.banned(doc), Draft.banned(" + json.dumps(banned, ensure_ascii=False) + "),"
                " Draft.banned({ conditions: [] }, '리뷰 안내\\n- 생성형 AI 이용 불가\\n- 사진 10장'), Draft.banned({ conditions: [] }, 'AI 스피커 체험단 가이드')],"
                " empty: Draft.skeleton({ conditions: [] }, null, []), request: Draft.requestOf(null, memo.slice(0, 3)),"
                " lines: [Draft.progressLine({ items: 9, kept: 7, blanks: 3, chars_short: 1240, photos: 12, unsure: 1 }),"
                " Draft.progressLine({ items: 4, kept: 4, blanks: 0, chars_short: 0, photos: 0, unsure: 0 })],"
                " mark: Draft.AI_MARK, aiCopy: Draft.aiTextOf(doc, made),"
                " aiCopyPlain: Draft.aiTextOf({ conditions: [] }, { blocks: [{ text: '첫 문단' }, { text: '둘째 문단' }] }),"
                " aiCopyLate: Draft.aiTextOf({ conditions: [] }, { blocks: [{ text: '첫 문단' }, { text: '본 포스팅은 업체로부터 제품 또는 서비스를 제공받아 작성했습니다.' }] }) }; })()")
        cls.got = run_js(("style.js", "draft.js"), expr)

    def setUp(self):
        if self.got is None:
            self.skipTest("node가 없어요")

    def test_skeleton_holds_only_memo_lines_guide_phrases_places_and_blanks(self):
        made, memo = self.got["made"], self.got["memo"]
        self.assertEqual([m["id"] for m in memo][:3], ["m1", "m2", "m3"])
        memo_text = {m["text"] for m in memo}
        guide = json.dumps(self.doc, ensure_ascii=False)
        for b in made["blocks"]:
            source = b["parts"][0]["from"] if b["parts"] else None
            if b["kind"] == "photo":
                self.assertRegex(b["text"], r"^\[사진 \d+(: .+)?\]$")
            elif b["kind"] != "text":
                self.assertTrue(b["text"] in guide or b["text"] in ("[동영상]", "[지도]"), b["text"])
            elif source == ["blank"]:
                self.assertIn("○○(직접 적어 주세요)", b["text"])
            elif source == ["style"]:
                self.assertIn(b["text"], ("안녕하세요 모카예요 😊", "오늘도 읽어 주셔서 감사해요 💛"))
            elif source == ["guide"]:
                self.assertTrue(b["text"] in guide or b["text"].startswith(("본 포스팅은", "#")), b["text"])
            else:
                self.assertIn(b["text"], memo_text)                                  # 블로거가 적은 줄 그대로. 문장을 지어 붙이지 않아요
            self.assertFalse([p for p in b["parts"] if p["unsure"]])                 # 뼈대에는 표시할 문장이 없어요
        self.assertEqual(made["blanks"], self.got["text"].count("○○") + made["title"].count("○○"))
        self.assertGreater(made["blanks"], 0)
        # 생성형 AI 금지를 알아봐요 (엔진과 같은 규칙). 항목이 덜 뽑혔어도 가이드 글의 금지 문장으로 알아봐요
        self.assertEqual(self.got["ban"], [False, True, True, False])
        self.assertIn("(생성형\\s*)?AI.{0,25}(금지|불가|사용하지|쓰지|이용하지)", read("draft.js"))
        self.assertIn('AI_BAN = re.compile(r"(생성형\\s*)?AI.{0,25}(금지|불가|사용하지|쓰지|이용하지)", re.I)', (ROOT / "be" / "engine.py").read_text(encoding="utf-8"))
        self.assertEqual(self.got["empty"]["blocks"], [{"kind": "text", "text": "○○(직접 적어 주세요)",
                                                         "parts": [{"text": "○○(직접 적어 주세요)", "from": ["blank"], "unsure": None}]}])

    def test_ai_copy_says_it_is_ai_right_below_the_disclosure(self):
        """AI 기본법 제31조: 복사한 AI 초안에도 "AI로 만든 초안이에요" 줄. 협찬 문구가 맨 위면 그 바로 아래, 아니면 맨 위예요."""
        mark = self.got["mark"]
        self.assertEqual(mark, "AI로 만든 초안이에요.")
        first = self.got["made"]["blocks"][0]["text"]
        self.assertTrue(first.startswith("본 포스팅은") or "제공" in first, first)          # 예시 가이드에는 협찬 문구가 있어요
        self.assertEqual(self.got["aiCopy"].split("\n\n")[:2], [first, mark])
        self.assertEqual(self.got["aiCopy"].count(mark), 1)
        self.assertEqual(self.got["aiCopyPlain"], f"{mark}\n\n첫 문단\n\n둘째 문단")              # 협찬 문구가 없으면 맨 위
        self.assertTrue(self.got["aiCopyLate"].startswith(mark))                               # 협찬 문구가 맨 위가 아니어도 맨 위
        self.assertNotIn(mark, self.got["text"])                                               # 뼈대(코드로만)에는 붙이지 않아요
        code = read("draft.js")
        self.assertIn("이 기능은 생성형 AI(Claude)로 초안을 만들어요.", code)                 # 처음 누를 때 먼저 알리는 문구
        for page in ("privacy.html", "terms.html"):                                            # 사전 고지: 생성형 AI를 쓰는 세 곳
            for words in ("생성형 AI(Anthropic의 Claude)", "가이드 항목 읽기", "AI로 확인하기", "AI 말투 초안", "AI로 만든 초안이에요"):
                self.assertIn(words, read(page), page)

    def test_skeleton_already_has_the_places_the_guide_asks_for(self):
        """뼈대를 그대로 점검하면, 자리로 채울 수 있는 항목(협찬 문구, 키워드 횟수, 꼭 넣을 문구, 태그, 링크, 사진 수)은 이미 맞아요."""
        try:
            from ai import draft as ai_draft
        except ImportError:
            self.skipTest("ai/ 코드가 없어요")
        result = engine.check(self.doc, ai_draft.to_request(self.got["made"]))
        status = {r["label"]: r["status"] for r in result["results"]}
        kept = [label for label, s in status.items() if s == "kept"]
        for word in ("제목", "#태그", "본문 키워드", "링크", "사진 12장"):
            self.assertTrue(any(word in label for label in kept), (word, status))
        self.assertEqual([p["status"] for p in result["principles"] if p["rule_id"] == "p1"], ["kept"])      # 협찬 표시가 맨 위에
        self.assertEqual(next(s for label, s in status.items() if "800자" in label), "missing")              # 글자 수는 블로거가 채워요

    def test_progress_line_and_draft_request(self):
        """"가이드 점검 통과" 표시 대신 한 줄: 가이드 항목 N개 중 M개 반영 · 남은 일 (2026-11-29 카티 결정)."""
        self.assertEqual(self.got["lines"], ["가이드 항목 9개 중 7개 반영 · 남은 일: 빈칸 3개, 글 1,240자 더, 사진 올린 뒤 다시 점검",
                                             "가이드 항목 4개 중 4개 반영 · 남은 일: 없음"])
        self.assertNotIn("통과", read("draft.js"))
        request = self.got["request"]
        self.assertEqual((request["version"], request["style_card"], len(request["memo"])), ("0.5", None, 3))
        self.assertEqual(sorted(request["memo"][0]), ["kind", "text"])               # 번호(m1…)는 서버가 붙여요
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema가 없어요")
        schema = json.loads((ROOT / "contracts" / "draft-request.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(request)), [])

    def test_draft_code_never_sends_or_stores(self):
        code = read("draft.js")
        for word in ("fetch(", "Api.", "XMLHttpRequest", "chrome.", "localStorage", "sessionStorage", "innerHTML"):
            self.assertNotIn(word, code, word)
        self.assertIsNone(re.search(r"\bS\.", code))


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
        # 로그인 쿠키는 계정 주소(me, consent, logout, account/delete)에만 실어요. 점검·AI 요청에는 싣지 않아요 (누가 점검했는지 서버가 모르게)
        self.assertIn("credentials: login ? 'include' : 'omit'", api)
        self.assertEqual(sorted(re.findall(r"post\('([\w/]+)'[^;]*?, true\)", api)),
                         ["account/delete", "admin/stats", "billing/cancel", "billing/history", "billing/start", "consent", "draft", "judge", "logout", "me"])      # 계정 주소와 유료 기능(초안, AI로 확인하기)만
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
            if name == "billing.html":                 # 결제 화면만 토스 결제 스크립트와 토스 주소를 허락해요 (2026-11-29, 아래에서 따로 봐요)
                text = text.replace(f'<script src="{TOSS_SDK}"></script>', "", 1).replace("https://js.tosspayments.com", "").replace("https://*.tosspayments.com", "")
            self.assertIsNone(re.search(r"https?://", text), f"{name}에 밖의 주소가 있어요")
        # 토스 스크립트는 결제 화면 하나에서만 불러요. 다른 화면의 보안 설정은 그대로예요
        self.assertEqual([n for n in OURS if "tosspayments" in read(n)], ["billing.html"])
        self.assertIn("connect-src 'self';", read("index.html"))

    def test_pasted_content_is_never_put_on_the_page_as_html(self):
        for name in ("app.js", "api.js", "analyze.js", "reader.js", "results.js", "selftest.js"):
            text = read(name)
            for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "createElement('img')", "new Image"):
                self.assertFalse(bad in text, f"{name}에 {bad}")
        self.assertIsNone(re.search(r"<(img|iframe|video|audio|object|embed)\b", read("index.html")))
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
            if name == "vault.js":                     # 보관함 내보내기 파일 하나뿐이에요 (가이드와 말투 카드. 내 글은 없어요: DeviceStorage에서 봐요)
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
        self.assertTrue(re.search(r"<title>PromPatch: [^<]+</title>", page))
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
        server = (ROOT / "be" / "server.py").read_text(encoding="utf-8")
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

    def test_logo_is_outlines_in_two_colors(self):
        """로고(2026-11-27): 글자는 윤곽선(path)이라 글꼴 없이도 같아요. 색은 남색 #23395B와 먹색 #1E2226뿐
        (어두운 바탕용은 흰색과 옅은 남색 #A9B8D3). 빨강은 원고 위 "고칠 곳" 표시에만 써서 로고에는 없어요 (디자인 방향 A)."""
        brand = ROOT / "docs" / "brand"
        files = [brand / n for n in ("prompatch-wordmark.svg", "prompatch-wordmark-dark.svg", "prompatch-symbol.svg",
                                    "prompatch-symbol-dark.svg")] + [FE / "favicon.svg"]
        for f in files:
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("<text", text, f.name)
            self.assertNotRegex(text, r"[Gg]radient", f.name)
            self.assertLessEqual(set(re.findall(r"#[0-9A-Fa-f]{6}", text)), {"#23395B", "#A9B8D3", "#1E2226", "#FFFFFF"}, f.name)
            self.assertNotIn("#B3141E", text, f.name)
        for name in ("index.html", "privacy.html", "404.html"):
            page = read(name)
            self.assertIn('<svg viewBox=', page.split("<!-- 로고: tools/make_logo.py가 넣어요 -->", 1)[1][:20], name)
            self.assertIn('class="wordmark"', page)
            self.assertIn('favicon-16.png', page)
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
        server = (ROOT / "be" / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("naver.com", server)                     # 서버는 네이버에 요청하지 않아요

    def test_reading_and_showing_are_separate_files(self):
        """8단계: 원고를 읽는 부분(reader.js)과 결과를 보여 주는 부분(results.js)은 상태(S)와 서버(Api)를 몰라요."""
        for name in ("reader.js", "results.js", "calendar.js", "style.js"):
            text = read(name)
            self.assertIsNone(re.search(r"\bS\.|\bApi\.", text), name)
        self.assertNotIn("document", read("reader.js"))
        server = (ROOT / "be" / "server.py").read_text(encoding="utf-8")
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
    """붙여 넣은 서식(HTML)을 fe/analyze.js로 읽은 결과. 임시 폴더의 시험 화면에서 돌리고 결과 JSON만 받아요."""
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
        req = dict(self.req, count_captions=False)
        d = engine.Draft(req)
        self.assertEqual((d.chars_with_spaces, d.chars), (376, 308))
        d = engine.Draft(dict(self.req, count_captions=True))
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
    """2026-11-27: 체험단 배너 거르기 (강남맛집 /_sp/, 리뷰노트 /gongjeong/). 배너는 사진 수에서 빼고 따로 세요.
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
        nothing = dict(self.read(photo("https://example.com/a.png") + text("교재를 한 달 써 봤어요.")), title="교재 후기")
        self.assertEqual(p1(nothing)["status"], "missing")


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
        """GIF는 사진 1장으로 세고, GIF 수는 따로 알려요. 움짤 개수 조건은 판단 보류, 사진 수 조건은 GIF를 넣은 값으로 판정 (2026-11-29)."""
        self.assertEqual(self.got["gifCount"], 1)
        quote = {"text": "움짤 1개 이상", "start": 0, "end": 8}
        conds = {"version": "0.4", "guide_id": "viewer-gif", "platform": None, "campaign_type": None, "conditions": [
            {"id": "c1", "type": "photo_count", "label": "사진 5장 이상", "countable": True, "params": {"min": 5}, "guide_quote": quote},
            {"id": "c2", "type": "photo_count", "label": "움짤 1개 이상", "countable": True, "params": {"min": 1, "gif": True},
             "guide_quote": quote}]}
        res = {r["condition_id"]: r for r in engine.check(conds, self.req)["results"]}
        self.assertEqual((res["c1"]["status"], res["c1"]["actual"]), ("kept", 5))
        self.assertEqual(res["c2"]["status"], "hold")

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
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            done = subprocess.run(
                [chrome, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
                 "--virtual-time-budget=6000", "--dump-dom", (FE / "index.html").as_uri() + "#selftest"],
                capture_output=True, timeout=120)
        dom = done.stdout.decode("utf-8", "replace")
        failed = [html.unescape(t) for good, t in re.findall(r'<li data-pass="(\w+)">(.*?)</li>', dom) if good != "true"]
        report = re.search(r'id="selftest"[^>]*>자체 시험 (\d+)/(\d+) 통과<', dom)
        self.assertIsNotNone(report, "자체 시험 결과가 화면에 나오지 않았어요 (스크립트 오류일 수 있어요)")
        self.assertEqual(failed, [])
        self.assertEqual(report.group(1), report.group(2))
        self.assertGreaterEqual(int(report.group(2)), 30)


if __name__ == "__main__":
    unittest.main()
