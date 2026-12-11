"""규칙 엔진 테스트. 실행: python -m unittest tests.checker.test_engine

- 예시 1은 카티의 정답지(criteria/sample-answer-key.md) 숫자로 고정해요.
- 나머지 조건 type은 정답지가 없어서, 지어낸 짧은 글과 기대값을 여기에 직접 적었어요.
- API를 부르지 않아요.
"""
import contextlib
import io
import json
import re
import unittest
from pathlib import Path

from packages.checker import engine, phrases

ROOT = Path(__file__).resolve().parents[2]


def load(name: str) -> dict:
    return json.loads((ROOT / "packages/contracts" / name).read_text(encoding="utf-8"))


def req(text: str, **kw) -> dict:
    base = {
        "version": "0.4", "input_mode": "html", "counts_source": "parsed", "title": None,
        "draft_text": text, "photo_count": None, "video_count": None, "has_map": None,
        "links": [], "hashtags": [], "media": [],
    }
    base.update(kw)
    return base


def cond(kind: str, params: dict, countable: bool = True, cid: str = "c1") -> dict:
    return {"id": cid, "type": kind, "label": "조건", "countable": countable, "params": params,
            "guide_quote": {"text": "가이드", "start": 0, "end": 3}}


def run(conds, request) -> dict:
    conds = conds if isinstance(conds, list) else [conds]
    return engine.check({"version": "0.4", "conditions": conds}, request)


def one(kind: str, params: dict, request: dict, **kw) -> dict:
    return run(cond(kind, params, **kw), request)["results"][0]


def rule(out: dict, rule_id: str) -> dict:
    return next(p for p in out["principles"] if p["rule_id"] == rule_id)


def starts(r: dict) -> list[int]:
    return [s["start"] for s in r["draft_spans"]]


def cut(text: str, s: dict) -> str:
    return text[s["start"]:s["end"]]


class DisclosureKeywordShown(unittest.TestCase):
    def test_keyword_inside_the_guide_disclosure_counts_and_is_shown(self):
        """2026-12-02 밤 카티 결정: 가이드 협찬 문구 안의 키워드도 "N회 이상"에 세고, "협찬 문구 안 1번 포함"을 같이 보여 줘요."""
        phrase = "달빛정원에서 음료를 무상으로 받아 쓴 글입니다"
        doc = {"version": "0.4", "conditions": [
            cond("keyword_count", {"keywords": ["달빛정원"], "min": 2, "pick": "any", "scope": "body"}, cid="k"),
            cond("disclosure", {"phrase": phrase, "position": "top"}, cid="d")]}
        for body, status in ((phrase + "\n\n달빛정원 라떼가 고소했어요.", "kept"), (phrase + "\n\n라떼가 고소했어요.", "missing")):
            got = {r["condition_id"]: r for r in engine.check(doc, {"version": "0.4", "input_mode": "text", "draft_text": body, "title": "제목", "photo_count": 0})["results"]}
            self.assertEqual(got["k"]["status"], status)
            self.assertIn("협찬 문구 안 1번 포함", got["k"]["note"])
        got = engine.check(doc, {"version": "0.4", "input_mode": "text", "draft_text": "달빛정원 라떼. 달빛정원 쿠키.", "title": "제목", "photo_count": 0})["results"]
        self.assertNotIn("협찬 문구 안", got[0]["note"])                                   # 문구 밖에서만 썼으면 붙이지 않아요


class Sample1(unittest.TestCase):
    """samples/draft-sample.md + criteria/sample-answer-key.md"""

    @classmethod
    def setUpClass(cls):
        cls.conditions = load("conditions.example.json")
        cls.request = load("check-request.example.json")
        cls.out = engine.check(cls.conditions, cls.request)
        cls.by_id = {r["condition_id"]: r for r in cls.out["results"]}

    def test_answer_key_numbers(self):
        r = self.by_id
        self.assertEqual((r["c1"]["status"], r["c1"]["actual"], r["c1"]["expected"]), ("missing", 3, 5))
        self.assertEqual(starts(r["c1"]), [33, 478, 578])
        self.assertEqual((r["c2"]["status"], r["c2"]["actual"], r["c2"]["expected"]), ("missing", 414, 450))
        self.assertEqual((r["c3"]["status"], r["c3"]["actual"], r["c3"]["expected"]), ("missing", 8, 10))
        self.assertEqual((r["c4"]["status"], starts(r["c4"])), ("kept", [0]))
        self.assertEqual(r["c5"]["status"], "missing")
        self.assertEqual([r[c]["status"] for c in ("c6", "c7", "c8")], ["hold"] * 3)
        self.assertEqual(self.out["summary"], {"kept": 1, "missing": 4, "hold": 3})

    def test_answer_key_shortfall_and_space_count(self):
        self.assertIn("2번 더", self.by_id["c1"]["note"])
        self.assertIn("36자 더", self.by_id["c2"]["note"])
        self.assertIn("2장 더", self.by_id["c3"]["note"])
        self.assertEqual(engine.Draft(self.request).chars_with_spaces, 550)   # 정답지 메모: 공백 포함이면 550자 (줄바꿈 안 셈, 11/28)

    def test_same_as_contract_example(self):
        """상태·숫자·위치·근거가 packages/contracts/check-result.example.json과 같아요. note 문장은 비교하지 않아요."""
        want = load("check-result.example.json")
        self.assertEqual(self.out["version"], want["version"])
        self.assertEqual(self.out["summary"], want["summary"])
        keys = ("condition_id", "label", "status", "expected", "actual", "unit", "draft_spans")
        self.assertEqual([{k: r[k] for k in keys} for r in self.out["results"]],
                         [{k: r[k] for k in keys} for r in want["results"]])
        keys = ("rule_id", "label", "status", "basis", "draft_spans")
        self.assertEqual([{k: p[k] for k in keys} for p in self.out["principles"]],
                         [{k: p[k] for k in keys} for p in want["principles"]])

    def test_same_result_three_times(self):
        again = [engine.check(self.conditions, self.request) for _ in range(3)]
        self.assertTrue(all(a == self.out for a in again))

    def test_output_matches_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema가 없어요 (pip install jsonschema)")
        validator = Draft202012Validator(load("check-result.schema.json"))
        for out in (self.out, engine.check(load("conditions.example-2.json"), GOOD2)):
            self.assertEqual([e.message for e in validator.iter_errors(out)], [])


# 예시 2 가이드(바다숲 녹차 스틱)에 맞춰 지어낸 원고. 기대값은 Claude가 적은 것이고 정답지가 아니에요.
BODY2 = (
    "업체로부터 제품을 제공받아 작성한 글입니다.\n"
    "\n"
    "사무실에서 마시기 좋은 바다숲녹차를 일주일 마셔 봤어요 🍵\n"
    "[사진]\n"
    "바다숲녹차는 찬물에도 잘 녹아요. 바다숲녹차 한 포면 한 잔이 돼요.\n"
    "찻잎을 곱게 갈아 만든 가루예요.\n"
    "*제품이 아닌 원료에 관한 내용입니다\n"
    "[동영상]\n"
    "오후에 바다숲녹차를 타 두면 퇴근할 때까지 마셔요.\n"
    "\n"
    "#바다숲녹차 #간편녹차"
)
GOOD2 = req(BODY2, title="바다숲녹차 일주일 후기, 바다숲 녹차 맛은", photo_count=15, video_count=1,
            has_map=False, hashtags=["#바다숲녹차", "#간편녹차"],
            links=[{"url": "https://example.invalid/shop", "start": None}],
            media=[{"kind": "photo", "start": BODY2.index("[사진]")}, {"kind": "video", "start": BODY2.index("[동영상]")}])


class Sample2(unittest.TestCase):
    """packages/contracts/conditions.example-2.json의 모든 type이 지어낸 원고에서 기대대로 나오는지."""

    @classmethod
    def setUpClass(cls):
        cls.out = engine.check(load("conditions.example-2.json"), GOOD2)
        cls.by_id = {r["condition_id"]: r for r in cls.out["results"]}

    def test_statuses(self):
        want = {
            "c1": "kept",      # 제목 키워드
            "c2": "kept",      # 태그에 키워드 1개 (pick: any)
            "c3": "kept",      # 본문 키워드 4번
            "c4": "kept",      # 대가성 문구 상단
            "c5": "kept",      # 제목 표기
            "c6": "kept",      # 금지어 없음
            "c7": "hold",      # 필수 문구는 있지만 "원료 문장 아래"인지는 판단 보류
            "c8": "kept",      # 필수 해시태그
            "c9": "hold",      # judgment
            "c10": "kept",     # 링크
            "c11": "missing",  # 1,000자
            "c12": "kept",     # 사진 15장
            "c13": "kept",     # 동영상
            "c14": "hold",     # 원고 밖 조건
        }
        self.assertEqual({k: r["status"] for k, r in self.by_id.items()}, want)

    def test_keyword_positions_after_emoji(self):
        r = self.by_id["c3"]
        self.assertEqual(r["actual"], 5)   # 본문 글 4번 + 본문 해시태그 1번 (2026-11-27부터 해시태그도 세요)
        self.assertEqual([cut(BODY2, s) for s in r["draft_spans"]], ["바다숲녹차"] * 5)
        self.assertIn("본문 4번 + 글 속 #태그 1번", r["note"])

    def test_length_shows_both_counts_when_guide_is_silent(self):
        note = self.by_id["c11"]["note"]
        d = engine.Draft(GOOD2)
        self.assertEqual(self.by_id["c11"]["actual"], d.chars_with_spaces)     # 가이드가 안 정하면 공백 포함으로 판정
        self.assertIn(f"띄어쓰기 포함 {d.chars_with_spaces:,}자, 띄어쓰기 빼고 {d.chars:,}자예요(줄바꿈은 세지 않아요)", note)
        self.assertIn("띄어쓰기까지 포함해서 셌어요. 가이드에 따로 기준이 없어요", note)

    def test_counts_say_where_the_number_came_from(self):
        self.assertIn("자동으로 센 사진 수", self.by_id["c12"]["note"])
        typed = engine.check(load("conditions.example-2.json"), dict(GOOD2, counts_source="user"))
        self.assertIn("적어 주신 사진 수", typed["results"][11]["note"])


class Rules(unittest.TestCase):
    def test_title_keyword(self):
        p = {"keywords": ["녹차스틱", "간편녹차"], "pick": "any"}
        r = one("title_keyword", p, req("본문", title="간편녹차 후기"))
        self.assertEqual((r["status"], r["draft_spans"]), ("kept", [{"start": 0, "end": 4, "field": "title"}]))
        self.assertEqual(one("title_keyword", p, req("본문", title="녹차 후기"))["status"], "missing")
        self.assertEqual(one("title_keyword", p, req("본문 간편녹차"))["status"], "hold")   # 제목을 모름
        self.assertEqual(one("title_keyword", dict(p, pick="each"), req("본문", title="간편녹차 후기"))["status"], "missing")

    def test_keyword_count_pick(self):
        text = "가가 나 가 나 가"
        any_ = one("keyword_count", {"keywords": ["가", "나"], "min": 4, "pick": "any", "scope": "body"}, req(text))
        self.assertEqual((any_["status"], any_["actual"], starts(any_)), ("kept", 4, [0, 1, 5, 9]))
        each = one("keyword_count", {"keywords": ["가", "나"], "min": 4, "pick": "each", "scope": "body"}, req(text))
        self.assertEqual((each["status"], each["actual"]), ("missing", 2))

    def test_keyword_does_not_overlap(self):
        r = one("keyword_count", {"keywords": ["아아"], "min": 1}, req("아아아아아"))
        self.assertEqual((r["actual"], starts(r)), (2, [0, 2]))

    def test_length_counts_body_only(self):
        text = "가 나\n[사진]\n다\n[지도]\n[동영상]\n라 😀"
        self.assertEqual(one("length", {"min": 5, "count_spaces": False}, req(text))["actual"], 5)
        self.assertEqual(one("length", {"min": 5, "count_spaces": True}, req(text))["actual"], len("가 나다라 😀"))   # 줄바꿈은 안 세요

    def test_counts_hold_when_unknown(self):
        self.assertEqual(one("photo_count", {"min": 3}, req("글"))["status"], "hold")
        self.assertEqual(one("video_count", {"min": 1}, req("글", video_count=0))["status"], "missing")
        self.assertEqual(one("map", {"position": None}, req("글"))["status"], "hold")

    def test_map_bottom(self):
        late = "가나다라마바사아자차\n[지도]\n\n#태그 #둘\n[사진]\n"
        early = "가나다라마바사아자차\n[지도]\n카"
        bottom = {"position": "bottom"}
        r = one("map", bottom, req(late, has_map=True, media=[{"kind": "map", "start": late.index("[지도]")}]))
        self.assertEqual((r["status"], cut(late, r["draft_spans"][0])), ("kept", "[지도]"))
        r = one("map", bottom, req(early, has_map=True, media=[{"kind": "map", "start": early.index("[지도]")}]))
        self.assertEqual((r["status"], cut(early, r["draft_spans"][0])), ("missing", "[지도]"))   # 뒤에 글 한 글자만 있어도
        self.assertEqual(one("map", bottom, req("글", input_mode="text", counts_source="user", has_map=True))["status"], "hold")
        self.assertEqual(one("map", bottom, req("글", has_map=False))["status"], "missing")

    def test_same_link_counts_once(self):
        url = "https://example.invalid/shop"
        text = f"구경은 {url} 에서 했어요."
        twice = [{"url": url, "start": text.index(url)}, {"url": url + "/", "start": None}]   # 글자 링크 + 카드
        r = one("link", {"min": 2, "url": None}, req(text, links=twice))
        self.assertEqual((r["status"], r["actual"]), ("missing", 1))
        self.assertEqual(one("link", {"min": 1, "url": None}, req(text, links=twice))["draft_spans"],
                         [{"start": text.index(url), "end": text.index(url) + len(url)}])
        self.assertEqual(one("link", {"min": 1, "url": url}, req("글", links=twice))["status"], "kept")
        self.assertEqual(one("link", {"min": 1, "url": "https://example.invalid/other"}, req("글", links=twice))["status"], "missing")

    def test_link_in_text_mode(self):
        text_only = dict(input_mode="text", counts_source="user")
        self.assertEqual(one("link", {"min": 1, "url": None}, req("글만 있어요", **text_only))["status"], "hold")
        self.assertEqual(one("link", {"min": 1, "url": None}, req("주소 https://example.invalid/a.", **text_only))["status"], "kept")

    def test_hashtag_pick(self):
        r = req("글 #녹차스틱에 #간편녹차", hashtags=["#녹차스틱에", "#간편녹차"])
        any_ = one("hashtag", {"tags": ["#녹차스틱", "#간편녹차"], "pick": "any"}, r)
        self.assertEqual((any_["status"], [cut(r["draft_text"], s) for s in any_["draft_spans"]]), ("kept", ["#간편녹차"]))
        self.assertEqual(one("hashtag", {"tags": ["#녹차스틱", "#간편녹차"], "pick": "each"}, r)["status"], "missing")
        self.assertEqual(one("hashtag", {"tags": ["#녹차스틱", "#간편녹차"]}, r)["status"], "missing")   # pick이 없으면 each

    def test_exact_phrase(self):
        p = {"allowed": "바다숲 녹차", "forbidden": ["바다숲 녹차 스틱"], "scope": "title"}
        bad = one("exact_phrase", p, req("본문", title="바다숲 녹차 스틱 후기"))
        self.assertEqual((bad["status"], bad["draft_spans"]), ("missing", [{"start": 0, "end": 9, "field": "title"}]))
        self.assertEqual(one("exact_phrase", p, req("본문", title="바다숲 녹차 후기"))["status"], "kept")
        self.assertEqual(one("exact_phrase", p, req("본문", title="녹차 후기"))["status"], "kept")   # 허용 표기가 없어도 지킴
        self.assertEqual(one("exact_phrase", p, req("본문"))["status"], "hold")

    def test_banned_terms_marks_words_that_only_contain_the_term(self):
        text = "효과가 좋아요. 효과적이에요. 역효과는 없어요."
        r = one("banned_terms", {"terms": ["효능", "효과"], "category": None, "scope": "body"}, req(text))
        # 따로 쓴 곳만 세요. 다른 낱말 안에 든 곳은 세지 않고 알려만 줘요 (2026-12-01 카티 결정. 전에는 3곳 모두 셌어요)
        self.assertEqual((r["status"], r["actual"], starts(r)), ("missing", 1, [0]))
        self.assertIn('다른 낱말 안에 든 2곳("효과적이에요", "역효과는")은 세지 않았어요. 뜻이 같은지 직접 확인해 주세요', r["note"])
        inside = one("banned_terms", {"terms": ["효능", "효과"], "scope": "body"}, req("효과적이에요. 역효과는 없어요."))
        self.assertEqual((inside["status"], inside["actual"], starts(inside)), ("hold", 0, [0, 9]))     # 다른 낱말 안에만 있으면 직접 볼 것
        self.assertTrue(inside["note"].startswith('쓰면 안 되는 말이 다른 낱말 안에만 있어요: "효과적이에요", "역효과는"'))
        plain = one("banned_terms", {"terms": ["효과"], "scope": "body"}, req("효과가 좋아요"))
        self.assertNotIn("다른 단어", plain["note"])
        self.assertEqual(one("banned_terms", {"terms": ["효과"], "scope": "body"}, req("좋아요"))["status"], "kept")
        self.assertEqual(one("banned_terms", {"terms": ["효과"]}, req("좋아요"))["status"], "hold")   # 제목을 모름
        self.assertEqual(one("banned_terms", {"terms": [], "category": "병명"}, req("글"), countable=False)["status"], "hold")

    def test_required_phrase(self):
        p = {"phrase": "*제품이 아닌 원료에 관한 내용입니다", "scope": "body"}
        self.assertEqual(one("required_phrase", p, req("찻잎이에요.\n*제품이 아닌 원료에 관한 내용입니다"))["status"], "kept")
        self.assertEqual(one("required_phrase", p, req("찻잎이에요."))["status"], "missing")
        after = one("required_phrase", dict(p, after="원료 특징 문장"), req("찻잎이에요.\n*제품이 아닌 원료에 관한 내용입니다"))
        self.assertEqual((after["status"], starts(after)), ("hold", [7]))

    def test_disclosure_first_paragraph_ends_at_blank_line(self):
        top = {"phrase": None, "position": "top"}
        first = "안녕하세요.\n제품을 제공받아 썼어요.\n\n본문이에요."
        r = one("disclosure", top, req(first))
        self.assertEqual((r["status"], cut(first, r["draft_spans"][0])), ("kept", "제품을 제공받아 썼어요."))
        self.assertIn("우리 기준", r["note"])
        late = "안녕하세요.\n\n본문이에요.\n제품을 제공받아 썼어요."
        self.assertEqual(one("disclosure", top, req(late, title="후기"))["status"], "missing")
        after_photo = "안녕하세요.\n[사진]\n제품을 제공받아 썼어요."
        self.assertEqual(one("disclosure", top, req(after_photo, title="후기"))["status"], "missing")
        photo_first = "[사진]\n\n제품을 제공받아 썼어요.\n\n본문이에요."
        self.assertEqual(one("disclosure", top, req(photo_first))["status"], "kept")

    def test_disclosure_in_title_counts(self):
        top = {"phrase": None, "position": "top"}
        r = one("disclosure", top, req("본문이에요.", title="[협찬] 녹차 후기"))
        self.assertEqual((r["status"], r["draft_spans"][0]["field"]), ("kept", "title"))
        self.assertEqual(one("disclosure", top, req("본문이에요.", title="녹차 후기"))["status"], "missing")
        self.assertEqual(one("disclosure", top, req("본문이에요."))["status"], "hold")   # 제목을 모름

    def test_disclosure_in_the_bloggers_own_words(self):
        """가이드가 문구를 정하지 않고 "협찬받은 글이라는 걸 밝혀 주세요"라고만 했을 때 (2026-12-04 밤 카티 결정).
        흔한 협찬 표현이면 지킴, 목록에 없는 말로 밝혔으면 빠짐이 아니라 직접 볼 것이에요. 문구를 넣으라는 항목은 그대로 빠짐이에요."""
        said = cond("disclosure", {"phrase": None, "position": None})
        said["guide_quote"]["text"] = "협찬받은 글이라는 걸 밝히는 문장은 꼭 넣어 주세요, 위치는 아무 데나 괜찮아요."
        for text in ("업체에서 이용권을 제공받아 작성했어요.\n\n본문이에요.", "본문이에요.\n이 글은 원고료를 받았어요."):
            with self.subTest(text=text):
                self.assertEqual(run(said, req(text, title="후기"))["results"][0]["status"], "kept")
        r = run(said, req("업체 후원으로 다녀왔어요.\n\n본문이에요.", title="후기"))["results"][0]
        self.assertEqual(r["status"], "hold")
        self.assertIn("직접 확인해 주세요", r["note"])
        self.assertEqual(run(said, req("본문이에요."))["results"][0]["status"], "hold")             # 제목을 몰라요
        self.assertEqual(run(said, req("본문이에요.", title="후기"))["results"][0]["status"], "missing")    # 밝힌 듯한 말이 아예 없으면 빠짐이에요
        phrase_line = cond("disclosure", {"phrase": None, "position": None})
        phrase_line["guide_quote"]["text"] = "공정위 문구를 넣어 주세요"
        self.assertEqual(run(phrase_line, req("업체 후원으로 다녀왔어요.", title="후기"))["results"][0]["status"], "missing")

    def test_clear_ad_words_are_a_disclosure_but_the_bare_word_is_not(self):
        """협찬 뜻이 분명한 광고 말은 지킴, "광고" 낱말 하나만 든 말은 아니에요 (2026-12-04 밤 카티 결정)."""
        top = {"phrase": None, "position": "top"}
        for line in ("이 글은 유료 광고를 포함하고 있어요.", "유료광고 글이에요.", "이 글은 광고예요.", "업체에서 의뢰한 광고입니다.",
                     "광고가 포함된 글이에요."):
            with self.subTest(line=line):
                self.assertEqual(one("disclosure", top, req(line + "\n\n본문이에요.", title="후기"))["status"], "kept")
        for line in ("광고 문의는 메일로 주세요.", "광고 같지 않게 솔직히 썼어요.", "광고 없이 편하게 봤어요.", "광고에서 본 그 메뉴예요."):
            with self.subTest(line=line):
                self.assertNotEqual(one("disclosure", top, req(line + "\n\n본문이에요.", title="후기"))["status"], "kept")

    def test_disclosure_with_guide_phrase(self):
        p = {"phrase": "업체로부터 음료를 제공받아 작성한 글입니다", "position": "top"}
        other = one("disclosure", p, req("음료를 제공받아 썼어요.\n\n본문.", title="후기"))
        self.assertEqual(other["status"], "missing")
        self.assertIn("가이드 문구와 같지 않아요", other["note"])

    def test_needs_review_is_judged_and_flagged(self):
        r = one("photo_count", {"min": 5, "needs_review": True}, req("글", photo_count=3))
        self.assertEqual((r["status"], r["expected"], r["actual"]), ("missing", 5, 3))
        self.assertIn("가이드를 확인해 주세요", r["note"])
        self.assertNotIn("가이드를 확인해 주세요", one("photo_count", {"min": 5}, req("글", photo_count=3))["note"])

    def test_positions_are_capped_but_the_count_is_not(self):
        text = "가 " * 1000
        r = one("keyword_count", {"keywords": ["가"], "min": 1, "pick": "any", "scope": "body"}, req(text))
        self.assertEqual((r["actual"], len(r["draft_spans"]), starts(r)[:3]), (1000, engine.MAX_SPANS, [0, 2, 4]))
        self.assertIn(f"{engine.MAX_SPANS}곳만 표시", r["note"])
        few = one("keyword_count", {"keywords": ["가"], "min": 1, "pick": "any", "scope": "body"}, req("가 가"))
        self.assertNotIn("곳만 표시", few["note"])

    def test_conditions_that_cannot_be_counted_ask_the_blogger_to_check(self):
        """셀 수 없는 조건은 판단 보류로 두고, 결과마다 "이 조건은 직접 확인해 주세요"라고 알려요."""
        ask = engine.CHECK_YOURSELF
        text = "찻잎이에요.\n*안내 문구"
        holds = [
            one("judgment", {"question": "느낌이 있는가"}, req(text), countable=False),
            one("photo_count", {"min": 1, "subject": "매장 외관"}, req(text, photo_count=5), countable=False),
            one("outside_draft", {"what": "기간"}, req(text), countable=False),
            one("required_phrase", {"phrase": "*안내 문구", "scope": "body", "after": "찻잎 문장"}, req(text)),
        ]
        for r in holds:
            self.assertEqual(r["status"], "hold")
            self.assertIn(ask, r["note"])
        # 낱말 없이 종류만 막은 쓰면 안 되는 말은 무엇을 볼지 말해요 (2026-12-11)
        self.assertEqual(one("banned_terms", {"terms": [], "category": "질병 이름"}, req(text), countable=False)["note"],
                         "가이드가 쓰지 말라고 한 내용이 글에 없는지 확인해 주세요")
        doc = {"version": "0.4", "campaign_type": "기자단", "conditions": []}
        self.assertIn(ask, rule(engine.check(doc, req(text)), "p6")["note"])
        for sample, request in (("conditions.example.json", load("check-request.example.json")), ("conditions.example-2.json", GOOD2)):
            conditions = load(sample)
            out = engine.check(conditions, request)
            for c, r in zip(conditions["conditions"], out["results"]):
                if not c["countable"]:
                    self.assertEqual((r["status"], ask in r["note"]), ("hold", True), c["id"])
        # 숫자를 몰라서 보류인 것은 "넣으면 판정해요"라고 해요 (직접 확인하라는 말이 아니에요)
        self.assertNotIn(ask, one("photo_count", {"min": 3}, req(text))["note"])

    def test_broken_params_become_hold(self):
        self.assertEqual(one("keyword_count", {"keywords": [], "min": 3}, req("글"))["status"], "hold")
        self.assertEqual(one("length", {"min": "1000"}, req("글"))["status"], "hold")
        self.assertEqual(one("keyword_count", {"keywords": ["가"], "min": 1, "scope": "어딘가"}, req("가"))["status"], "hold")
        self.assertEqual(one("새로운종류", {}, req("글"))["status"], "hold")


class FromCounter(unittest.TestCase):
    """감자님 packages/checker/counter.py·tests/checker/test_counter.py(팀 저장소 PR #14)에서 가져온 규칙과 테스트."""

    def test_spacing_must_match_exactly(self):
        r = one("keyword_count", {"keywords": ["전포동 카페"], "min": 1}, req("전포동카페 전포동  카페"))
        self.assertEqual((r["status"], r["actual"]), ("missing", 0))

    def test_missing_min_is_hold_not_one(self):
        for kind, params in (("keyword_count", {"keywords": ["가"]}), ("length", {"count_spaces": False}),
                             ("photo_count", {}), ("video_count", {"min": None})):
            r = one(kind, params, req("가", photo_count=3, video_count=1))
            self.assertEqual((r["status"], r["note"]), ("hold", engine.NO_MIN), kind)


class RuleTable(unittest.TestCase):
    """2단계: 조건 종류마다 규칙 하나, 정적 분석은 원고 한 편에 0.1초 안."""

    def test_every_contract_type_has_a_rule(self):
        schema = load("conditions.schema.json")
        kinds = schema["properties"]["conditions"]["items"]["properties"]["type"]["enum"]
        self.assertEqual(set(kinds), set(engine.RULES))

    def test_new_type_needs_only_one_entry(self):
        engine.RULES["시험용"] = lambda c, p, d: engine.result(c, "kept", "규칙 하나로 동작해요")
        try:
            self.assertEqual(one("시험용", {}, req("글"))["status"], "kept")
        finally:
            del engine.RULES["시험용"]

    def test_static_check_is_under_100ms(self):
        import time
        para = "전포동 카페에 다녀왔어요. 녹차라떼가 맛있었고 https://example.invalid/a 주소도 있어요. #전포동카페\n[사진]\n대표사진 삭제\n"
        text = "체험단으로 제품을 제공받아 작성했어요.\n\n" + para * 60          # 약 6천 자, 사진 60장
        conds = [cond(k, p, cid=f"c{i}") for i, (k, p) in enumerate([
            ("title_keyword", {"keywords": ["전포동 카페"], "pick": "any"}),
            ("keyword_count", {"keywords": ["전포동 카페", "녹차라떼"], "min": 5, "pick": "any", "scope": "title_and_body"}),
            ("length", {"min": 1000, "count_spaces": None}),
            ("photo_count", {"min": 15}), ("video_count", {"min": 1}), ("link", {"min": 1, "url": None}),
            ("map", {"position": "bottom"}), ("hashtag", {"tags": ["#전포동카페"]}),
            ("exact_phrase", {"allowed": "전포동 카페", "forbidden": ["전포동카페"], "scope": "body"}),
            ("banned_terms", {"terms": ["효능", "최고"], "scope": "title_and_body"}),
            ("required_phrase", {"phrase": "제공받아", "scope": "body"}),
            ("disclosure", {"phrase": None, "position": "top"}),
            ("outside_draft", {"what": "기간"}), ("judgment", {"question": "비교 내용이 없는가"}),
        ])]
        request = req(text, title="전포동 카페 후기", photo_count=60, video_count=0, has_map=False,
                      hashtags=["#전포동카페"])
        run(conds, request)                      # 첫 실행(정규식 컴파일 등)은 빼고 재요
        start = time.perf_counter()
        out = run(conds, request)
        took = time.perf_counter() - start
        self.assertEqual(len(out["results"]), 14)
        self.assertLess(took, 0.1, f"정적 분석 {took:.3f}초")


class AnswerKeyRules(unittest.TestCase):
    """정답지 03~07의 "세는 규칙 메모"에서 정한 세 가지 (2026-11-26, 카티 결정)."""

    def test_body_hashtag_and_url_lines_are_counted(self):
        """글자 수 기준(2026-11-27): 본문 글 블록에 직접 쓴 해시태그 줄과 주소 줄도 세요. 자리 표시 줄은 빼요."""
        url = "https://example.invalid/shop"
        text = f"가나 다 {url}\n[사진]\n[동영상]\n[지도]\n{url}\n#태그 #둘"
        r = one("length", {"min": 1, "count_spaces": False}, req(text))
        self.assertEqual(r["actual"], len("가나다") + 2 * len(url) + len("#태그#둘"))
        self.assertEqual(one("link", {"min": 1, "url": None}, req(text))["actual"], 1)   # 같은 주소는 링크 1개

    def test_p3_ignores_photo_lines_between_sentences(self):
        """p3: 사이에 [사진] 줄이 있어도 이어진 두 문장으로 봐요."""
        kw = cond("keyword_count", {"keywords": ["녹차"], "min": 5, "pick": "any", "scope": "body"})
        split = rule(run(kw, req("오늘은 녹차 이야기예요.\n\n[사진]\n[사진]\n\n녹차는 물에 잘 녹아요.")), "p3")
        self.assertEqual(split["status"], "hold")
        self.assertIn("이어진 두 문장", split["note"])
        apart = rule(run(kw, req("오늘은 녹차 이야기예요.\n\n[사진]\n\n맛있어요.\n\n녹차는 물에 잘 녹아요.")), "p3")
        self.assertEqual(apart["status"], "kept")

    def test_keyword_inside_a_forbidden_form_is_still_counted(self):
        """키워드가 금지 표기 안에 들어 있어도("달무리 국수집" 안의 "달무리 국수") 그대로 세요."""
        text = "달무리 국수에 갔어요. 달무리 국수집은 조용해요."
        r = one("keyword_count", {"keywords": ["달무리 국수"], "min": 2, "pick": "any", "scope": "body"}, req(text))
        self.assertEqual((r["status"], r["actual"], starts(r)), ("kept", 2, [0, 13]))
        bad = one("exact_phrase", {"allowed": "달무리 국수", "forbidden": ["달무리 국수집"], "scope": "body"}, req(text))
        self.assertEqual((bad["status"], starts(bad)), ("missing", [13]))


class BannerDisclosure(unittest.TestCase):
    """2026-11-27: 대가성 표시를 맨 위 체험단 배너 그림으로도 판정해요 (요청의 banner_top, 화면이 서식에서 찾아요).
    배너도 문구도 없을 때만 "없음", 글만 붙여 넣어 그림을 못 보면 판단 보류로 안내해요."""
    TEXT = "교재를 한 달 써 봤어요.\n매일 조금씩 공부했어요."

    def p1(self, **kw):
        out = run([], req(self.TEXT, title="교재 후기", **kw))
        return next(p for p in out["principles"] if p["rule_id"] == "p1")

    def test_banner_only_without_words_is_kept(self):
        p = self.p1(banner_top=True, banner_count=1)
        self.assertEqual(p["status"], "kept")
        self.assertIn("협찬 표시가 있어요(맨 위 배너)", p["note"])

    def test_no_banner_and_no_words_is_missing(self):
        self.assertEqual(self.p1(banner_top=False, banner_count=0)["status"], "missing")
        self.assertEqual(self.p1()["status"], "missing")              # 서식인데 값이 없으면 배너 없음으로 봐요
        # #41: 글 맨 위 협찬 배지는 붙여넣기에 안 들어와요. 결과는 그대로이고 못 본다는 것만 알려요 (가이드가 문구를 정했으면 붙이지 않아요)
        self.assertIn(engine.BADGE_UNSEEN, self.p1()["note"])
        plain, named = cond("disclosure", {"phrase": None, "position": "top"}), cond("disclosure", {"phrase": "제공받은 글", "position": "top"})
        self.assertIn(engine.BADGE_UNSEEN, run(plain, req(self.TEXT, title="교재 후기"))["results"][0]["note"])
        self.assertNotIn(engine.BADGE_UNSEEN, run(named, req(self.TEXT, title="교재 후기"))["results"][0]["note"])

    def test_text_only_paste_cannot_see_the_banner(self):
        p = self.p1(input_mode="text", counts_source="user", banner_top=None)
        self.assertEqual(p["status"], "hold")
        self.assertIn("협찬 문구를 못 찾았어요. 배너 그림을 넣었다면 괜찮아요", p["note"])
        later = run([], req("교재를 써 봤어요.\n\n" * 5 + "제품을 제공받아 작성했어요.", title="교재 후기",
                            input_mode="text", counts_source="user"))
        p = next(p for p in later["principles"] if p["rule_id"] == "p1")
        self.assertEqual(p["status"], "missing")                       # 문구가 뒤쪽에 있는 것은 그대로 알려요
        self.assertIn("배너 그림을 넣었다면 괜찮아요", p["note"])

    def test_disclosure_condition_accepts_a_top_banner_unless_the_guide_names_the_words(self):
        plain = cond("disclosure", {"phrase": None, "position": "top"})
        self.assertEqual(one("disclosure", plain["params"], req(self.TEXT, title="교재 후기", banner_top=True))["status"], "kept")
        self.assertEqual(one("disclosure", plain["params"], req(self.TEXT, title="교재 후기", banner_top=False))["status"], "missing")
        unseen = one("disclosure", plain["params"], req(self.TEXT, title="교재 후기", input_mode="text", counts_source="user"))
        self.assertEqual(unseen["status"], "hold")
        named = {"phrase": "체험단으로 제공받았어요", "position": "top"}
        self.assertEqual(one("disclosure", named, req(self.TEXT, title="교재 후기", banner_top=True))["status"], "missing")

    def test_a_banner_asked_on_another_line_does_not_stand_in_for_the_words(self):
        """2026-12-04 카티 결정: 가이드가 배너와 협찬 문구를 각각 따로 요구할 때만, 배너가 있어도 글에 문구가 없으면 고칠 것이에요."""
        banner = {**cond("judgment", {"question": "글 맨 위에 협찬 배너를 넣었는가", "banner": "top"}, countable=False, cid="c1"),
                  "guide_quote": {"text": "배너를 붙여 주세요", "start": 0, "end": 10}}
        words = {**cond("disclosure", {"phrase": None, "position": "top"}, cid="c2"), "guide_quote": {"text": "문구도 적어 주세요", "start": 11, "end": 21}}
        status = lambda conds, request: [r["status"] for r in run(conds, request)["results"]]
        self.assertEqual(status([banner, words], req(self.TEXT, title="교재 후기", banner_top=True)), ["kept", "missing"])
        self.assertEqual(status([banner, words], req("업체에서 교재를 제공받아 썼어요.\n" + self.TEXT, title="교재 후기", banner_top=True)), ["kept", "kept"])
        self.assertEqual(status([banner, words], req(self.TEXT, title="교재 후기", input_mode="text", counts_source="user")), ["hold", "missing"])
        self.assertNotIn("배너 그림을 넣었다면 괜찮아요", run([banner, words], req(self.TEXT, title="교재 후기", input_mode="text", counts_source="user"))["results"][1]["note"])
        # 같은 줄에서 나온 두 항목이면 전처럼 배너가 협찬 표시예요
        same = {**words, "guide_quote": banner["guide_quote"]}
        self.assertEqual(status([banner, same], req(self.TEXT, title="교재 후기", banner_top=True)), ["kept", "kept"])

    def test_a_banner_that_is_the_disclosure_is_enough_on_its_own(self):
        """2026-12-04 카티 결정: 배너가 곧 협찬 표시인 가이드에서는 배너만 있어도 "고칠 것"이 뜨지 않아요.
        줄 이름만 다른 줄에 있거나("협찬 표기" / "협찬 문구(배너)") 문구를 글자로 적으라고 요구하지 않았으면 전처럼 배너가 문구를 대신해요."""
        pair = lambda banner_line, words_line, same=False: [
            {**cond("judgment", {"question": "글 맨 위에 협찬 배너를 넣었는가", "banner": "top"}, countable=False, cid="c1"),
             "guide_quote": {"text": banner_line, "start": 0, "end": len(banner_line)}},
            {**cond("disclosure", {"phrase": None, "position": "top"}, cid="c2"),
             "guide_quote": {"text": banner_line if same else words_line, "start": 0 if same else 100, "end": len(banner_line) if same else 100 + len(words_line)}}]
        status = lambda conds, **kw: [r["status"] for r in run(conds, req(self.TEXT, title="교재 후기", **kw))["results"]]
        for banner_line, words_line in (("협찬 문구(배너)", "협찬 표기"), ("협찬 배너", "협찬 문구"), ("협찬 배너", "협찬 문구 표기"),
                                        ("- 받은 배너를 글 맨 위에 넣어 주세요", "- 협찬 표기를 꼭 해 주세요"),          # 표기가 곧 배너일 수 있어요
                                        ("- 배너는 사진과 함께 맨 위에 넣어 주세요", "협찬 표기")):
            with self.subTest(banner=banner_line, words=words_line):
                self.assertEqual(status(pair(banner_line, words_line), banner_top=True), ["kept", "kept"])
                self.assertEqual(status(pair(banner_line, words_line), banner_top=False), ["hold", "missing"])     # 배너도 문구도 없으면 협찬 표시가 고칠 것이에요 (배너 항목은 그림이라 늘 직접 볼 것)
                self.assertEqual(status(pair(banner_line, words_line), input_mode="text", counts_source="user"), ["hold", "hold"])   # 글만 붙여 넣으면 배너를 못 봐요
        # 각각 따로 요구한 가이드: 다른 줄에서 문구를 글자로 적어 달라고 했거나, 둘 다 넣으라는 말이 있어요
        for banner_line, words_line, same in (("- 받은 배너를 글 맨 위에 넣어 주세요", "※ 협찬 문구를 글 첫 줄에 꼭 적어 주세요 (예: 제품을 제공받아 썼어요)", False),
                                              ("협찬 배너 필수", "협찬 문구 필수", False),
                                              ("- 배너도 꼭 넣어 주세요", "협찬 표기", False),
                                              ("배너와 협찬 문구 둘 다 넣어 주세요", "", True)):
            with self.subTest(banner=banner_line, words=words_line):
                self.assertEqual(status(pair(banner_line, words_line, same), banner_top=True), ["kept", "missing"])


class Decisions(unittest.TestCase):
    """2026-11-26 카티 결정 (정답지 03~07을 재고 나서 정한 세는 규칙). 1번은 2026-11-27에 바뀌었어요."""

    def test_1_keyword_inside_a_body_hashtag_is_counted(self):
        """2026-11-27 카티 결정으로 바뀜: 본문에 직접 쓴 #해시태그 안의 키워드도 세요 (예전: 뺐어요).
        "본문 글 N번 + 해시태그 M번"으로 나눠 보여 주고, 해시태그로 기준을 채우면 안내만 붙여요 (판정은 지킴)."""
        text = "솔바람 차를 마셨어요. 솔바람 좋아요.\n\n#솔바람 #아침솔바람차"
        r = one("keyword_count", {"keywords": ["솔바람"], "min": 3, "pick": "any", "scope": "body"}, req(text))
        self.assertEqual((r["status"], r["actual"], starts(r)), ("kept", 4, [0, 13, 24, 31]))
        self.assertIn("본문 2번 + 글 속 #태그 2번", r["note"])
        self.assertIn("#태그까지 세서 숫자를 채웠어요(\"솔바람\"). 본문에도 넣으면 더 자연스러워요", r["note"])
        only = one("keyword_count", {"keywords": ["솔바람"], "min": 1, "scope": "body"}, req("차를 마셨어요.\n#솔바람"))
        self.assertEqual(only["status"], "kept")
        self.assertIn("#태그로만 채웠어요", only["note"])
        plain = one("keyword_count", {"keywords": ["솔바람"], "min": 2, "scope": "body"}, req(text))
        self.assertNotIn("해시태그로", plain["note"])         # 본문 글만으로 기준을 넘으면 안내하지 않아요
        many = one("keyword_count", {"keywords": ["솔바람", "녹차"], "min": 3, "scope": "body"}, req(text))
        self.assertIn('"솔바람" 4번(본문 2번 + 글 속 #태그 2번)', many["note"])

    def test_2_tied_keywords_all_show_their_positions(self):
        text = "가가 나나 가가 나나 다다"
        r = one("keyword_count", {"keywords": ["가가", "나나", "다다"], "min": 3, "pick": "any", "scope": "body"}, req(text))
        self.assertEqual((r["status"], r["actual"], starts(r)), ("missing", 2, [0, 3, 6, 9]))
        self.assertIn('"가가", "나나" 2번', r["note"])
        none = one("keyword_count", {"keywords": ["라라", "마마"], "min": 1, "pick": "any", "scope": "body"}, req(text))
        self.assertEqual((none["actual"], none["draft_spans"]), (0, []))

    def test_3_sentence_position_includes_the_final_period(self):
        text = "안녕하세요.\n\n본문이에요.\n\n본 글은 제품을 제공받아 썼습니다. 끝!"
        r = one("disclosure", {"phrase": None, "position": "top"}, req(text, title="후기"))
        s = r["draft_spans"][0]
        self.assertEqual((r["status"], cut(text, s), text[s["end"]]), ("missing", "본 글은 제품을 제공받아 썼습니다.", " "))
        guide = one("disclosure", {"phrase": "제품을 제공받아", "position": None}, req(text))
        self.assertEqual(cut(text, guide["draft_spans"][0]), "제품을 제공받아")      # 가이드 문구는 문구 자리 그대로

    def test_4_map_is_at_the_bottom_when_no_text_paragraph_follows(self):
        def judge(text):
            media = [{"kind": "map", "start": text.index("[지도]")}]
            return one("map", {"position": "bottom"}, req(text, has_map=True, media=media))["status"]
        self.assertEqual(judge("짧은 글.\n[지도]\n\n#태그 #둘"), "kept")                # 글 앞쪽이어도 뒤에 글이 없으면 하단
        self.assertEqual(judge("아주 긴 글 " * 50 + "\n[지도]\n\n감사합니다."), "missing")   # 글 뒤쪽이어도 뒤에 글이 있으면 아님
        self.assertEqual(judge("글.\n[지도]\nhttps://example.invalid/a\n[사진]\n#태그"), "kept")   # 주소 줄, 사진 줄, 해시태그 줄은 글이 아님
        self.assertEqual(judge("글.\n[지도]\n주소는 https://example.invalid/a 예요"), "missing")       # 주소가 든 문장은 글

    def test_5_press_campaign_p6_stays_on_hold(self):
        doc = {"version": "0.4", "campaign_type": "기자단", "conditions": []}
        self.assertEqual(rule(engine.check(doc, req("자료를 바탕으로 썼어요.")), "p6")["status"], "hold")

    def test_6_summary_leaves_out_conditions_outside_the_draft(self):
        conds = [cond("photo_count", {"min": 1}, cid="c1"),
                 cond("outside_draft", {"what": "기간"}, countable=False, cid="c2"),
                 cond("judgment", {"question": "느낌이 있는가"}, countable=False, cid="c3")]
        out = run(conds, req("글", photo_count=2))
        self.assertEqual(out["summary"], {"kept": 1, "missing": 0, "hold": 1})
        self.assertEqual([r["status"] for r in out["results"]], ["kept", "hold", "hold"])   # 결과 목록에는 그대로 있어요


class Principles(unittest.TestCase):
    def test_p1(self):
        late = req("안녕하세요.\n\n본문이에요.\n\n제품을 제공받아 썼어요.", title="후기")
        p = rule(run([], late), "p1")
        self.assertEqual((p["status"], cut(late["draft_text"], p["draft_spans"][0])), ("missing", "제품을 제공받아 썼어요."))
        self.assertIn("불리하다고 밝힌 패턴", p["note"])
        self.assertIn("우리 기준", p["note"])
        self.assertEqual(rule(run([], req("본문이에요.", title="후기")), "p1")["status"], "missing")
        self.assertEqual(rule(run([], req("본문이에요.")), "p1")["status"], "hold")
        self.assertEqual(rule(run([], req("본문이에요.", title="협찬 후기")), "p1")["status"], "kept")

    def test_p2(self):
        text = "소정의 수수료를 지급받을수 있음.\n\n본문이에요."
        p = rule(run([], req(text)), "p2")
        self.assertEqual(p["status"], "missing")
        self.assertIn("지급받을수 있", [cut(text, s) for s in p["draft_spans"]])
        self.assertEqual(rule(run([], req("제품을 제공받아 썼어요.")), "p2")["status"], "kept")

    def test_unclear_words_alone_are_not_a_disclosure(self):
        """'체험단'·'체험 후기'만 있는 문장은 협찬 표시로 보지 않고 애매한 표현으로 알려요 (공정위 지침의 명확하지 않은 예, 지어낸 글)."""
        ask = cond("disclosure", {"phrase": None, "position": "top"})
        three = lambda out: [out["results"][0]["status"], rule(out, "p1")["status"], rule(out, "p2")["status"]]
        for word in ("체험단", "체험 후기", "체험후기"):
            text = f"모래알 카페 {word}예요.\n\n라떼가 고소했어요."
            # 서식째 붙이거나 확장으로 읽어서 배너가 없는 것을 알 때: 협찬 항목, p1, p2 모두 고칠 것
            out = run(ask, req(text, title="모래알 카페"))
            self.assertEqual(three(out), ["missing"] * 3, word)
            self.assertEqual([cut(text, s) for s in rule(out, "p2")["draft_spans"]], [word])
            self.assertIn("만으로는 협찬인지 알기 어려워요", rule(out, "p2")["note"])
            # 글만 붙여 넣어 배너 그림을 못 볼 때: 고치라고 하지 않고 직접 볼 것
            unseen = run(ask, req(text, title="모래알 카페", input_mode="text"))
            self.assertEqual(three(unseen), ["hold"] * 3, word)
            self.assertIn("배너 그림을 넣었다면 괜찮아요", rule(unseen, "p2")["note"])
            # 맨 위 배너가 있으면 배너가 협찬 표시라서 알리지 않아요
            self.assertEqual(three(run(ask, req(text, title="모래알 카페", banner_top=True))), ["kept"] * 3, word)
        # 제목에만 적었을 때도 같아요
        titled = run(ask, req("라떼가 고소했어요.", title="모래알 카페 체험단"))
        self.assertEqual((three(titled), [s.get("field") for s in rule(titled, "p2")["draft_spans"]]), (["missing"] * 3, ["title"]))
        # 대가성 표현이 함께 있으면 협찬 표시예요
        self.assertEqual(three(run(ask, req("체험단으로 음료를 제공받아 썼어요.\n\n라떼가 고소했어요.", title="모래알 카페"))), ["kept"] * 3)
        # 분명한 협찬 표시가 맨 위에 있으면 본문 중간의 "체험 후기"는 건드리지 않아요
        mid = "음료를 제공받아 썼어요.\n\n라떼가 고소했어요.\n\n솔직한 체험 후기였어요."
        self.assertEqual(three(run(ask, req(mid, title="모래알 카페"))), ["kept"] * 3)
        # 협찬 표시가 아예 없고 본문 중간에만 있을 때: p2는 알리지 않아요 (협찬 표시가 없다는 것은 협찬 항목과 p1이 알려요)
        only_mid = run(ask, req("라떼가 고소했어요.\n\n솔직한 체험 후기였어요.", title="모래알 카페"))
        self.assertEqual(three(only_mid), ["missing", "missing", "kept"])

    def test_guide_phrase_with_only_an_unclear_word_stays_kept(self):
        """가이드가 정한 문구가 '체험단'뿐이면 잘 지킨 것은 그대로 두고, 공정위가 어떻게 보는지 한 줄을 더해요."""
        line = "가이드 문구대로 썼어요. 다만 공정위는 '체험단'만으로는 분명하지 않다고 봐요"
        phrase = "모래알 카페 체험단으로 다녀온 후기입니다."
        for position in ("top", None):
            out = run(cond("disclosure", {"phrase": phrase, "position": position}), req(phrase + "\n\n라떼가 고소했어요.", title="모래알 카페"))
            self.assertEqual([out["results"][0]["status"], rule(out, "p1")["status"], rule(out, "p2")["status"]], ["kept"] * 3)
            self.assertIn(line, out["results"][0]["note"])
        # 가이드 문구에 대가성 표현이 함께 있으면 그 줄을 붙이지 않아요
        clear = "모래알 카페 체험단으로 음료를 제공받아 쓴 후기입니다."
        out = run(cond("disclosure", {"phrase": clear, "position": "top"}), req(clear + "\n\n라떼가 고소했어요.", title="모래알 카페"))
        self.assertEqual(out["results"][0]["status"], "kept")
        self.assertNotIn("분명하지 않다고", out["results"][0]["note"])
        # 가이드 문구를 쓰지 않았으면 그 줄을 붙이지 않아요 (고칠 것 그대로)
        out = run(cond("disclosure", {"phrase": phrase, "position": "top"}), req("라떼가 고소했어요.", title="모래알 카페"))
        self.assertEqual(out["results"][0]["status"], "missing")
        self.assertNotIn("가이드 문구대로", out["results"][0]["note"])

    def test_p1_kept_notes_ask_to_check_what_we_cannot_see(self):
        """p1 "잘 지킨 것"에 안내 한 줄: 첫 문단이면 글자 크기·색, 제목이면 제목 길이, 배너만 있으면 배너 글자. 판정은 그대로예요."""
        body, title, banner = engine.TOP_BODY_HINT, engine.TOP_TITLE_HINT, "배너 글자가 또렷하게 보이는지 확인해 주세요"
        ask = cond("disclosure", {"phrase": None, "position": "top"})
        cases = (
            (req("제품을 제공받아 썼어요.\n\n맛있어요.", title="모래알 카페 후기"), body),
            (req("맛있어요.", title="모래알 카페 협찬 후기"), title),
            (req("맛있어요.", title="모래알 카페 후기", banner_top=True), banner),
        )
        for request, want in cases:
            out = run(ask, request)
            p = rule(out, "p1")
            self.assertEqual(p["status"], "kept", want)
            for hint in (body, title, banner):
                self.assertEqual(hint in p["note"], hint == want, (want, p["note"]))
                self.assertNotIn(hint, out["results"][0]["note"])            # 가이드 항목 카드의 설명은 그대로예요
            self.assertEqual(out["results"][0]["status"], "kept")
            self.assertNotRegex(p["note"], r"\d+\s*자")                       # 제목이 몇 자에서 잘리는지는 말하지 않아요
        # 고칠 것·직접 볼 것에는 붙이지 않아요
        for request in (req("맛있어요.\n\n제품을 제공받아 썼어요.", title="후기"), req("맛있어요.", title="후기", banner_top=False), req("맛있어요.")):
            p = rule(run(ask, request), "p1")
            self.assertNotEqual(p["status"], "kept")
            for hint in (body, title, banner):
                self.assertNotIn(hint, p["note"])

    def test_p3(self):
        kw = cond("keyword_count", {"keywords": ["녹차"], "min": 1, "pick": "any", "scope": "body"})
        many = rule(run(kw, req("녹차 좋아요.\n\n맛있어요.\n\n녹차 또.\n\n그래요.\n\n녹차 끝.")), "p3")
        self.assertEqual((many["status"], len(many["draft_spans"])), ("hold", 3))
        self.assertIn("2배", many["note"])
        kw5 = cond("keyword_count", {"keywords": ["녹차"], "min": 5, "pick": "any", "scope": "body"})
        twice = rule(run(kw5, req("녹차 좋아요. 녹차 맛있어요.")), "p3")
        self.assertEqual(twice["status"], "hold")
        self.assertIn("이어진 두 문장", twice["note"])
        self.assertEqual(rule(run(kw5, req("녹차 좋아요. 맛있어요. 녹차 또.")), "p3")["status"], "kept")
        self.assertNotIn("p3", [p["rule_id"] for p in run([], req("녹차 좋아요."))["principles"]])     # 가이드에 키워드 횟수가 없으면 해당 없어서 빼요 (2026-12-08)
        # 해시태그 안의 키워드는 반복으로 치지 않아요
        tagged = rule(run(kw5, req("녹차가 맛있어요.\n\n#녹차 #차", hashtags=["#녹차", "#차"])), "p3")
        self.assertEqual((tagged["status"], tagged["draft_spans"]), ("kept", []))
        self.assertIn('"녹차" 1번', tagged["note"])

    def test_p3_skips_the_accepted_sentence_outside_the_first_paragraph(self):
        """p3: 가이드의 협찬 항목이 자리를 정하지 않았으면, 첫 문단 밖에 있어도 협찬 표시로 인정한 그 문장은 반복으로 세지 않아요 (지어낸 글)."""
        accepted = "달빛정원에서 음료를 제공받아 썼어요."
        text = "라떼가 고소했어요.\n\n" + accepted + "\n\n달빛정원은 조용해서 공부하기 좋았어요."
        kw = cond("keyword_count", {"keywords": ["달빛정원"], "min": 3, "pick": "any", "scope": "body"}, cid="c2")
        out = run([cond("disclosure", {"phrase": None, "position": None}), kw], req(text))
        card = out["results"][0]
        self.assertEqual((card["status"], [cut(text, s) for s in card["draft_spans"]]), ("kept", [accepted]))    # 카드가 인정한 문장
        self.assertEqual((rule(out, "p3")["status"], rule(out, "p3")["draft_spans"]), ("kept", []))
        # 가이드가 자리를 "맨 위"로 정했거나 협찬 항목이 없으면, 첫 문단 밖의 협찬 문장은 인정한 문장이 아니라서 전처럼 세요
        for conds in ([cond("disclosure", {"phrase": None, "position": "top"}), kw], [kw]):
            p = rule(run(conds, req(text)), "p3")
            self.assertEqual((p["status"], len(p["draft_spans"])), ("hold", 2), len(conds))

    def test_p3_title_repeat_is_something_to_look_at(self):
        """p3: 제목 안에서 같은 키워드를 되풀이하면 "직접 볼 것"으로 알려요 (2번 이상은 우리 기준, 지어낸 글)."""
        kw = cond("keyword_count", {"keywords": ["달빛정원"], "min": 1, "pick": "any", "scope": "body"}, cid="c2")
        in_title = cond("title_keyword", {"keywords": ["부산대 카페"], "pick": "any"})
        body = "달빛정원에 다녀왔어요.\n\n조용해서 공부하기 좋았어요."
        twice = "달빛정원 후기, 부산대 카페 달빛정원"
        p = rule(run([in_title, kw], req(body, title=twice)), "p3")
        self.assertEqual((p["status"], [(s.get("field"), twice[s["start"]:s["end"]]) for s in p["draft_spans"]]),
                         ("hold", [("title", "달빛정원")] * 2))
        self.assertIn('제목에 "달빛정원"이 2번 나와요(우리 기준). 한 번으로 줄일지 확인해 보세요', p["note"])
        # 한 번이면 전과 같아요
        self.assertEqual(rule(run([in_title, kw], req(body, title="부산대 카페 달빛정원 후기")), "p3")["status"], "kept")
        # 2026-12-02 밤 카티 결정: 가이드가 정한 제품명 표기 안에 든 키워드는 반복으로 세지 않아요 (정한 말끼리 낱말을 나눈 것)
        cream = cond("title_keyword", {"keywords": ["수분크림"], "pick": "any"})
        name = cond("exact_phrase", {"allowed": "이슬결 수분크림", "forbidden": ["이슬결 보습크림"], "scope": "title_and_body"}, cid="c3")
        shared = "수분크림 후기, 이슬결 수분크림 써 봤어요"
        self.assertNotIn("p3", [p["rule_id"] for p in run([cream, name], req(body, title=shared))["principles"]])   # 반복으로 세지 않으니 볼 것이 없어요
        self.assertIn('제목에 "수분크림"이 2번 나와요', rule(run(cream, req(body, title=shared)), "p3")["note"])      # 표기를 정하지 않았으면 전처럼 세요
        # 가이드의 제목 키워드도 봐요. 본문 키워드 횟수가 가이드에 없어도 제목은 볼 수 있어요
        only_title = rule(run(in_title, req(body, title="부산대 카페 추천, 부산대 카페 달빛정원")), "p3")
        self.assertEqual((only_title["status"], len(only_title["draft_spans"])), ("hold", 2))
        self.assertIn('"부산대 카페"가 2번', only_title["note"])
        self.assertNotIn("p3", [p["rule_id"] for p in run(in_title, req(body, title="부산대 카페 달빛정원"))["principles"]])   # 반복도 횟수도 없으면 빠져요 (2026-12-08)
        # 긴 키워드 안에 든 짧은 키워드는 따로 세지 않아요
        short = cond("keyword_count", {"keywords": ["카페"], "min": 1, "pick": "any", "scope": "body"}, cid="c3")
        self.assertEqual(rule(run([in_title, short], req("카페에 다녀왔어요.", title="부산대 카페 달빛정원 카페 후기")), "p3")["status"], "kept")
        self.assertEqual(rule(run([in_title, short], req("카페에 다녀왔어요.", title="부산대 카페, 조용한 카페, 예쁜 카페")), "p3")["status"], "hold")
        # 제목을 모르면 보지 않아요
        self.assertEqual(rule(run([in_title, kw], req(body)), "p3")["status"], "kept")
        # 본문 반복이 함께 있어도 직접 볼 것이에요 (2026-12-02 카티 결정). 제목 이야기를 뒤에 붙여요
        both = rule(run([in_title, kw], req("달빛정원 좋아요. 달빛정원 또 가요.", title=twice)), "p3")
        self.assertEqual((both["status"], [s.get("field") for s in both["draft_spans"]]), ("hold", ["title", "title", None, None]))
        self.assertIn("이어진 두 문장", both["note"])
        self.assertIn("제목에", both["note"])

    def test_p3_skips_guide_phrase(self):
        """p3: 가이드가 정한 문구(협찬 문구, 꼭 넣을 문구) 안의 키워드는 반복으로 세지 않아요 (지어낸 글, #50 시험)."""
        phrase = "본 포스팅은 달빛정원으로부터 음료를 제공받아 작성되었습니다."
        text = phrase + "\n\n달빛정원은 부산대 정문에서 걸어서 5분이에요. 조용해서 공부하기 좋았어요.\n\n라떼가 고소했어요."
        kw = cond("keyword_count", {"keywords": ["달빛정원"], "min": 3, "pick": "any", "scope": "body"}, cid="c2")
        top = cond("disclosure", {"phrase": phrase, "position": "top"})
        for fixed in (top, cond("required_phrase", {"phrase": phrase})):
            p = rule(run([fixed, kw], req(text)), "p3")
            self.assertEqual((p["status"], p["draft_spans"]), ("kept", []), fixed["type"])
            self.assertIn('"달빛정원" 1번', p["note"])
        # 문구 밖에서 이어지면 전처럼 알려요. 조사는 받침에 맞춰요
        both = rule(run([top, kw], req(text.replace("조용해서", "달빛정원은 조용해서"))), "p3")
        self.assertEqual((both["status"], len(both["draft_spans"])), ("hold", 2))
        self.assertIn('"달빛정원"이 반복돼요', both["note"])
        # 가이드가 정한 문구를 글에 그대로 쓰지 않았으면, 협찬 표시로 알아본 문장을 빼요 (2026-12-01 카티 결정. 전에는 반복으로 셌어요)
        other = cond("disclosure", {"phrase": "달빛정원 협찬을 받아 쓴 글입니다.", "position": "top"})
        self.assertEqual(rule(run([other, kw], req(text)), "p3")["status"], "kept")
        many = rule(run(cond("keyword_count", {"keywords": ["달빛정원"], "min": 1, "pick": "any", "scope": "body"}),
                        req("달빛정원 좋아요.\n\n맛있어요.\n\n달빛정원 또.\n\n그래요.\n\n달빛정원 끝.")), "p3")
        self.assertIn('"달빛정원"을 3번 썼어요', many["note"])

    def test_p3_skips_the_accepted_disclosure_sentence(self):
        """p3: 가이드가 협찬 문구를 정하지 않았으면, 협찬 표시로 인정한 문장 하나만 반복으로 세지 않아요 (지어낸 글)."""
        first = "달빛정원에서 음료를 제공받아 썼어요."
        text = first + "\n\n달빛정원은 부산대 정문에서 걸어서 5분이에요. 조용해서 공부하기 좋았어요."
        kw = cond("keyword_count", {"keywords": ["달빛정원"], "min": 3, "pick": "any", "scope": "body"}, cid="c2")
        for conds in ([cond("disclosure", {"phrase": None, "position": "top"}), kw],
                      [cond("disclosure", {"phrase": None, "position": None}), kw], [kw]):      # 끝은 협찬 항목이 없는 가이드 (p1만)
            out = run(conds, req(text))
            self.assertEqual((rule(out, "p3")["status"], rule(out, "p3")["draft_spans"]), ("kept", []), len(conds))
            # 뺀 문장은 카드가 "잘 지킨 것"으로 보여 주는 바로 그 문장이에요
            shown = (out["results"][0] if len(conds) == 2 else rule(out, "p1"))
            self.assertEqual((shown["status"], [cut(text, s) for s in shown["draft_spans"]]), ("kept", [first]))
        # 하나만 빼요: 협찬 표현이 든 문장이 더 있으면 그 문장부터는 전처럼 세요
        two = rule(run([kw], req(text.replace("\n\n", " 달빛정원 협찬으로 다녀왔어요.\n\n", 1))), "p3")
        self.assertEqual((two["status"], len(two["draft_spans"])), ("hold", 2))
        # 협찬 표시가 아닌 문장은 전과 같아요
        self.assertEqual(rule(run([kw], req("달빛정원에 다녀왔어요.\n\n달빛정원은 조용해요.")), "p3")["status"], "hold")
        # 협찬 표시가 제목에 있어도, 본문 첫 문단에 협찬 표현이 든 문장이 있으면 그 문장은 빼요
        titled = run([kw], req(text, title="달빛정원 협찬 후기"))
        self.assertEqual([s.get("field") for s in rule(titled, "p1")["draft_spans"]], ["title"])       # 카드는 제목을 보여 줘요
        self.assertEqual((rule(titled, "p3")["status"], rule(titled, "p3")["draft_spans"]), ("kept", []))
        # 첫 문단 밖의 협찬 문장은 건드리지 않아요 (제목에 협찬 표시가 있고 본문 첫 문단은 보통 문장일 때)
        later = "달빛정원에 다녀왔어요.\n\n맛있어요.\n\n달빛정원에서 음료를 제공받았어요.\n\n달빛정원은 조용해요."
        out = rule(run([kw], req(later, title="달빛정원 협찬 후기")), "p3")
        self.assertEqual((out["status"], starts(out)), ("hold", [later.index("달빛정원에서"), later.rindex("달빛정원")]))
        plain = run([kw], req("달빛정원에 다녀왔어요.\n\n달빛정원은 조용해요.", title="달빛정원 협찬 후기"))
        self.assertEqual((rule(plain, "p1")["status"], rule(plain, "p3")["status"]), ("kept", "hold"))

    def test_p4_counts_addresses_once_and_skips_required_links(self):
        def links(n):
            return [{"url": f"https://example.invalid/{i}", "start": None} for i in range(n)]
        need1 = cond("link", {"min": 1, "url": None})
        self.assertEqual(rule(run(need1, req("글", links=links(4))), "p4")["status"], "kept")       # 필수 1 + 밖 3
        # 넘어도 고칠 것이 아니라 직접 볼 것이에요 (2026-12-01 카티 결정. 전에는 고칠 것이었어요)
        self.assertEqual(rule(run(need1, req("글", links=links(5))), "p4")["status"], "hold")       # 필수 1 + 밖 4
        self.assertEqual(rule(run(need1, req("글", links=links(4) + links(4))), "p4")["status"], "kept")   # 같은 주소
        self.assertEqual(rule(run([], req("글", links=links(4))), "p4")["status"], "hold")

    def test_p4_does_not_count_links_inside_naver(self):
        """네이버 안 링크(지도·플레이스·블로그·스마트스토어 등)는 바깥 링크로 세지 않고, 몇 개를 안 셌는지 알려요 (2026-12-01)."""
        naver = ["https://naver.me/abcd", "https://map.naver.com/p/entry/place/1", "https://m.place.naver.com/restaurant/1",
                 "https://smartstore.naver.com/example", "http://cafe.naver.com/example"]
        out = [f"https://shop.example.invalid/{i}" for i in range(3)]
        as_links = lambda urls: [{"url": u, "start": None} for u in urls]
        p4 = rule(run([], req("글", links=as_links(naver + out))), "p4")
        self.assertEqual(p4["status"], "kept")                                    # 바깥은 3개뿐이에요
        self.assertTrue(p4["note"].startswith("바깥 링크가 3개예요 (네이버 안 링크 5개는 세지 않았어요). "), p4["note"])
        over = rule(run([], req("글", links=as_links(naver[:1] + out + ["https://other.example.invalid/x"]))), "p4")
        self.assertEqual(over["status"], "hold")
        self.assertEqual(over["note"], "바깥 링크가 4개예요 (네이버 안 링크 1개는 세지 않았어요). 줄일지 직접 확인해 주세요. "
                                       "네이버는 홍보만을 위한 바깥 링크를 지나치게 넣지 말라고 안내해요. "
                                       "가이드에 없는 링크가 3개를 넘으면 알려요. 이 숫자는 우리 기준이에요")
        # 가이드가 넣으라고 한 링크가 네이버 안 주소면 바깥 링크에서 빼지 않아요 (처음부터 세지 않았으니까요)
        store = cond("link", {"min": 1, "url": "https://smartstore.naver.com/example"})
        both = rule(run(store, req("글", links=as_links(["https://smartstore.naver.com/example"] + out + ["https://other.example.invalid/x"]))), "p4")
        self.assertEqual(both["status"], "hold")
        self.assertTrue(both["note"].startswith("바깥 링크가 4개예요 (네이버 안 링크 1개는 세지 않았어요). "), both["note"])
        # 둘 다 있으면 한 괄호에 같이 적어요
        outer = cond("link", {"min": 1, "url": out[0]})
        mixed = rule(run(outer, req("글", links=as_links(naver[:2] + out))), "p4")
        self.assertTrue(mixed["note"].startswith("바깥 링크가 2개예요 (가이드가 넣으라고 한 링크 1개는 뺐고, 네이버 안 링크 2개는 세지 않았어요). "), mixed["note"])
        # 이름이 비슷할 뿐인 다른 사이트는 바깥이에요
        fake = ["https://naver.com.example.invalid/a", "https://notnaver.com/a", "https://example.invalid/naver.com", "https://example.invalid/?u=naver.me"]
        self.assertTrue(rule(run([], req("글", links=as_links(fake))), "p4")["note"].startswith("바깥 링크가 4개예요. "))

    def test_p5(self):
        self.assertEqual(rule(run([], req("가" * 59, photo_count=2)), "p5")["status"], "hold")
        self.assertIn("글을 더 쓸지 직접 확인해 주세요", rule(run([], req("가" * 59, photo_count=2)), "p5")["note"])      # 직접 볼 것 (2026-12-02 카티 결정)
        self.assertEqual(rule(run([], req("가" * 60, photo_count=2)), "p5")["status"], "kept")
        self.assertEqual(rule(run([], req("가")), "p5")["status"], "hold")
        self.assertEqual(rule(run([], req("가", photo_count=0)), "p5")["status"], "kept")

    def test_p6_only_for_press_campaigns(self):
        def ids(campaign_type):
            doc = {"version": "0.4", "campaign_type": campaign_type, "conditions": []}
            return [p["rule_id"] for p in engine.check(doc, req("글"))["principles"]]
        self.assertEqual(ids("기자단"), ["p1", "p2", "p4", "p5", "p6"])        # p3은 가이드에 키워드 횟수가 없어서 빠져요 (2026-12-08)
        self.assertEqual(ids("체험"), ["p1", "p2", "p4", "p5"])
        self.assertEqual(ids(None), ["p1", "p2", "p4", "p5"])
        doc = {"version": "0.4", "campaign_type": "기자단", "conditions": []}
        self.assertEqual(rule(engine.check(doc, req("글")), "p6")["status"], "hold")

    def test_no_guarantee_wording(self):
        """결과 문구에 보장 표현이 없어요."""
        outs = [engine.check(load("conditions.example.json"), load("check-request.example.json")),
                engine.check(load("conditions.example-2.json"), GOOD2)]
        text = json.dumps(outs, ensure_ascii=False)
        for banned in ("상위노출", "노출 보장", "준수 보장", "보장돼", "보장해"):
            self.assertNotIn(banned, text)


class EditorPaste(unittest.TestCase):
    """네이버 글쓰기 화면에서 본문을 복사해 붙여 넣은 원고: 편집 화면 줄과 숨은 문자가 섞여 와요."""

    # 맨 앞과 맨 뒤에 U+FEFF, 줄 끝은 \r\n. 사진 한 장에 편집 화면 줄 세 개가 붙어 있어요.
    PASTE = "﻿\r\nㅇㅇㅇㅇ\r\n대표사진 삭제\r\nAI 활용 설정\r\n사진 설명을 입력하세요.\r\ndddd\r\n﻿"

    def both(self):
        """\\r\\n인 것, \\n인 것, 숨은 문자가 따로 한 줄이 아니라 글에 붙어 온 것."""
        glued = "﻿ㅇㅇㅇㅇ\r\n대표사진 삭제\r\nAI 활용 설정\r\n사진 설명을 입력하세요.\r\ndddd﻿"
        return [self.PASTE, self.PASTE.replace("\r\n", "\n"), glued]

    def test_nfd_hangul_is_counted_as_nfc_and_spans_point_to_the_original(self):
        """자모가 나뉜 한글(NFD, 맥에서 복사할 때 등)도 같은 글자 수·키워드 수. 위치는 받은 원고 그대로예요."""
        import unicodedata
        nfc_text = "녹차 후기예요.\r\n녹차라떼와 녹차.\n[지도]\n#녹차"
        # 화면이 넣는 [지도] 같은 자리 표시 줄은 NFC 그대로이고, 블로거가 쓴 글만 NFD예요
        lines = nfc_text.split("\n")
        nfd = "\n".join(l if l in engine.MARKS else unicodedata.normalize("NFD", l) for l in lines)
        self.assertNotEqual(len(nfd), len(nfc_text))
        title = unicodedata.normalize("NFD", "녹차 후기")
        map_at = nfd.index("[지도]")
        conds = [cond("keyword_count", {"keywords": ["녹차"], "min": 3, "scope": "title_and_body"}, cid="k"),
                 cond("length", {"min": 1, "count_spaces": False}, cid="l"),
                 cond("map", {"position": "bottom"}, cid="m")]
        a = run(conds, req(nfc_text, title="녹차 후기", has_map=True, media=[{"kind": "map", "start": nfc_text.index("[지도]")}]))
        b = run(conds, req(nfd, title=title, has_map=True, media=[{"kind": "map", "start": map_at}]))
        for x, y in zip(a["results"], b["results"]):
            self.assertEqual((x["status"], x["actual"]), (y["status"], y["actual"]), x["condition_id"])
        k = b["results"][0]
        self.assertEqual(k["actual"], 5)     # 제목 1 + 본문 글 3 + 본문 해시태그 1
        for s in k["draft_spans"]:
            src = title if s.get("field") == "title" else nfd
            self.assertEqual(unicodedata.normalize("NFC", src[s["start"]:s["end"]]), "녹차")
        self.assertEqual(b["results"][2]["draft_spans"], [{"start": map_at, "end": map_at + 4}])

    def test_nfd_link_span_shared_by_two_results_is_mapped_once(self):
        """같은 링크 위치가 조건 두 개와 p4에 같이 들어가도 원래 위치로 한 번만 바꿔요."""
        import unicodedata
        url = "https://example.invalid/a"
        nfd = unicodedata.normalize("NFD", "녹차 후기 녹차 후기 ") + url
        links = [{"url": url, "start": nfd.index(url)}] + [{"url": f"https://example.invalid/{i}", "start": None} for i in range(5)]
        conds = [cond("link", {"min": 1, "url": None}, cid="l1"), cond("link", {"min": 1, "url": None}, cid="l2")]
        out = run(conds, req(nfd, links=links))
        spans = [s for r in out["results"] + out["principles"] for s in r["draft_spans"]]
        self.assertGreaterEqual(len(spans), 3)
        for s in spans:
            self.assertEqual(nfd[s["start"]:s["end"]], url)

    def test_editor_lines_hidden_characters_and_cr_are_not_counted(self):
        for text in self.both():
            without = one("length", {"min": 1, "count_spaces": False}, req(text))
            self.assertEqual(without["actual"], len("ㅇㅇㅇㅇdddd"))
            self.assertIn("편집 화면 줄 3개", without["note"])
            self.assertEqual(one("length", {"min": 1, "count_spaces": True}, req(text))["actual"], len("ㅇㅇㅇㅇdddd"))

    def test_words_inside_editor_lines_are_not_found(self):
        for text in self.both():
            r = one("keyword_count", {"keywords": ["사진"], "min": 1}, req(text))
            self.assertEqual((r["status"], r["actual"], r["draft_spans"]), ("missing", 0, []))
            self.assertEqual(one("banned_terms", {"terms": ["설정"], "category": None, "scope": "body"}, req(text))["status"], "kept")

    def test_positions_point_into_the_pasted_text_as_it_came(self):
        for text in self.both():
            r = one("keyword_count", {"keywords": ["dddd"], "min": 1}, req(text))
            self.assertEqual([cut(text, s) for s in r["draft_spans"]], ["dddd"])

    def test_only_lines_on_the_list_are_left_out(self):
        text = "대표사진 삭제함\nAI 활용 설정 방법\n본문"
        r = one("length", {"min": 1, "count_spaces": False}, req(text))
        self.assertEqual(r["actual"], len("대표사진삭제함AI활용설정방법본문"))
        self.assertNotIn("편집 화면 줄", r["note"])
        self.assertEqual(one("keyword_count", {"keywords": ["사진"], "min": 1}, req(text))["actual"], 1)
        self.assertEqual(one("photo_count", {"min": 1}, req(text))["status"], "hold")

    def test_hidden_characters_next_to_text(self):
        text = "​대표사진 설정​\n﻿본문​이에요 ⁠끝"
        self.assertEqual(one("length", {"min": 1, "count_spaces": False}, req(text))["actual"], len("본문이에요끝"))
        self.assertEqual(one("length", {"min": 1, "count_spaces": True}, req(text))["actual"], len("본문이에요 끝"))
        r = one("keyword_count", {"keywords": ["본문"], "min": 1}, req(text))
        self.assertEqual([cut(text, s) for s in r["draft_spans"]], ["본문"])
        # 낱말 가운데에 숨은 문자가 끼어 있으면 지금처럼 다른 낱말로 봐요 (새로 찾아 주지 않아요)
        self.assertEqual(one("keyword_count", {"keywords": ["본문이에요"], "min": 1}, req(text))["actual"], 0)

    def test_photo_count_uses_editor_lines_only_when_no_number_was_given(self):
        text = self.PASTE
        seen = one("photo_count", {"min": 1}, req(text, input_mode="text", counts_source="user"))
        self.assertEqual((seen["status"], seen["actual"]), ("kept", 1))
        self.assertIn("\"대표사진\" 줄로 센", seen["note"])
        self.assertEqual(one("photo_count", {"min": 2}, req(text))["status"], "missing")
        self.assertEqual(one("video_count", {"min": 1}, req(text))["status"], "hold")      # 동영상은 줄로 세지 않아요

        typed = one("photo_count", {"min": 3}, req(text, input_mode="text", counts_source="user", photo_count=3))
        self.assertEqual((typed["status"], typed["actual"]), ("kept", 3))                  # 입력한 수가 먼저예요
        self.assertIn("적어 주신 사진 수", typed["note"])
        self.assertIn("서로 달라요", typed["note"])
        same = one("photo_count", {"min": 1}, req(text, input_mode="text", counts_source="user", photo_count=1))
        self.assertNotIn("달라요", same["note"])

    def test_two_photos_make_two(self):
        text = "글\n대표사진 삭제\nAI 활용 설정\n내가 쓴 사진 설명\n글\n대표사진 설정\nAI 활용 설정\n사진 설명을 입력하세요."
        self.assertEqual(one("photo_count", {"min": 2}, req(text))["actual"], 2)
        self.assertEqual(one("length", {"min": 1, "count_spaces": False}, req(text))["actual"], len("글내가쓴사진설명글"))

    def test_first_paragraph_skips_a_hidden_first_line_and_ends_at_a_photo(self):
        top = {"phrase": None, "position": "top"}
        hidden_first = "﻿\r\n제품을 제공받아 썼어요.\r\n\r\n본문이에요."
        r = one("disclosure", top, req(hidden_first))
        self.assertEqual((r["status"], cut(hidden_first, r["draft_spans"][0])), ("kept", "제품을 제공받아 썼어요."))
        after_photo = "안녕하세요.\n대표사진 삭제\nAI 활용 설정\n사진 설명을 입력하세요.\n제품을 제공받아 썼어요."
        self.assertEqual(one("disclosure", top, req(after_photo, title="후기"))["status"], "missing")   # [사진] 줄 뒤와 같아요

    def test_text_without_editor_lines_says_nothing_about_them(self):
        out = engine.check(load("conditions.example.json"), load("check-request.example.json"))
        for r in out["results"]:
            self.assertNotIn("편집 화면", r["note"])
            self.assertNotIn("대표사진", r["note"])


class Privacy(unittest.TestCase):
    def test_engine_prints_and_logs_nothing(self):
        """엔진은 받은 가이드·원고 글을 화면이나 로그에 찍지 않아요."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertNoLogs(level="DEBUG"):
            engine.check(load("conditions.example.json"), load("check-request.example.json"))
            engine.check(load("conditions.example-2.json"), GOOD2)
            run(cond("length", {"min": "깨진 값"}), req("글"))
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_engine_source_has_no_output_or_file_calls(self):
        for module in (engine, phrases):
            source = Path(module.__file__).read_text(encoding="utf-8")
            for call in ("print(", "logging", "open(", "write_text(", "sys.stdout", "sys.stderr"):
                self.assertNotIn(call, source, f"{Path(module.__file__).name}에 {call}")



class ViewerLookAlikes(unittest.TestCase):
    """보기 화면 줄과 닮은 본문 문장은 빼지 않아요."""

    def test_citation_and_likes_sentences_in_the_body_stay(self):
        text = "녹차 이야기예요.\n[출처] 네이버 지식백과\n공감 가는 댓글이 많았어요."
        self.assertIsNone(engine.guess_title(text))
        self.assertEqual(engine.Draft(req(text)).viewer_lines, 0)
        self.assertEqual(engine.guess_title(text + "\n[출처] 녹차 후기|작성자 가나다"), "녹차 후기")


if __name__ == "__main__":
    unittest.main()


class KeywordGuide(unittest.TestCase):
    """7-2: 내 원고만 보는 키워드 안내 (외부 데이터 없음). 판정 상태는 바꾸지 않고 note에만 안내해요."""

    def test_title_keyword_front_or_back_moved_to_advice(self):
        """2026-12-02 밤: 앞쪽·뒤쪽 안내는 결과 설명이 아니라 "검색에 잘 뜨게" 조언 카드예요 (뒤쪽일 때만)."""
        c = cond("title_keyword", {"keywords": ["녹차"]})
        front, back = run(c, req("본문", title="녹차 스틱 한 달 후기")), run(c, req("본문", title="한 달 동안 마셔 본 후기 녹차"))
        self.assertEqual((front["results"][0]["status"], back["results"][0]["status"]), ("kept", "kept"))
        self.assertNotIn("앞쪽", front["results"][0]["note"] + back["results"][0]["note"])
        kinds = lambda out: [t["kind"] for t in out["tips"] if t.get("group")]
        self.assertNotIn("title_front", kinds(front))
        card = next(t for t in back["tips"] if t["kind"] == "title_front")
        self.assertEqual((card["group"], card["grade"], card["draft_spans"]), ("search", "C", [{"field": "title", "start": 15, "end": 17}]))
        self.assertIn("16번째 글자부터", card["note"])
        bracket = run(c, req("본문", title="[리뷰] 녹차 스틱 한 달 후기"))
        self.assertNotIn("title_front", kinds(bracket))          # 맨 앞 대괄호는 습관이라 건너뛰어요

    def test_body_keyword_in_first_part_or_not(self):
        early = one("keyword_count", {"keywords": ["녹차"], "min": 1}, req("녹차를 마셨어요.\n" + "가" * 400))
        late = one("keyword_count", {"keywords": ["녹차"], "min": 1}, req("가" * 400 + "\n녹차를 마셨어요."))
        self.assertEqual((early["status"], late["status"]), ("kept", "kept"))
        self.assertIn("글 앞부분(본문 앞 300자)에 키워드가 나와요", early["note"])
        self.assertIn("앞부분(본문 앞 300자)에는 키워드가 없어요. 확인해 보세요", late["note"])
        none = one("keyword_count", {"keywords": ["녹차"], "min": 1}, req("가" * 50))
        self.assertNotIn("앞부분", none["note"])          # 한 번도 없으면 위치 안내는 하지 않아요

    def test_repeat_warning_uses_the_official_sentence_and_no_number_claim(self):
        text = "녹차를 마셨어요. 오늘은 날이 맑아요. " * 4
        p = rule(run(cond("keyword_count", {"keywords": ["녹차"], "min": 1}), req(text)), "p3")
        self.assertEqual(p["status"], "hold")
        self.assertIn("줄일지 직접 확인해 주세요. 네이버는 관련 없는 키워드를 억지로 넣지 말라고 안내해요", p["note"])
        self.assertIn("억지로 끼워 넣지 마세요", p["basis"])
        self.assertNotIn("반복적인 키워드 나열", p["note"] + p["basis"])

    def test_repeat_factor_comes_from_a_setting(self):
        import os
        from unittest import mock
        for value, want in (("5", 5), ("0", 2), ("abc", 2), ("", 2)):
            with mock.patch.dict(os.environ, {"PROMPATCH_KEYWORD_REPEAT_FACTOR": value}):
                self.assertEqual(engine._setting("PROMPATCH_KEYWORD_REPEAT_FACTOR", 2), want)
        text = "녹차 하나. 다른 문장. 녹차 둘. 다른 문장. 녹차 셋. 다른 문장."
        conds = cond("keyword_count", {"keywords": ["녹차"], "min": 1})
        self.assertEqual(rule(run(conds, req(text)), "p3")["status"], "hold")      # 3회 > 1회 × 2
        with mock.patch.object(engine, "KEYWORD_REPEAT_FACTOR", 3):
            self.assertEqual(rule(run(conds, req(text)), "p3")["status"], "kept")     # 3회 ≤ 1회 × 3


# 10단계: 보기 화면에서 복사한 글 (지어낸 예시. 실제 글의 모양만 따랐어요)
VIEWER = "\n".join([
    "일상 기록",                                  # 카테고리
    "솔바람 녹차 한 달 마셔 본 후기 | 녹차추천",          # 제목
    "",
    "프로파일",
    " 가나다 ・ 2026. 1. 2. 10:00",
    "URL 복사  이웃추가 ",
    "본문 기타 기능",
    "",
    "이 글은 업체로부터 제품을 제공받아 작성했어요.",
    "\u200b",
    "녹차를 매일 마셨어요.\r",
    "",
    "https://example.invalid/item",
    "",
    "",
    "솔바람 녹차 30포 : 솔바람상회",
    "[솔바람상회] 녹차 전문 브랜드",
    "",
    "example.invalid",
    "",
    "접기/펴기",
    "녹차 우리는 영상 (1)",
    "Previous imageNext image",
    "녹차 향이 좋았어요.",
    "#녹차 #녹차추천",
    "저작자 명시 필수 영리적 사용 불가 내용 변경 불가",
    "태그",
    "#녹차",
    "#녹차추천",
    "  공감 3  이 글에 공감한 블로거 열고 닫기 댓글 쓰기  이 글에 댓글 단 블로거 열고 닫기",
    "[출처] 솔바람 녹차 한 달 마셔 본 후기 | 녹차추천|작성자 가나다",
])


EDITOR_TEXT = "\n".join([          # 글쓰기 화면에서 글만 복사한 모양 (지어낸 글, samples/editor/와 같은 블록 순서)
    "오늘은 시험맛집에 다녀왔어요.",
    "대표",
    "사진 삭제",
    "AI 활용 설정",
    "사진 설명을 입력하세요.",
    "이전 이미지다음 이미지",
    "가운데 정렬",
    "00:03",
    "영상제목입니다",
    "영상제목입니다",
    "대표",
    "AI 활용 설정",
    "동영상 설명을 입력하세요.",
    "주차는 근처에 하면 돼요.",
    "시험맛집 예시점",
    "서울특별시 예시구 예시로 1",
    "https://www.naver.com",
    "이미지 썸네일 삭제",
    "네이버",
    "네이버 메인에서 다양한 정보와 유용한 컨텐츠를 만나 보세요",
    "www.naver.com",
    "주소는 서울특별시 예시구 예시로 1이에요.",
    "10:00",
    "가게는 10시에 열어요.",
])


class EditorTextPaste(unittest.TestCase):
    """2026-11-27: 글쓰기 화면 복사에서만 나오는 잡음 줄. 단추 글자는 줄 전체가 같을 때 어디서나 빼고,
    동영상 제목·링크 카드 설명·지도 장소 이름과 주소는 글만 붙여 넣었을 때만 빼요(서식이 있으면 구조로 이미 빠져요)."""

    def test_editor_block_lines_are_not_counted_in_text_mode(self):
        d = engine.Draft(req(EDITOR_TEXT, input_mode="text", counts_source="user"))
        kept = ["오늘은 시험맛집에 다녀왔어요.", "주차는 근처에 하면 돼요.", "https://www.naver.com",
                "주소는 서울특별시 예시구 예시로 1이에요.", "10:00", "가게는 10시에 열어요."]
        self.assertEqual(d.chars, len(re.sub(r"\s", "", "".join(kept))))
        self.assertEqual(d.chars_with_spaces, len("".join(kept)))         # 줄바꿈은 안 세요 (2026-11-28)
        # 링크 카드 설명은 보기 화면 규칙(주소 줄 → 카드 글 → 도메인 줄)이 먼저 잡아서 보기 화면 줄로 세어요
        self.assertEqual(d.editor_lines + d.viewer_lines, len(EDITOR_TEXT.split("\n")) - len(kept))

    def test_only_button_lines_are_dropped_when_html_was_read(self):
        """서식으로 읽은 원고에는 블로거가 본문에 직접 쓴 장소 이름·주소 줄이 있을 수 있어서 그대로 세요."""
        text = "가게 소개예요.\n시험맛집 예시점\n서울특별시 예시구 예시로 1\n대표\n이전 이미지"
        d = engine.Draft(req(text))
        self.assertEqual(d.chars_with_spaces, len("가게 소개예요.시험맛집 예시점서울특별시 예시구 예시로 1"))

    def test_lone_time_line_without_video_buttons_stays(self):
        self.assertEqual(engine.editor_skip(["12:30", "만나기로 했어요."]), set())


MOBILE_BODY = [                    # 블로거가 쓴 본문 줄 (지어낸 글)
    "솔바람 찻집에 다녀왔어요. 창가 자리가 좋았어요.",
    "주차는 근처 공영주차장을 이용하면 돼요.",
    "메뉴판은 아래에서 볼 수 있어요.",
    "https://example.com/menu",
    "예약은 전화로 했어요.",
    "#솔바람찻집 #녹차맛집",
]
MOBILE = "\n".join([               # 모바일 보기 화면에서 글만 복사한 모양 (지어낸 글, 실제 모바일 화면의 블록 순서를 따름)
    "[서울 종로] 솔바람 찻집 녹차 후기", "", "프로필", "가나다", "2026. 11. 9. 21:40", "", " 이웃추가본문 기타 기능", "",
    "솔바람 찻집 종로점", "", "매일 11:00 - 21:30", "", "L.O 라스트오더", "", "근처 공영주차장 이용 시 1시간 무료", "", "50m", "",
    "© NAVER Corp.", "솔바람 찻집 종로점", "서울특별시 종로구 예시로 1", "", "예약", "방문자 사진 보기", "", "이 장소의 다른 글", "",
    MOBILE_BODY[0], "", "", "00:02", "솔바람 찻집", "재생", "4", "좋아요", "0", "", "솔바람 찻집", "",
    MOBILE_BODY[1], "", MOBILE_BODY[2], "",
    "솔바람 녹차 세트 - 솔바람상회", "솔바람 녹차 세트 12,000원 바로 사기 상품 설명 보기", "", "example.com", "",
    MOBILE_BODY[3], "", MOBILE_BODY[4], "", MOBILE_BODY[5], "", "",
    "#솔바람찻집", "#녹차맛집", "#종로카페", "+3",
])


class MobileViewerPaste(unittest.TestCase):
    """2026-11-27: 모바일 보기 화면에서 글만 복사한 모양. 머리("프로필"과 따로 오는 작성자·날짜 줄), 지도 블록,
    동영상 블록, 상품·링크 카드, "태그" 머리 줄 없는 태그 칸과 "+숫자"를 빼요. 블록 기준 줄 사이가 아니면 본문 줄은 남겨요."""

    def test_only_the_body_lines_are_counted(self):
        d = engine.Draft(req(MOBILE, input_mode="text", counts_source="user"))
        self.assertEqual(d.chars, len(re.sub(r"\s", "", "".join(MOBILE_BODY))))

    def test_title_and_post_count(self):
        self.assertEqual(engine.guess_title(MOBILE), "[서울 종로] 솔바람 찻집 녹차 후기")
        self.assertEqual(engine.count_posts(MOBILE), 1)
        self.assertEqual(engine.count_posts(MOBILE + "\n" + MOBILE), 2)

    def test_body_lines_like_block_words_stay_outside_the_blocks(self):
        """기준 줄이 없으면 빼지 않아요: 본문의 "예약", 시간 줄, "제목 - 사이트" 모양 줄, 맨 끝 태그 한 줄씩."""
        text = "\n".join(["가게 소개예요.", "예약", "10:00", "재방문 의사 - 있음", "#새태그", "#다른태그"])
        self.assertEqual(engine.viewer_skip(text.split("\n")), set())

    def test_trailing_tags_without_more_are_dropped_only_when_already_in_the_body(self):
        lines = ["본문이에요.", "#솔바람찻집 #녹차맛집", "", "#솔바람찻집", "#녹차맛집"]
        self.assertEqual(engine.viewer_skip(lines), {3, 4})

    def test_profile_word_in_the_body_is_not_a_header(self):
        text = "\n".join(["첫 문장이에요.", "둘째 문장이에요.", "셋째 문장이에요.", "넷째 문장이에요.", "다섯째 문장이에요.", "프로필",
                          "가나다", "2026. 1. 2."])
        self.assertIsNone(engine.guess_title(text))


class ViewerPaste(unittest.TestCase):
    """10단계: 보기 화면에서 딸려 온 줄은 세지 않고, 제목과 글 개수를 알아봐요."""

    def test_header_footer_card_and_buttons_are_not_counted(self):
        d = engine.Draft(req(VIEWER))
        # 본문에 직접 쓴 주소 줄과 해시태그 줄은 세요. 링크 카드 글, 영상 제목, 태그 목록, 머리·꼬리는 빼요
        body = "이 글은 업체로부터 제품을 제공받아 작성했어요.녹차를 매일 마셨어요.https://example.invalid/item녹차 향이 좋았어요.#녹차 #녹차추천"
        self.assertEqual(d.chars, len(re.sub(r"\s", "", body)))
        r = one("keyword_count", {"keywords": ["녹차"], "min": 1}, req(VIEWER))
        # 제목·[출처]·링크 카드·영상 제목·맨 아래 태그 목록은 빼요. 본문 글 2회 + 본문에 쓴 해시태그 2회 (2026-11-27부터)
        self.assertEqual(r["actual"], 4)
        self.assertIn("본문 2번 + 글 속 #태그 2번", r["note"])
        self.assertIn("블로그 화면에서 딸려 온 줄", one("length", {"min": 1, "count_spaces": False}, req(VIEWER))["note"])

    def test_spans_still_point_into_the_pasted_text(self):
        r = one("keyword_count", {"keywords": ["녹차"], "min": 1}, req(VIEWER))
        self.assertEqual([cut(VIEWER, s) for s in r["draft_spans"]], ["녹차"] * 4)

    def test_title_from_source_line_or_line_above_profile(self):
        self.assertEqual(engine.guess_title(VIEWER), "솔바람 녹차 한 달 마셔 본 후기 | 녹차추천")
        no_source = VIEWER[:VIEWER.index("[출처]")]
        self.assertEqual(engine.guess_title(no_source), "솔바람 녹차 한 달 마셔 본 후기 | 녹차추천")   # 카테고리 줄이 아니라 프로파일 바로 위
        self.assertIsNone(engine.guess_title("그냥 쓴 원고예요.\n둘째 줄"))

    def test_many_posts_are_detected(self):
        self.assertEqual(engine.count_posts(VIEWER), 1)
        self.assertEqual(engine.count_posts(VIEWER + "\n\n다음 글 제목\n프로파일\n가나다 ・ 2026. 1. 3. 09:00\n본문"), 2)
        self.assertEqual(engine.count_posts("에디터에서 복사한 원고"), 0)

    def test_ai_mark_line_is_warned_only_when_present(self):
        text = "AI 활용\n녹차를 마셨어요."
        out = run(cond("keyword_count", {"keywords": ["녹차"], "min": 1}), req(text))
        p = rule(out, "p7")                     # 가이드에 생성형 AI 금지 조건이 없으면 "참고"로만
        self.assertEqual((p["status"], p["label"]), ("hold", '참고: "AI 활용" 표시'))
        self.assertTrue(p["note"].startswith("참고:"))
        self.assertIn("확인이 필요해요", p["note"])
        self.assertEqual([cut(text, s) for s in p["draft_spans"]], ["AI 활용"])
        self.assertNotIn("p7", [x["rule_id"] for x in run([], req("녹차를 마셨어요."))["principles"]])
        self.assertEqual(engine.Draft(req(text)).chars, len("녹차를마셨어요."))      # 표시 줄은 글자 수에서 빼요
        self.assertNotIn("금지 문장이 없어요", p["note"])       # 금지 칸(ai_ban)이 없는 조건 목록에서는 없다고 말하지 않아요
        self.assertIn("가이드를 확인해 주세요", p["note"])

    def test_ai_mark_follows_the_ai_ban_field_only(self):
        """가이드가 생성형 AI를 막는지는 조건 목록의 ai_ban 칸으로만 알아요. 엔진은 항목 이름이나 인용을 훑지 않아요 (2026-12-03)."""
        text = "AI 활용\n녹차를 마셨어요."
        named = cond("outside_draft", {"what": "추가 안내사항 (생성형 AI 금지)"}, countable=False, cid="c2")       # 이름만 금지인 항목
        doc = {"version": "0.4", "conditions": [cond("keyword_count", {"keywords": ["녹차"], "min": 1}), named]}
        ban = {"banned": True, "quotes": [{"text": "생성형 AI 이용 불가", "start": 0, "end": 11}]}
        p = rule(engine.check({**doc, "ai_ban": ban}, req(text)), "p7")
        self.assertEqual((p["status"], p["label"]), ("hold", '"AI 활용" 표시'))
        self.assertIn("생성형 AI 사용을 금지해서 문제가 될 수 있어요", p["note"])
        self.assertEqual([cut(text, s) for s in p["draft_spans"]], ["AI 활용"])
        out = engine.check({**doc, "ai_ban": {"banned": False, "quotes": []}}, req(text))
        self.assertIn("가이드에는 생성형 AI 금지 문장이 없어요", rule(out, "p7")["note"])
        self.assertNotIn("AI 활용", out["results"][1]["note"])                       # 항목 결과에 붙이지 않아요
        self.assertEqual(engine.ai_ban({**doc, "ai_ban": ban}), ban)
        for not_banned in (doc, {**doc, "ai_ban": {"banned": False, "quotes": []}}, {**doc, "ai_ban": "금지"}, None):
            self.assertIsNone(engine.ai_ban(not_banned))
        source = (ROOT / "packages/checker" / "engine.py").read_text(encoding="utf-8")
        self.assertNotIn("AI_BAN = re.compile", source)                               # 판단하는 무늬는 packages/extractor/extract.py 한 곳에만 있어요

    def test_partners_disclosure_only_at_the_end_is_not_top(self):
        text = "첫 문단이에요.\n\n둘째 문단이에요.\n\n이 글은 쿠팡 파트너스 활동의 하나로 수수료를 제공받아요."
        p = rule(run([], req(text, title="후기")), "p1")
        self.assertEqual(p["status"], "missing")
        self.assertIn("뒤쪽", p["note"])
        top = rule(run([], req("이 포스팅은 쿠팡 파트너스 활동의 일환이에요.\n\n본문", title="후기")), "p1")
        self.assertEqual(top["status"], "kept")


class RealCaseRules(unittest.TestCase):
    """10단계: 합계로 세는 키워드, 동영상을 포함한 사진 수, 사진 상한."""

    def test_sum_of_chosen_keywords(self):
        text = "가나 가나 다라 다라 다라"
        r = one("keyword_count", {"keywords": ["가나", "다라", "마바"], "min": 5, "pick": "sum"}, req(text))
        self.assertEqual((r["status"], r["actual"]), ("kept", 5))
        self.assertIn("합계 5번", r["note"])
        short = one("keyword_count", {"keywords": ["가나", "다라"], "min": 6, "pick": "sum"}, req(text))
        self.assertEqual((short["status"], short["actual"]), ("missing", 5))
        self.assertIn("1번 더", short["note"])
        anyone = one("keyword_count", {"keywords": ["가나", "다라"], "min": 5, "pick": "any"}, req(text))
        self.assertEqual(anyone["status"], "missing")          # 하나만 세면 3회라서 빠짐 (합계와 다름)

    def test_photo_count_can_include_videos(self):
        r = one("photo_count", {"min": 15, "include_video": True}, req("본문", photo_count=13, video_count=2))
        self.assertEqual((r["status"], r["actual"]), ("kept", 15))
        self.assertIn("동영상 2개를 함께 셌어요", r["note"])
        r = one("photo_count", {"min": 15, "include_video": True}, req("본문", photo_count=13, video_count=None))
        self.assertEqual(r["status"], "hold")

    def test_gif_count_condition_is_held_and_photos_include_gifs(self):
        """움짤 개수 조건("gif": true)은 0.4 형식에 움짤 수 칸이 없어서 판단 보류. 사진 수 조건은 GIF를 1장으로 센 값 그대로 (2026-11-29)."""
        gif = one("photo_count", {"min": 2, "gif": True}, req("본문", photo_count=17))
        self.assertEqual((gif["status"], gif["actual"], gif["unit"]), ("hold", None, "개"))
        self.assertIn("움짤 수를 직접 확인", gif["note"])
        self.assertEqual(one("photo_count", {"min": 15}, req("본문", photo_count=17))["status"], "kept")

    def test_photo_count_maximum(self):
        over = one("photo_count", {"min": 15, "max": 20}, req("본문", photo_count=22))
        self.assertEqual((over["status"], over["actual"]), ("missing", 22))
        self.assertIn("가이드 20장 이하", over["note"])
        ok = one("photo_count", {"min": 15, "max": 20}, req("본문", photo_count=18))
        self.assertEqual(ok["status"], "kept")
        self.assertIn("20장 이하", ok["note"])


class NewCountingRules(unittest.TestCase):
    """2026-11-27 기준 바꾸기: 가이드라인 칸 형식 키워드, 자율 키워드, 제목 두 해석, 사진 설명, 공백 기준 (경계 사례)."""

    GANGNAM = {"keywords": ["솔바람찻집", "성수카페"], "min": 3, "pick": "any", "scope": "body"}

    def test_gangnam_keyword_two_times_is_missing_and_three_times_is_kept(self):
        two = one("keyword_count", self.GANGNAM, req("솔바람찻집 솔바람찻집 성수카페"))
        self.assertEqual((two["status"], two["actual"]), ("missing", 2))
        self.assertIn('키워드별: "솔바람찻집" 2번, "성수카페" 1번', two["note"])
        three = one("keyword_count", self.GANGNAM, req("솔바람찻집 솔바람찻집 솔바람찻집 성수카페"))
        self.assertEqual((three["status"], three["actual"]), ("kept", 3))
        self.assertIn('"솔바람찻집" 3번(충분), "성수카페" 1번', three["note"])     # 3회 이상인 것을 표시해요

    def test_free_keyword_empty_is_hold_and_filled_is_counted(self):
        free = {"keywords": [], "min": 3, "pick": "each", "scope": "body", "free": True}
        empty = one("keyword_count", free, req("성수 디저트 이야기"))
        self.assertEqual((empty["status"], empty["note"]), ("hold", "자율 키워드를 적어 주시면 함께 셀게요"))
        filled = dict(free, keywords=["말차라떼"])
        self.assertEqual(one("keyword_count", filled, req("말차라떼 말차라떼"))["status"], "missing")
        self.assertEqual(one("keyword_count", filled, req("말차라떼 말차라떼 말차라떼"))["status"], "kept")
        # 비어 있는 자율 키워드는 p3(과다 반복)에서도 건너뛰어요. 볼 키워드가 없으니 p3이 빠져요 (2026-12-08)
        out = run(cond("keyword_count", free), req("성수 디저트"))
        self.assertNotIn("p3", [p["rule_id"] for p in out["principles"]])

    def test_title_with_three_keywords_needs_all_and_four_shows_both_readings(self):
        three = {"keywords": ["가나", "다라", "마바"], "pick": "each"}
        self.assertEqual(one("title_keyword", three, req("본문", title="가나 다라 이야기"))["status"], "missing")
        self.assertEqual(one("title_keyword", three, req("본문", title="가나 다라 마바 이야기"))["status"], "kept")
        four = {"keywords": ["가나", "다라", "마바", "사아"], "pick": "both"}
        some = one("title_keyword", four, req("본문", title="가나 이야기"))
        self.assertEqual(some["status"], "hold")
        self.assertIn("전부 넣는 뜻이면 고칠 것, 하나 이상이면 잘 지킴", some["note"])
        self.assertIn("가이드를 확인해 주세요", some["note"])
        self.assertEqual(one("title_keyword", four, req("본문", title="가나 다라 마바 사아"))["status"], "kept")
        self.assertEqual(one("title_keyword", four, req("본문", title="다른 제목"))["status"], "missing")

    def test_body_keywords_without_wording_show_both_readings(self):
        both = {"keywords": ["가나", "다라"], "min": 2, "pick": "both", "scope": "body"}
        r = one("keyword_count", both, req("가나 가나 다라"))
        self.assertEqual(r["status"], "hold")
        self.assertIn("키워드마다 2번이면 고칠 것, 하나만 2번이면 잘 지킴", r["note"])
        self.assertIn("가이드를 확인해 주세요", r["note"])
        self.assertEqual(one("keyword_count", both, req("가나 가나 다라 다라"))["status"], "kept")
        self.assertEqual(one("keyword_count", both, req("가나 다라"))["status"], "missing")

    def test_caption_lines_are_always_counted(self):
        text = "본문 글이에요\n[사진]\n사진 설명\n끝 문단"
        at = text.index("사진 설명")
        request = req(text, captions=[{"start": at, "end": at + len("사진 설명")}])
        with_caption = one("length", {"min": 1, "count_spaces": False}, request)
        self.assertEqual(with_caption["actual"], len("본문글이에요사진설명끝문단"))
        self.assertIn("사진 설명 1줄은 셌어요", with_caption["note"])
        # 옛 화면이 보내던 count_captions=false는 받기만 하고 쓰지 않아요
        self.assertEqual(one("length", {"min": 1, "count_spaces": False}, dict(request, count_captions=False))["actual"],
                         len("본문글이에요사진설명끝문단"))
        self.assertFalse(hasattr(engine, "COUNT_CAPTIONS"))
        # 사진 설명 안의 키워드는 그대로 찾아요
        self.assertEqual(one("keyword_count", {"keywords": ["설명"], "min": 1}, request)["actual"], 1)

    def test_space_rule_follows_the_guide_and_defaults_to_with_spaces(self):
        text = "가나 다라\n마바"
        silent = one("length", {"min": 1, "count_spaces": None}, req(text))
        self.assertEqual(silent["actual"], len("가나 다라마바"))                    # 줄바꿈은 안 세요 (2026-11-28)
        self.assertIn("띄어쓰기 포함 7자, 띄어쓰기 빼고 6자예요(줄바꿈은 세지 않아요)", silent["note"])
        self.assertEqual(one("length", {"min": 1, "count_spaces": False}, req(text))["actual"], 6)
        self.assertEqual(one("length", {"min": 1, "count_spaces": True}, req(text))["actual"], 7)

    def test_text_only_count_says_so(self):
        text_req = req("글만 붙여 넣었어요", input_mode="text", counts_source="user")
        self.assertIn("글자만 붙여 넣어서", one("length", {"min": 1, "count_spaces": None}, text_req)["note"])
        self.assertNotIn("글자만 붙여 넣어서", one("length", {"min": 1, "count_spaces": None}, req("서식에서 읽었어요"))["note"])


# apps/web-legacy/selftest.js의 SE_HTML(스마트에디터 서식)과 같은 글을 보기 화면에서 글자로 복사한 모양 (지어낸 글)
SE_TEXT_PASTE = "\n".join([
    "일상 기록", "솔바람 녹차 후기", "", "프로파일", " 가나다 ・ 2026. 1. 2. 10:00",
    "솔바람 녹차를 한 달 마셨어요.", "아침에 우린 녹차", "https://example.invalid/item", "",
    "솔바람 녹차 30포", "녹차 전문", "", "example.invalid", "Previous imageNext image",
    "향이 좋았어요.", "#녹차 #아침차", "태그", "#녹차", "#태그칸만",
])


class HtmlTextParity(unittest.TestCase):
    def test_text_paste_counts_like_the_smart_editor_html(self):
        """글만 붙여 넣어도 서식으로 센 값(apps/web-legacy/selftest.js: 공백 포함 70, 공백 제외 62)과 같게 나와요 (줄바꿈은 안 세요)."""
        d = engine.Draft(req(SE_TEXT_PASTE, input_mode="text", counts_source="user"))
        self.assertEqual((d.chars_with_spaces, d.chars), (70, 62))


# 지역 키워드("부산맛집")에 맞춰 지어낸 원고. 정확히 쓴 곳 1번, 띄어 쓴 곳("부산 맛집") 1번, 해시태그 1번.
TIP_BODY = "\n".join([
    "업체로부터 식사를 제공받아 작성한 글입니다.", "",
    "주말에 부산 여행을 갔다가 돌솥집에 다녀왔어요. 친구가 알려 준 곳이에요.", "", "[사진]", "",
    "부산맛집 답게 줄이 길었어요. 그래도 금방 들어갔어요.", "",
    "메뉴는 돌솥밥 하나예요. 반찬이 깔끔하고 양이 넉넉했어요. 숭늉까지 먹으면 든든해요.", "",
    "부산 맛집을 찾는 분이라면 한 번 가 볼 만해요.", "",
    "주차는 가게 앞에 세 대까지 돼요. 다음에 부모님과 또 가려고요. 추천해요.", "", "#부산맛집 #돌솥밥"])
TIP_REQ = req(TIP_BODY, title="부산 맛집 돌솥집 후기", input_mode="text", counts_source="user")
TIP_CONDS = [cond("title_keyword", {"keywords": ["부산맛집"], "pick": "any"}, cid="c1"),
             cond("keyword_count", {"keywords": ["부산맛집"], "min": 5, "pick": "any", "scope": "body"}, cid="c2")]


class Tips(unittest.TestCase):
    """2026-11-28 "도움이 될 팁": 판정이 아니에요. 지킴·빠짐과 요약 개수를 바꾸지 않아요. 지어낸 예시만 써요."""

    @classmethod
    def setUpClass(cls):
        cls.out = run(TIP_CONDS, TIP_REQ)
        cls.tips = no_pick(cls.out["tips"])          # 제목 추천 틀은 빼고 봐요

    def kind(self, kind: str, out=None) -> list[dict]:
        return [t for t in (self.tips if out is None else out["tips"]) if t["kind"] == kind]

    def test_tips_never_change_verdicts_or_counts(self):
        """팁을 만들든 안 만들든 results, principles, summary가 같아요 (지어낸 예시 전부)."""
        from unittest import mock
        samples = [(load("conditions.example.json"), load("check-request.example.json")),
                   (load("conditions.example-2.json"), GOOD2),
                   (load("conditions.example-3.json"),
                    json.loads((ROOT / "samples" / "draft-04.request.json").read_text(encoding="utf-8"))),
                   ({"version": "0.4", "conditions": TIP_CONDS}, TIP_REQ)]
        made = 0
        for conditions, request in samples:
            with_tips = engine.check(conditions, request)
            with mock.patch.object(engine, "tips", return_value=[]):
                without = engine.check(conditions, request)
            made += len(with_tips["tips"])
            for key in ("summary", "results", "principles"):
                self.assertEqual(with_tips[key], without[key], key)
        self.assertGreater(made, 0)
        self.assertEqual(self.out["summary"], {"kept": 0, "missing": 2, "hold": 0})      # 팁 3개가 있어도 빠짐은 조건 2개 그대로
        self.assertEqual(len(self.tips), 3)
        for tip in self.tips:
            self.assertNotIn("status", tip)

    def test_spacing_tip_marks_the_spaced_form_in_title_and_body(self):
        title, body = self.kind("keyword_spacing")
        self.assertEqual((title["condition_id"], title["draft_spans"]), ("c1", [{"start": 0, "end": 5, "field": "title"}]))
        self.assertEqual([cut(TIP_BODY, s) for s in body["draft_spans"]], ["부산 맛집"])
        self.assertIn("붙여 써야 키워드로 세져요", body["note"])
        self.assertEqual(body["templates"], [])

    def test_place_tip_only_when_short_and_points_at_fitting_paragraphs(self):
        (place,) = self.kind("keyword_place")
        self.assertEqual([cut(TIP_BODY, s) for s in place["draft_spans"]],
                         ["주말에 부산 여행을 갔다가 돌솥집에 다녀왔어요.", "다음에 부모님과 또 가려고요. 추천해요."])
        self.assertIn("3번 더 넣을 때", place["note"])
        self.assertIn("우리 기준", place["note"])
        enough = [dict(TIP_CONDS[1], params=dict(TIP_CONDS[1]["params"], min=1))]
        self.assertEqual(no_pick(run(enough, TIP_REQ)["tips"]), [])                     # 기준을 채웠으면 팁이 없어요

    def test_frames_are_short_fragments_with_a_blank(self):
        """틀은 문장이 아니에요: 빈칸(○○)이 있고, 문장 끝(다/요/마침표)이 없고, 짧아요."""
        (place,) = self.kind("keyword_place")
        self.assertEqual(place["templates"], ["○○ 찾다가 알게 된 부산맛집", "부산맛집으로 유명한 ○○", "○○하기 좋은 부산맛집"])
        for frames in (phrases.TIP_FRAMES_REGION, phrases.TIP_FRAMES_GENERAL):
            self.assertIn(len(frames), (2, 3))
            for f in frames:
                self.assertIn("○○", f)
                self.assertIn("{k}", f)
                self.assertLessEqual(len(f), 25)
                self.assertNotRegex(f, r"[.!?]|[다요]$")
        self.assertEqual((engine.josa("제주도", "ro"), engine.josa("서울", "ro"), engine.josa("수분크림", "eul"),
                          engine.josa("녹차", "eul"), engine.josa("cafe", "eul")), ("로", "로", "을", "를", "을(를)"))
        self.assertEqual((engine.region_of("부산맛집"), engine.region_of("솔밭동 카페"), engine.region_of("수분크림")),
                         ("부산", "솔밭동", None))
        cream = run(cond("keyword_count", {"keywords": ["수분크림"], "min": 2}), req("겨울이라 하나 찾다가 골랐어요. 가볍게 잘 발려요."))
        self.assertEqual(self.kind("keyword_place", cream)[0]["templates"][1], "수분크림을 고른 이유는 ○○")

    def test_following_the_place_tip_does_not_trip_keyword_repeat(self):
        """추천한 자리마다 키워드를 넣어도 p3 "이어진 두 문장"에 걸리지 않아요. 키워드가 이미 있는 문단은 추천하지 않아요."""
        (place,) = self.kind("keyword_place")
        text = TIP_BODY
        for s in sorted(place["draft_spans"], key=lambda s: -s["start"]):
            self.assertNotIn("부산맛집", cut(TIP_BODY, s))
            self.assertNotIn("부산 맛집", cut(TIP_BODY, s))
            text = text[:s["start"]] + "부산맛집 " + text[s["start"]:]
        text = text.replace("부산 맛집", "부산맛집")                                   # 띄어쓰기 팁도 따랐을 때
        after = run(TIP_CONDS[1], dict(TIP_REQ, draft_text=text))
        self.assertEqual(rule(run(TIP_CONDS[1], TIP_REQ), "p3")["status"], "kept")
        self.assertEqual(rule(after, "p3")["status"], "kept")
        self.assertEqual(after["results"][0]["actual"], 5)                              # 1 + 띄어 쓴 1 + 넣은 2 + 해시태그 1

    def test_no_place_tip_when_fixing_the_spacing_is_enough(self):
        text = "솔밭동 카페에 다녀왔어요.\n\n다음에 또 가려고요. 솔밭동카페 추천해요."
        out = run(cond("keyword_count", {"keywords": ["솔밭동 카페"], "min": 2}), req(text))
        self.assertEqual([t["kind"] for t in no_pick(out["tips"])], ["keyword_spacing"])
        self.assertIn("가이드와 똑같이 써야 키워드로 세져요", out["tips"][0]["note"])     # 띄어 쓰는 키워드를 붙여 쓴 반대 경우
        self.assertEqual(cut(text, out["tips"][0]["draft_spans"][0]), "솔밭동카페")

    def test_spaced_form_must_start_a_word(self):
        out = run(cond("keyword_count", {"keywords": ["강남맛집"], "min": 1}), req("한강 남 맛집 지도를 봤어요."))
        self.assertEqual(self.kind("keyword_spacing", out), [])

    def test_no_tips_when_the_verdict_is_hold_or_kept(self):
        untitled = dict(TIP_REQ, title=None)
        for conds, request in (
                (cond("keyword_count", {"keywords": [], "min": 3, "free": True}), TIP_REQ),              # 자율 키워드가 비어 있음
                (cond("keyword_count", {"keywords": ["부산맛집"], "min": None}), TIP_REQ),               # 기준 숫자가 없음
                (TIP_CONDS[0], untitled),                                                                # 제목을 모름
                (cond("keyword_count", {"keywords": ["부산맛집"], "min": 5, "scope": "title_and_body"}), untitled),
                (cond("keyword_count", {"keywords": ["부산맛집", "돌솥집"], "min": 1, "pick": "both"}),
                 req("부산맛집에 다녀왔어요. 부산 맛집이에요.")),                                         # 두 해석이 갈림
                (cond("judgment", {"question": "부산맛집 느낌"}, countable=False), TIP_REQ)):
            out = run(conds, request)
            self.assertNotEqual(out["results"][0]["status"], "missing")
            self.assertEqual(no_pick(out["tips"]), [])

    def test_which_keywords_get_a_place_tip(self):
        text = "솔밭동에 다녀왔어요.\n\n메뉴가 많아요. 분위기도 좋아요.\n\n다음에 또 가려고요. 추천해요."
        labels = lambda p: [t["label"] for t in self.kind("keyword_place", run(cond("keyword_count", p), req(text)))]
        four = ["가맛집", "나맛집", "다맛집", "라맛집"]
        self.assertEqual(len(labels({"keywords": four, "min": 1, "pick": "each"})), engine.TIP_KEYWORDS)   # 모자란 키워드마다, 3개까지
        self.assertEqual(labels({"keywords": four, "min": 1, "pick": "any"}), ['넣을 자리 추천: "가맛집"'])
        self.assertEqual(labels({"keywords": ["가맛집", "메뉴"], "min": 3, "pick": "any"}), ['넣을 자리 추천: "메뉴"'])   # 기준에 가까운 것
        self.assertEqual(labels({"keywords": ["가맛집", "메뉴"], "min": 3, "pick": "sum"}), ['넣을 자리 추천: "메뉴"'])
        self.assertEqual(labels({"keywords": four, "min": 1, "pick": "any", "scope": "title"}), [])       # 제목 조건은 자리 추천 없음

    def test_tips_stay_small_and_quick_at_the_server_limits(self):
        """서버 한도(원고 60,000자, 조건 80개, 키워드 400개)에서도 팁은 TIP_MAX개까지이고 금방 끝나요.
        (정규식으로 찾던 처음 판은 이 입력에서 15~48초가 걸렸어요. 글자 찾기로 바꾸고 상한을 뒀어요.)"""
        import time
        many = ("메뉴가 많아요. 다음에 또 가려고요.\n\n" * 3000)[:60000]
        spaced = (("부산 맛집 " * 10 + "다녀왔어요. 추천해요.\n\n") * 900)[:60000]
        near = ("가" * 199 + "나") * 300
        for text, conds in (
                (many, [cond("keyword_count", {"keywords": [f"가맛집{i}_{j}" for j in range(5)], "min": 5, "pick": "each"},
                             cid=f"c{i}") for i in range(80)]),
                (spaced, [cond("keyword_count", {"keywords": ["부산맛집"] + [f"부산맛집{j}" for j in range(49)], "min": 5000})]),
                (near, [cond("keyword_count", {"keywords": ["가" * 199 + chr(0xB098 + i * 50 + j) for j in range(50)], "min": 5,
                                               "pick": "each"}, cid=f"c{i}") for i in range(8)])):
            d = engine.Draft(req(text, title="제목"))
            results = [engine.judge(c, d) for c in conds]
            started = time.perf_counter()
            out = engine.tips(conds, results, d)
            self.assertLess(time.perf_counter() - started, 1.0)
            self.assertTrue(0 < len(out) <= engine.TIP_MAX)
            self.assertTrue(all(len(t["draft_spans"]) <= engine.MAX_SPANS for t in out))
        # 띄어 쓴 곳이 아주 많으면 개수는 전부 센 값으로 적고, 위치는 상한까지만 줘요
        note = run(cond("keyword_count", {"keywords": ["부산맛집"], "min": 5000}), req(spaced))["tips"][0]["note"]
        self.assertIn(f'{spaced.count("부산 맛집")}곳 있어요', note)
        self.assertIn(f"(위치는 앞에서부터 {engine.MAX_SPANS}곳만 표시해요)", note)

    def test_positions_point_at_the_draft_as_received(self):
        """자모가 나뉜 한글(NFD)로 와도 팁의 위치는 받은 원고 그대로의 위치예요."""
        import unicodedata
        nfd = unicodedata.normalize("NFD", TIP_BODY)
        out = run(TIP_CONDS[1], dict(TIP_REQ, draft_text=nfd))
        got = [unicodedata.normalize("NFC", cut(nfd, s)) for t in out["tips"] for s in t["draft_spans"]]
        want = [cut(TIP_BODY, s) for t in run(TIP_CONDS[1], TIP_REQ)["tips"] for s in t["draft_spans"]]
        self.assertEqual(got, want)
        self.assertEqual(len(want), 3)

    def test_contract_example_and_schema(self):
        self.assertEqual(engine.check(load("conditions.example.json"), load("check-request.example.json"))["tips"],
                         load("check-result.example.json")["tips"])
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema가 없어요 (pip install jsonschema)")
        validator = Draft202012Validator(load("check-result.schema.json"))
        self.assertEqual([e.message for e in validator.iter_errors(self.out)], [])
        self.assertEqual([e.message for e in validator.iter_errors({k: v for k, v in self.out.items() if k != "tips"})], [])


class GangnamTagScope(unittest.TestCase):
    """2026-11-28 태그 칸까지 세는 키워드: 제목 + 본문(해시태그 포함) + 아래 태그 칸, 정확히 같은 낱말만 (뒤 조사 하나는 허용).
    다른 업체(scope body 등)는 그대로예요. 지도 strict false는 위치가 다르면 판단 보류. 모두 지어낸 글이에요."""
    K = "솔바람찻집"
    TEXT = "솔바람찻집에서 차를 마셨어요. 솔바람찻집집은 다른 가게예요. 큰솔바람찻집도 아니에요.\n\n#솔바람찻집"
    TAGS = ["#솔바람찻집", "#솔바람찻집추천"]

    def gn(self, request, need=3, pick="any", keywords=None):
        return one("keyword_count", {"keywords": keywords or [self.K], "min": need, "pick": pick, "scope": "title_body_tags"},
                   request)

    def test_title_body_and_tag_area_exact_words(self):
        r = self.gn(req(self.TEXT, title="솔바람찻집 후기", tag_area=self.TAGS))
        # 제목 1, 본문 2("솔바람찻집에서", "#솔바람찻집"), 태그 칸 1("#솔바람찻집추천"은 다른 낱말)
        # 본문 #태그와 태그 칸에 같은 태그가 있어도 따로 세요 (이 형식의 기준. 검수를 통과한 실제 글의 정답과 같아요, 2026-12-01 다시 확인)
        self.assertEqual((r["status"], r["actual"]), ("kept", 4))
        self.assertIn("제목 1 + 본문 2 + 태그 칸 1", r["note"])
        self.assertNotIn("다시 세지", r["note"])
        body = [cut(self.TEXT, s) for s in r["draft_spans"] if s.get("field") != "title"]
        self.assertEqual(body, [self.K, self.K])

    def test_other_platforms_count_as_before(self):
        # scope body: 포함 세기 그대로, 태그 칸은 세지 않아요
        r = one("keyword_count", {"keywords": [self.K], "min": 3, "scope": "body"},
                req(self.TEXT, title="솔바람찻집 후기", tag_area=self.TAGS * 5))
        self.assertEqual(r["actual"], 4)
        self.assertNotIn("태그 칸", r["note"])

    def test_particles(self):
        for text, n in (("솔바람찻집은 좋아요", 1), ("솔바람찻집으로 가요", 1), ("솔바람찻집, 또 가요", 1),
                        ("솔바람찻집은요 좋아요", 0), ("솔바람찻집에서도 좋아요", 0), ("새솔바람찻집 좋아요", 0)):
            self.assertEqual(self.gn(req(text, title="제목"), need=1)["actual"], n, text)

    def test_text_paste_reads_tag_area_and_folded_tags(self):
        text = "글 처음이에요 솔바람찻집 좋아요.\n\n#솔바람찻집\n#다른태그\n+3"
        r = self.gn(req(text, input_mode="text", counts_source="user", title="솔바람찻집 후기"))
        self.assertEqual((r["status"], r["actual"]), ("kept", 3))
        self.assertIn("제목 1 + 본문 1 + 태그 칸 1", r["note"])
        r = self.gn(req(text, input_mode="text", counts_source="user", title="솔바람찻집 후기"), need=5)
        self.assertEqual(r["status"], "hold")                       # 모자라지만 접힌 태그 3개를 못 셌어요
        self.assertIn("접힌 태그 3개", r["note"])
        r = self.gn(req(text.replace("\n+3", ""), input_mode="text", counts_source="user", title="솔바람찻집 후기",
                        tag_area=["#다른태그"]), need=5)
        self.assertEqual(r["status"], "missing")                    # 태그 칸을 알고 접힌 태그가 없으면 빠짐

    def test_each_free_keyword_and_title_unknown(self):
        r = self.gn(req("다른태그 글.", title=None, tag_area=["#솔바람찻집"]), need=3, pick="each")
        self.assertEqual((r["status"], r["actual"]), ("hold", 1))  # 제목을 몰라서 판단 보류
        r = self.gn(req("솔바람찻집 글. 솔바람찻집이 좋아요.", title="솔바람찻집", tag_area=["#솔바람찻집"]),
                    pick="each", keywords=[self.K, "달빛차"])
        self.assertEqual(r["status"], "missing")
        self.assertIn("기준보다 적은 키워드", r["note"])
        self.assertIn('"달빛차" 0회', r["note"])

    def test_tips_still_work_for_missing(self):
        out = run(cond("keyword_count", {"keywords": [self.K], "min": 9, "pick": "any", "scope": "title_body_tags"}),
                  req(self.TEXT, title="솔바람찻집 후기", tag_area=self.TAGS))
        self.assertEqual(out["results"][0]["status"], "missing")
        self.assertIsInstance(out.get("tips", []), list)

    def test_map_strict_false_holds_instead_of_missing(self):
        text = "가나다라마바사아자차\n[지도]\n그 뒤의 글이에요"
        request = req(text, has_map=True, media=[{"kind": "map", "start": text.index("[지도]")}])
        self.assertEqual(one("map", {"position": "bottom"}, request)["status"], "missing")
        r = one("map", {"position": "bottom", "strict": False}, request)
        self.assertEqual(r["status"], "hold")
        self.assertIn("확인해 주세요", r["note"])

    def test_no_tag_area_asks_for_tags(self):
        # 글쓰기 화면 복사: 태그 칸이 따라오지 않아요 → 모자라면 빠짐 대신 판단 보류 + 태그를 적어 달라고 해요
        text = "솔바람찻집에서 차를 마셨어요."
        r = self.gn(req(text, title="솔바람찻집 후기"))
        self.assertEqual((r["status"], r["actual"]), ("hold", 2))
        self.assertIn(engine.TAG_AREA_ASK, r["note"])
        r = self.gn(req(text, title="솔바람찻집 후기", tag_area=["#솔바람찻집", "#다른태그"]))     # 블로거가 적은 태그
        self.assertEqual((r["status"], r["actual"]), ("kept", 3))
        self.assertIn("제목 1 + 본문 1 + 태그 칸 1", r["note"])
        r = self.gn(req(text + " 솔바람찻집이 좋아요.", title="솔바람찻집 후기"))                  # 이미 기준을 넘으면 묻지 않아요
        self.assertEqual(r["status"], "kept")
        self.assertNotIn(engine.TAG_AREA_ASK, r["note"])


class CopiedGuide(unittest.TestCase):
    """원칙 점검 p8: 가이드 문장을 그대로 옮긴 곳 (2026-12-01). 점검 요청에 가이드 글(guide_text)이 있을 때만 나와요. 모두 지어낸 글이에요."""
    INTRO = "달빛정원은 매일 아침 직접 구운 빵과 제철 과일로 브런치를 준비합니다."          # 띄어쓰기 빼고 31자
    GUIDE = ("달빛정원 브런치 체험단 안내\n\n소개: " + INTRO + "\n"
             "- 아래 문구를 꼭 넣어 주세요: 본 포스팅은 달빛정원으로부터 식사를 제공받아 솔직하게 작성했습니다\n"
             "- 예약은 https://example.invalid/moonlight-garden/brunch-reservation 에서 할 수 있어요\n"
             "- 태그: #달빛정원브런치 #성수동브런치맛집 #주말브런치추천\n")

    def p8(self, body, conds=(), guide=None, **more):
        request = req(body, **more)
        request["guide_text"] = self.GUIDE if guide is None else guide
        out = engine.check({"version": "0.4", "conditions": list(conds)}, request)
        return next(p for p in out["principles"] if p["rule_id"] == "p8"), request

    def test_only_when_the_guide_text_is_sent(self):
        """가이드 글을 보내지 않으면 결과가 지금과 같아요 (p8이 없어요)."""
        for conditions, request in ((load("conditions.example.json"), load("check-request.example.json")),
                                    (load("conditions.example-2.json"), GOOD2)):
            plain = engine.check(conditions, request)
            self.assertNotIn("p8", [p["rule_id"] for p in plain["principles"]])
            for empty in ("", "   \n"):
                self.assertEqual(engine.check(conditions, dict(request, guide_text=empty)), plain)
            sent = engine.check(conditions, dict(request, guide_text="이 글과는 겹치는 문장이 없는 지어낸 가이드예요."))
            self.assertEqual([p["rule_id"] for p in sent["principles"]], [p["rule_id"] for p in plain["principles"]] + ["p8"])
            self.assertEqual((sent["results"], sent["summary"], sent["tips"]), (plain["results"], plain["summary"], plain["tips"]))

    def test_copied_sentence_is_found_with_its_place(self):
        body = "주말 아침에 다녀왔어요.\n\n" + self.INTRO + "\n\n저는 프렌치토스트를 먹었어요."
        got, request = self.p8(body)
        self.assertEqual(got["status"], "hold")                                  # 고칠 것이 아니라 직접 볼 것
        self.assertEqual([cut(request["draft_text"], s) for s in got["draft_spans"]], [self.INTRO])
        # 설명은 공식 방향과 우리 숫자를 나눠 적어요 (2026-12-01)
        self.assertEqual(got["note"], "가이드와 똑같은 구절이 1곳 있어요. 내 말로 바꿔 쓸지 직접 확인해 주세요. "
                                      "네이버는 업체가 전달한 원고를 올리지 말라고 안내해요. 띄어쓰기를 빼고 20자 넘게 같으면 알려요. "
                                      "이 숫자는 우리 기준이에요. 가이드가 넣으라고 한 문구와 키워드는 뺐어요")
        self.assertIn("우리 기준", got["basis"])
        self.assertEqual(got["basis"], "네이버 검색 공식블로그(2020-10-14) \"업체가 전달한 원고를 올리지 않습니다.\" "
                                       "몇 자부터 알릴지는 우리 기준이에요(공식 숫자 없음)")
        self.assertNotIn("…", got["basis"])                                      # 줄여 옮긴 인용은 근거로 쓰지 않아요

    def test_spacing_and_line_breaks_do_not_hide_a_copy(self):
        body = "달빛정원은 매일아침 직접 구운 빵과\n제철 과일로 브런치를  준비합니다. 그래서 가 봤어요."
        got, request = self.p8(body)
        self.assertEqual((got["status"], len(got["draft_spans"])), ("hold", 1))
        s = got["draft_spans"][0]
        self.assertEqual((s["start"], cut(request["draft_text"], s)[-6:]), (0, "준비합니다."))

    def test_twenty_characters_is_not_enough_and_twenty_one_is(self):
        same = "가나다라마바사아자차카타파하거너더러머버서"                               # 21자
        guide = f"안내: {same} 끝"
        self.assertEqual(self.p8("어제 " + same[:20] + " 그리고 갔어요", guide=guide)[0]["status"], "kept")
        got, request = self.p8("어제 " + same + " 그리고 갔어요", guide=guide)
        self.assertEqual((got["status"], [cut(request["draft_text"], s) for s in got["draft_spans"]]), ("hold", [same]))
        kept = self.p8("가이드와 겹치지 않는 제 경험만 적은 글이에요. 창가 자리가 넓어서 좋았어요.")[0]
        self.assertEqual((kept["status"], kept["draft_spans"]), ("kept", []))
        self.assertTrue(kept["note"].startswith("가이드와 똑같은 긴 구절이 없어요"))

    def test_what_the_guide_told_to_put_in_is_not_counted(self):
        phrase = "본 포스팅은 달빛정원으로부터 식사를 제공받아 솔직하게 작성했습니다"
        url = "https://example.invalid/moonlight-garden/brunch-reservation"
        tags = ["#달빛정원브런치", "#성수동브런치맛집", "#주말브런치추천"]
        conds = [cond("required_phrase", {"phrase": phrase, "scope": "body"}, cid="c1"),
                 cond("hashtag", {"tags": tags, "pick": "each"}, cid="c2"),
                 cond("keyword_count", {"keywords": ["달빛정원"], "min": 1, "pick": "any", "scope": "body"}, cid="c3")]
        body = phrase + "\n\n제 경험을 적어요. 예약은 여기서 했어요. " + url + "\n\n" + " ".join(tags)
        self.assertEqual(self.p8(body, conds)[0]["status"], "kept")               # 꼭 넣을 문구, 주소, 태그만 옮긴 글
        self.assertEqual(self.p8(body)[0]["status"], "hold")                      # 가이드가 넣으라고 한 것인지 모르면(항목이 없으면) 알려요
        # 협찬 문구로 뽑힌 것도 같아요
        self.assertEqual(self.p8(phrase + "\n\n제 경험만 적었어요.", [cond("disclosure", {"phrase": phrase, "position": "top"})])[0]["status"], "kept")
        # 키워드가 든 문장을 통째로 옮긴 곳은 세요 (키워드 글자 수만 덜어요)
        got, request = self.p8("다녀왔어요.\n\n" + self.INTRO, conds)
        self.assertEqual((got["status"], [cut(request["draft_text"], s) for s in got["draft_spans"]]), ("hold", [self.INTRO]))
        # 꼭 넣을 문구에 가이드 문장을 이어 붙여 옮긴 곳도 세요
        self.assertEqual(self.p8(phrase + " " + self.INTRO, conds)[0]["status"], "hold")

    def test_never_missing_and_counts_stay_the_same(self):
        body = (self.INTRO + "\n\n") * 3 + "제 경험이에요."
        got, _ = self.p8(body)
        self.assertEqual((got["status"], len(got["draft_spans"])), ("hold", 3))
        self.assertIn("3곳", got["note"])
        many, _ = self.p8((self.INTRO + "\n\n제 말이에요.\n\n") * (engine.MAX_SPANS + 5))
        self.assertEqual((many["status"], len(many["draft_spans"])), ("hold", engine.MAX_SPANS))
        self.assertIn(f"{engine.MAX_SPANS + 5}곳", many["note"])

    def test_long_texts_stay_fast(self):
        import time
        guide = ("가이드의 지어낸 문장이에요 " * 1500)[:20000]
        body = ("내 글의 지어낸 문장이에요 " * 4500)[:60000] + guide[:500]
        started = time.perf_counter()
        got, _ = self.p8(body, guide=guide)
        self.assertLess(time.perf_counter() - started, 2)
        self.assertEqual(got["status"], "hold")

    def test_example_in_contracts(self):
        got = engine.check({"version": "0.4", "conditions": []}, load("check-request.example-2.json"))
        self.assertEqual([(p["rule_id"], p["status"], len(p["draft_spans"])) for p in got["principles"] if p["rule_id"] == "p8"], [("p8", "hold", 1)])


class HunCheck(unittest.TestCase):
    """2026-12-01 훈님 점검기 확인 결과에서 고친 것 (팀 이슈 #82~#85와 같은 날). 모두 지어낸 글이에요."""
    PHRASE = "본 포스팅은 달빛정원으로부터 식사를 제공받아 작성했습니다"

    def test_spacing_tip_skips_what_the_guide_told_to_put_in(self):
        """띄어쓰기 팁은 필수 해시태그, 꼭 넣을 문구, 링크 주소 안의 키워드를 가리키지 않아요 (띄어 쓸 수 없는 자리예요)."""
        url = "https://example.invalid/달빛정원브런치"
        conds = [cond("keyword_count", {"keywords": ["달빛정원 브런치"], "min": 3, "pick": "any", "scope": "body"}, cid="c1"),
                 cond("hashtag", {"tags": ["#달빛정원브런치"], "pick": "each"}, cid="c2"),
                 cond("required_phrase", {"phrase": "달빛정원브런치 공식 예약 안내", "scope": "body"}, cid="c3"),
                 cond("link", {"min": 1, "url": url}, cid="c4")]
        body = "달빛정원 브런치에 다녀왔어요.\n\n창가 자리가 넓었어요.\n\n달빛정원브런치 공식 예약 안내\n\n" + url + "\n\n#달빛정원브런치"
        out = run(conds, req(body, hashtags=["#달빛정원브런치"], links=[{"url": url, "start": body.index("https")}]))
        self.assertEqual([t["kind"] for t in out["tips"] if t["kind"] == "keyword_spacing"], [])
        # 블로거가 본문에 붙여 쓴 곳은 지금처럼 짚어요
        more = body.replace("창가 자리가 넓었어요.", "달빛정원브런치는 창가 자리가 넓었어요.")
        out = run(conds, req(more, hashtags=["#달빛정원브런치"], links=[{"url": url, "start": more.index("https")}]))
        (tip,) = [t for t in out["tips"] if t["kind"] == "keyword_spacing"]
        self.assertEqual([(s["start"], cut(more, s)) for s in tip["draft_spans"]], [(more.index("달빛정원브런치는"), "달빛정원브런치")])
        self.assertIn("1곳", tip["note"])

    def test_disclosure_written_differently_is_not_a_repeat(self):
        """가이드가 협찬 문구를 정했는데 글에는 조금 다르게 썼을 때: 협찬 문장과 다음 문장의 가게 이름을 반복으로 세지 않아요."""
        kw = cond("keyword_count", {"keywords": ["달빛정원"], "min": 3, "pick": "any", "scope": "body"}, cid="c1")
        guide = cond("disclosure", {"phrase": self.PHRASE, "position": "top"}, cid="c2")
        body = "달빛정원으로부터 식사를 제공받아 솔직하게 작성했어요.\n\n달빛정원은 성수동에 있어요.\n\n창가 자리가 넓었어요."
        self.assertEqual(rule(run([kw, guide], req(body)), "p3")["status"], "kept")
        # 협찬 문장 밖에서 이어지면 지금처럼 알려요
        twice = body.replace("창가 자리가 넓었어요.", "달빛정원 창가 자리가 넓었어요.").replace("\n\n창가", " 창가")
        again = body + "\n\n달빛정원은 조용해요. 달빛정원은 넓어요."
        self.assertEqual(rule(run([kw, guide], req(again)), "p3")["status"], "hold")
        self.assertTrue(twice)

    def test_strict_keywords_use_one_rule_everywhere(self):
        """태그 칸까지 세는 방식의 키워드: 횟수, 반복, 제목 키워드를 모두 같은 낱말만으로 봐요. 붙여 쓴 말 때문에 달라진 카드에는 이유 한 줄."""
        conds = [cond("title_keyword", {"keywords": ["성수동"], "pick": "any"}, cid="c1"),
                 cond("keyword_count", {"keywords": ["성수동"], "min": 3, "pick": "any", "scope": "title_body_tags"}, cid="c2")]
        body = ("성수동맛집을 찾다가 다녀왔어요.\n\n성수동카페 가운데 조용한 편이에요. 성수동브런치로 유명해요.\n\n성수동데이트 코스로 좋아요. "
                "성수동나들이 때 들러 보세요.\n\n성수동산책 뒤에 가기 좋아요. 성수동주말 나들이로 추천해요.")
        out = run(conds, req(body, title="성수동맛집 달빛정원 후기", tag_area=["#달빛정원"]))
        title, count = out["results"]
        why = "'성수동맛집'처럼 붙여 쓴 말은 일부 체험단 플랫폼 기준에서 세지 않아요. '성수동 맛집'처럼 띄어 써 주세요"
        self.assertEqual((title["status"], title["actual"]), ("missing", 0))        # 제목 키워드도 "제목 0"과 같은 기준이에요
        self.assertTrue(title["note"].endswith(why), title["note"])
        self.assertEqual((count["status"], count["actual"]), ("missing", 0))
        self.assertIn("제목 0 + 본문 0 + 태그 칸 0", count["note"])
        self.assertTrue(count["note"].endswith(why), count["note"])
        p3 = rule(out, "p3")
        self.assertEqual((p3["status"], p3["draft_spans"]), ("kept", []))            # 횟수에 안 들어간 말을 반복으로 세지 않아요
        # 띄어 쓰면 세 검사가 같이 세요 (반복 검사도 그때는 알려요)
        spaced = run(conds, req(body.replace("성수동", "성수동 "), title="성수동 맛집 달빛정원 후기", tag_area=["#달빛정원"]))
        self.assertEqual([(r["status"], r["actual"]) for r in spaced["results"]], [("kept", 1), ("kept", 8)])
        self.assertNotIn("붙여 쓴 말", spaced["results"][0]["note"] + spaced["results"][1]["note"])
        self.assertEqual(rule(spaced, "p3")["status"], "hold")
        # 다른 가이드(같은 낱말만 세지 않는 키워드)는 지금처럼 글자가 들어 있으면 세요
        loose = [conds[0], cond("keyword_count", {"keywords": ["성수동"], "min": 3, "pick": "any", "scope": "body"}, cid="c2")]
        plain = run(loose, req(body, title="성수동맛집 달빛정원 후기"))
        self.assertEqual([(r["status"], r["actual"]) for r in plain["results"]], [("kept", 1), ("kept", 7)])
        self.assertEqual(rule(plain, "p3")["status"], "hold")

    def test_banner_item_uses_the_same_banner_as_the_principle(self):
        """가이드의 체험단 배너 최상단 항목(params.banner)은 원칙 점검 p1과 같은 배너 판정을 써요. 못 찾아도 고칠 것은 아니에요."""
        banner = {"id": "c1", "type": "judgment", "label": "체험단 배너를 본문 최상단에", "countable": False, "source": "rule",
                  "params": {"question": "본문 맨 위에 체험단 배너를 넣었는가", "banner": "top"},
                  "guide_quote": {"text": "스폰서 배너는 본문 최상단에", "start": 0, "end": 14}}
        body = "[사진]\n\n주말에 다녀왔어요.\n\n창가 자리가 넓었어요."
        found = run(banner, req(body, banner_count=1, banner_top=True))
        self.assertEqual((found["results"][0]["status"], rule(found, "p1")["status"]), ("kept", "kept"))
        self.assertTrue(found["results"][0]["note"].startswith("글 맨 위에 체험단 배너가 있어요"))
        self.assertEqual(found["summary"], {"kept": 1, "missing": 0, "hold": 0})
        none = run(banner, req(body, banner_count=0, banner_top=False))
        self.assertEqual(none["results"][0]["status"], "hold")
        self.assertTrue(none["results"][0]["note"].startswith("글 맨 위에서 체험단 배너를 못 찾았어요. 넣었는지 직접 확인해 주세요"))
        pasted = run(banner, req("주말에 다녀왔어요.", input_mode="text", counts_source="user"))
        self.assertEqual(pasted["results"][0]["status"], "hold")
        self.assertIn("글만 붙여 넣으면 못 봐요", pasted["results"][0]["note"])
        # 표시가 없는 셀 수 없는 조건은 지금처럼 직접 볼 것이에요
        other = dict(banner, params={"question": "본문 맨 위에 체험단 배너를 넣었는가"})
        self.assertEqual(run(other, req(body, banner_count=1, banner_top=True))["results"][0]["status"], "hold")

    def test_outside_links_say_what_was_left_out(self):
        conds = [cond("link", {"min": 1, "url": "https://example.invalid/reserve"}, cid="c1"), cond("link", {"min": 1, "url": None}, cid="c2")]
        links = [{"url": f"https://example.invalid/{name}", "start": None} for name in ("reserve", "map", "a", "b")]
        p4 = rule(run(conds, req("다녀왔어요.", links=links)), "p4")
        self.assertTrue(p4["note"].startswith("바깥 링크가 2개예요 (가이드가 넣으라고 한 링크 2개는 뺐어요). "), p4["note"])
        none = rule(run([], req("다녀왔어요.", links=links)), "p4")
        self.assertTrue(none["note"].startswith("바깥 링크가 4개예요. "), none["note"])        # 뺀 것이 없으면 적지 않아요
        few = rule(run(conds, req("다녀왔어요.", links=links[:1])), "p4")
        self.assertTrue(few["note"].startswith("바깥 링크가 0개예요 (가이드가 넣으라고 한 링크 1개는 뺐어요). "), few["note"])


class DeployCheck(unittest.TestCase):
    """2026-12-01 감자님 배포 시험 결과에서 고친 것. 모두 지어낸 글이에요."""
    PHRASE = "본 포스팅은 달빛정원으로부터 식사를 제공받아 작성했습니다"
    BODY = "주말 아침에 다녀왔어요.\n\n프렌치토스트가 겉은 바삭하고 속은 촉촉했어요.\n\n창가 자리가 넓어서 좋았어요."

    def bottom(self, kind="disclosure", quote=None, **params):
        c = cond(kind, params or ({"phrase": self.PHRASE, "position": None} if kind == "disclosure" else {"phrase": self.PHRASE, "scope": "body"}))
        c["guide_quote"] = {"text": quote or f"글 맨 아래에 아래 문구를 넣어 주세요: {self.PHRASE}", "start": 0, "end": 10}
        return c

    def test_guide_says_bottom_and_the_ftc_says_top(self):
        """가이드가 협찬 문구를 글 맨 아래에 넣으라고 했을 때: 가이드 항목은 가이드대로, 원칙 점검은 고칠 것이 아니라 직접 볼 것."""
        for kind in ("disclosure", "required_phrase"):
            out = run(self.bottom(kind), req(self.BODY + "\n\n" + self.PHRASE + "\n\n#달빛정원 #브런치", photo_count=10))
            item, p1 = out["results"][0], rule(out, "p1")
            self.assertEqual((item["status"], p1["status"]), ("kept", "hold"), kind)
            self.assertIn("글 맨 아래에 있어요", item["note"])                      # 뒤에 #태그 줄만 있으면 맨 아래예요
            self.assertTrue(p1["note"].startswith("가이드는 맨 아래, 공정위 지침은 제목이나 첫 부분이에요. "
                                                  "첫 부분에도 한 줄 더 넣으면 둘 다 지킬 수 있어요."), p1["note"])
            self.assertEqual(out["summary"]["missing"], 0)
            # 첫 부분에도 한 줄 넣으면 둘 다 잘 지킨 것이에요
            both = run(self.bottom(kind), req(self.PHRASE + "\n\n" + self.BODY + "\n\n" + self.PHRASE, photo_count=10))
            self.assertEqual((both["results"][0]["status"], rule(both, "p1")["status"]), ("kept", "kept"), kind)
            # 문구가 맨 아래가 아닌 곳에만 있으면 가이드 항목은 직접 볼 것 (가이드와 다르지만 고칠 것이라고 하지는 않아요)
            top = run(self.bottom(kind), req(self.PHRASE + "\n\n" + self.BODY, photo_count=10))
            self.assertEqual((top["results"][0]["status"], rule(top, "p1")["status"]), ("hold", "kept"), kind)
            self.assertIn("가이드는 글 맨 아래에 넣으라고 했어요. 직접 확인해 주세요", top["results"][0]["note"])
            # 협찬 표시가 아예 없으면 지금처럼 고칠 것이에요
            none = run(self.bottom(kind), req(self.BODY, title="주말 브런치 후기", photo_count=10, banner_top=False))
            self.assertEqual((none["results"][0]["status"], rule(none, "p1")["status"]), ("missing", "missing"), kind)

    def test_only_when_the_guide_sentence_says_bottom(self):
        """가이드가 자리를 정하지 않았거나 맨 위라고 했으면 지금과 같아요. "맨 아래"는 가이드 문장의 낱말로 읽어요 (우리 기준)."""
        text = self.BODY + "\n\n" + self.PHRASE
        plain = run(self.bottom(quote=f"아래 문구를 넣어 주세요: {self.PHRASE}"), req(text, photo_count=10))
        self.assertEqual((plain["results"][0]["status"], rule(plain, "p1")["status"]), ("kept", "missing"))
        self.assertIn("협찬 표시를 글 앞으로 옮겨 주세요", rule(plain, "p1")["note"])
        for quote, want in (("마지막으로, 아래 문구를 넣어 주세요", False), ("글 맨 아래에 문구를 넣어 주세요", True), ("본문 하단에 문구 기재", True), ("포스팅 마지막에 문구를 넣어 주세요", True),
                            ("원고 끝에 공정위 문구 삽입", True), ("맨 위에 문구를 넣어 주세요", False), ("문구를 넣어 주세요", False),
                            ("맨 위 또는 맨 아래에 문구를 넣어 주세요", False)):
            self.assertEqual(engine.wants_bottom(self.bottom(quote=quote)), want, quote)
        self.assertFalse(engine.wants_bottom(self.bottom(quote="글 맨 아래에", phrase=self.PHRASE, position="top")))
        # 협찬 표현이 없는 꼭 넣을 문구("맨 아래에 가게 주소")는 협찬 문구가 아니에요
        self.assertFalse(engine.wants_bottom(self.bottom("required_phrase", quote="글 맨 아래에 주소를 넣어 주세요", phrase="서울 성수동 1번지", scope="body")))
        # 셀 수 없는 조건이나 다른 종류는 보지 않아요
        other = cond("judgment", {"question": "글 맨 아래에 문구가 있는가"}, countable=False)
        self.assertFalse(engine.wants_bottom(other))

    PARAS = ["주말 아침에 달빛정원에 다녀왔어요.", "[사진]", "프렌치토스트가 겉은 바삭하고 속은 촉촉했어요.", "[사진]", "창가 자리가 넓어서 좋았어요.", "[사진]",
             "달빛정원으로부터 식사를 제공받아 작성했어요."]
    CONDS = [cond("length", {"min": 100, "count_spaces": False}, cid="c1"), cond("photo_count", {"min": 3}, cid="c2"),
             cond("disclosure", {"phrase": None, "position": "top"}, cid="c3")]

    def test_paste_without_line_breaks_is_noticed(self):
        """줄바꿈이 빠진 붙여넣기: 안내를 띄우고, 글자 수·사진 수·첫 문단 판정은 직접 볼 것. "[사진]" 글자는 글자 수에서 빼요."""
        normal, flat = "\n\n".join(self.PARAS), " ".join(self.PARAS)
        text = dict(input_mode="text", counts_source="user")
        good = run(self.CONDS, req(normal, **text))
        self.assertNotIn("notices", good)                                           # 줄바꿈이 있으면 지금과 같아요
        self.assertEqual([r["status"] for r in good["results"]], ["missing", "hold", "missing"])
        out = run(self.CONDS, req(flat, **text))
        self.assertEqual(out["notices"], [{"kind": "flat_paste", "note": "줄바꿈과 사진 정보가 빠진 채로 붙여 넣어졌어요. "
                                                                         "글쓰기 화면에서 다시 복사하거나 확장으로 점검해 주세요."}])
        length, photo, top = out["results"]
        self.assertEqual((length["status"], length["actual"]), ("hold", good["results"][0]["actual"]))     # 글자 수가 줄바꿈 있을 때와 같아요
        self.assertIn('"[사진]" 같은 자리 글자는 뺐어요', length["note"])
        self.assertEqual((photo["status"], top["status"], rule(out, "p1")["status"], rule(out, "p5")["status"]), ("hold",) * 4)
        self.assertIn("글 앞에 있는지는 못 봤어요", top["note"])
        self.assertEqual(out["summary"], {"kept": 0, "missing": 0, "hold": 3})
        # 서식째 읽었는데 사진이 0장으로 온 경우도 같아요 (자리 글자가 줄 가운데에 있어요)
        html = run(self.CONDS, req(flat, photo_count=0, video_count=0))
        self.assertEqual(([r["status"] for r in html["results"]], rule(html, "p5")["status"], "notices" in html), (["hold"] * 3, "hold", True))
        self.assertIn("사진 수를 못 봤어요", html["results"][1]["note"])
        # 블로거가 직접 적은 사진 수는 그대로 써요
        typed = run(self.CONDS, req(flat, photo_count=3, **text))
        self.assertEqual(typed["results"][1]["status"], "kept")
        # 가이드가 맨 아래라고 한 문구도 줄바꿈이 없으면 자리를 알 수 없어요 (어디에 있든 맨 아래로 보여서요)
        low = run(self.bottom(), req(self.PHRASE + " " + " ".join(self.PARAS), **text))
        self.assertEqual(low["results"][0]["status"], "hold")
        self.assertIn("글 맨 아래에 있는지는 못 봤어요", low["results"][0]["note"])
        # 협찬 표시가 아예 없으면 지금처럼 고칠 것이에요 (줄바꿈과 상관없어요)
        none = run(self.CONDS, req(" ".join(self.PARAS[:-1]), title="달빛정원 후기", banner_top=False, photo_count=0))
        self.assertEqual((none["results"][2]["status"], rule(none, "p1")["status"]), ("missing", "missing"))

    def test_long_text_with_almost_no_lines_is_noticed_only_without_format(self):
        """자리 글자가 없어도, 서식 없이 긴 글(띄어쓰기 빼고 300자 이상)이 두 줄 이하면 줄바꿈이 빠진 것으로 봐요 (우리 기준)."""
        long = "창가 자리가 넓어서 좋았어요. " * 30                                      # 한 줄, 300자 넘음
        self.assertGreaterEqual(len(long.replace(" ", "")), engine.FLAT_MIN_CHARS)
        length = [cond("length", {"min": 100, "count_spaces": False})]
        self.assertIn("notices", run(length, req(long, input_mode="text", counts_source="user")))
        # 서식째 읽은 글(확장, 글쓰기 화면 복사)은 줄 수로 보지 않아요: 사진을 아직 안 넣은 쓰는 중인 긴 글도 지금처럼 판정해요
        draft = run(length + [cond("photo_count", {"min": 3}, cid="c2")], req(long, photo_count=0, video_count=0))
        self.assertNotIn("notices", draft)
        self.assertEqual([r["status"] for r in draft["results"]], ["kept", "missing"])
        short = "창가 자리가 넓어서 좋았어요. " * 10
        self.assertNotIn("notices", run(length, req(short, input_mode="text", counts_source="user")))     # 짧은 글
        lines = "\n\n".join(["창가 자리가 넓어서 좋았어요. " * 10] * 3)
        self.assertNotIn("notices", run(length, req(lines, input_mode="text", counts_source="user")))     # 줄이 셋
        photos = run(length, req("[사진]\n" + long, photo_count=1, media=[{"kind": "photo", "start": 0}]))
        self.assertNotIn("notices", photos)                                          # 서식에 사진이 있으면 구조가 있는 글이에요
        self.assertEqual(photos["results"][0]["status"], "kept")

    def test_examples_and_existing_results_have_no_notice(self):
        for conditions, request in ((load("conditions.example.json"), load("check-request.example.json")), (load("conditions.example-2.json"), GOOD2)):
            self.assertNotIn("notices", engine.check(conditions, request))
        flat = load("check-result.example-2.json")
        self.assertEqual([n["kind"] for n in flat["notices"]], ["flat_paste"])


class OursNumberNotes(unittest.TestCase):
    """숫자만 우리가 정한 원칙 점검(키워드 반복, 바깥 링크, 사진 대비 글)의 설명: 공식 방향과 우리 숫자를 나눠 적어요 (2026-12-01).
    판정은 그대로예요. 화면은 이 항목들을 "참고 (우리 기준)" 묶음에 보여 줘요. 모두 지어낸 글이에요."""

    def test_repeat_links_and_photo_text_say_both(self):
        kw = cond("keyword_count", {"keywords": ["달빛정원"], "min": 1, "pick": "any", "scope": "body"})
        p3 = rule(run(kw, req("달빛정원 좋아요. 달빛정원 또 가요.\n\n맛있어요.")), "p3")
        self.assertEqual(p3["status"], "hold")
        self.assertTrue(p3["note"].startswith('이어진 두 문장에 "달빛정원"이 반복돼요. 줄일지 직접 확인해 주세요. '
                                              "네이버는 관련 없는 키워드를 억지로 넣지 말라고 안내해요. 횟수 기준은 우리 기준이에요"), p3["note"])
        links = [{"url": f"https://example.invalid/{i}", "start": None} for i in range(5)]
        p4 = rule(run([], req("다녀왔어요.", links=links)), "p4")
        self.assertEqual((p4["status"], p4["note"]), ("hold", "바깥 링크가 5개예요. 줄일지 직접 확인해 주세요. 네이버는 홍보만을 위한 바깥 링크를 지나치게 넣지 말라고 안내해요. "
                                                            "가이드에 없는 링크가 3개를 넘으면 알려요. 이 숫자는 우리 기준이에요"))
        p5 = rule(run([], req("짧은 글이에요.", photo_count=10)), "p5")
        self.assertEqual((p5["status"], p5["note"]), ("hold", "사진 1장당 글이 약 1자예요. 글을 더 쓸지 직접 확인해 주세요. 네이버는 핵심 내용을 글로도 적으라고 안내해요. "
                                                               "사진 1장당 30자보다 적으면 알려요. 이 숫자는 우리 기준이에요"))
        for item in (p3, p4, p5):
            self.assertNotIn("불리하다고 밝힌 패턴", item["note"])


class BannerGuessAndGifCount(unittest.TestCase):
    """2026-12-01: 배너 후보(글 맨 위의 네이버 밖 주소 사진)와 움짤 개수 칸. 모두 지어낸 글이에요."""
    BODY = "[사진]\n\n주말에 다녀왔어요.\n\n창가 자리가 넓었어요."

    def test_outside_picture_at_the_top_is_a_banner_candidate(self):
        """목록에 없는 체험단 배너일 수 있어요. 협찬 표시가 없다고(고칠 것) 하지 않고 직접 볼 것으로 알려요. 사이트 이름만 보여 줘요."""
        base = dict(title="주말 브런치 후기", photo_count=3, banner_count=0, banner_top=False)
        none = run([], req(self.BODY, **base))
        self.assertEqual(rule(none, "p1")["status"], "missing")                    # 후보가 없으면 지금처럼 고칠 것
        out = run([], req(self.BODY, banner_candidate_host="banner.example.invalid", **base))
        p1 = rule(out, "p1")
        self.assertEqual(p1["status"], "hold")
        self.assertTrue(p1["note"].startswith("글 맨 위에 네이버 밖 주소(banner.example.invalid)의 사진이 있어요. 체험단 배너라면 협찬 표시로 볼 수 있어요. "
                                              "배너가 맞는지, 글자가 또렷한지 직접 확인해 주세요."), p1["note"])
        # 글자 협찬 문구가 글 앞에 있으면 후보와 상관없이 잘 지킨 것이에요
        text = "달빛정원으로부터 식사를 제공받아 작성했어요.\n\n" + self.BODY
        self.assertEqual(rule(run([], req(text, banner_candidate_host="banner.example.invalid", **base)), "p1")["status"], "kept")
        # 목록에 있는 배너를 찾았으면 후보는 쓰지 않아요. 글만 붙여 넣으면 그림을 못 봐서 후보도 없어요
        found = run([], req(self.BODY, banner_candidate_host="banner.example.invalid", **dict(base, banner_count=1, banner_top=True)))
        self.assertEqual(rule(found, "p1")["status"], "kept")
        self.assertNotIn("네이버 밖 주소", rule(found, "p1")["note"])
        pasted = run([], req(self.BODY, input_mode="text", counts_source="user", title="주말 브런치 후기", banner_candidate_host="banner.example.invalid"))
        self.assertNotIn("네이버 밖 주소", rule(pasted, "p1")["note"])
        # 가이드의 협찬 항목(문구를 정하지 않음)과 체험단 배너 항목도 같은 안내예요
        loose = cond("disclosure", {"phrase": None, "position": "top"}, cid="c1")
        banner = {"id": "c2", "type": "judgment", "label": "체험단 배너를 본문 최상단에", "countable": False, "source": "rule",
                  "params": {"question": "본문 맨 위에 체험단 배너를 넣었는가", "banner": "top"}, "guide_quote": {"text": "스폰서 배너는 본문 최상단에", "start": 0, "end": 14}}
        both = run([loose, banner], req(self.BODY, banner_candidate_host="banner.example.invalid", **base))
        self.assertEqual([r["status"] for r in both["results"]], ["hold", "hold"])
        for r in both["results"]:
            self.assertIn("네이버 밖 주소(banner.example.invalid)", r["note"])
        # 이상한 값은 쓰지 않아요 (글자가 아니거나 비어 있음)
        for bad in (None, "", "   ", 3, ["a"]):
            self.assertEqual(rule(run([], req(self.BODY, banner_candidate_host=bad, **base)), "p1")["status"], "missing", bad)

    def test_gif_count_is_judged_when_the_screen_counted_it(self):
        gif = cond("photo_count", {"min": 2, "gif": True})
        base = dict(photo_count=5, video_count=0)
        self.assertEqual(one("photo_count", {"min": 2, "gif": True}, req(self.BODY, **base))["status"], "hold")      # 움짤 수를 모르면 지금처럼 직접 볼 것
        kept = run(gif, req(self.BODY, gif_count=2, **base))["results"][0]
        self.assertEqual((kept["status"], kept["actual"], kept["expected"], kept["unit"]), ("kept", 2, 2, "개"))
        self.assertIn("움짤(GIF) 2개예요 (가이드 2개 이상)", kept["note"])
        less = run(gif, req(self.BODY, gif_count=1, **base))["results"][0]
        self.assertEqual((less["status"], less["actual"]), ("missing", 1))
        self.assertIn("움짤(GIF)을 1개 더 넣어 주세요 (지금 1개 · 가이드 2개 이상)", less["note"])
        zero = run(gif, req(self.BODY, gif_count=0, **base))["results"][0]
        self.assertEqual((zero["status"], zero["actual"]), ("missing", 0))
        # 글만 붙여 넣으면 움짤을 못 봐요. 이상한 값도 쓰지 않아요
        self.assertEqual(run(gif, req(self.BODY, input_mode="text", counts_source="user", gif_count=3))["results"][0]["status"], "hold")
        for bad in (None, True, "2", 1.5):
            self.assertEqual(run(gif, req(self.BODY, gif_count=bad, **base))["results"][0]["status"], "hold", bad)
        # 보통 사진 수 조건은 그대로예요 (GIF도 사진 1장으로 들어 있어요)
        plain = one("photo_count", {"min": 5}, req(self.BODY, gif_count=2, **base))
        self.assertEqual((plain["status"], plain["actual"]), ("kept", 5))

    def test_video_or_gif_counts_both(self):
        """#124: "동영상 또는 움짤 1개 이상"은 동영상 수 + 움짤 수로 봐요. 모르는 수가 결과를 바꿀 수 있을 때만 판단 보류예요."""
        either = {"min": 1, "gif": True, "include_video": True}
        status = lambda **kw: one("photo_count", either, req(self.BODY, photo_count=5, **kw))["status"]
        self.assertEqual(status(video_count=0, gif_count=1), "kept")          # 움짤만
        self.assertEqual(status(video_count=1, gif_count=0), "kept")          # 동영상만
        self.assertEqual(status(video_count=0, gif_count=0), "missing")       # 둘 다 없음
        self.assertEqual(status(video_count=1), "kept")                       # 움짤 수를 몰라도 동영상만으로 넘어요
        self.assertEqual(status(video_count=0), "hold")                       # 움짤 수를 몰라요
        self.assertEqual(status(video_count=None, gif_count=0), "hold")       # 동영상 수를 몰라요
        text = one("photo_count", either, req(self.BODY, input_mode="text", counts_source="user", video_count=0, gif_count=1))
        self.assertEqual(text["status"], "hold")                              # 글만이면 움짤을 못 봐요
        two = one("photo_count", dict(either, min=2), req(self.BODY, photo_count=5, video_count=1, gif_count=0))
        self.assertEqual((two["status"], two["actual"]), ("missing", 1))
        self.assertIn("동영상이나 움짤을 1개 더 넣어 주세요 (지금 1개 · 가이드 2개 이상)", two["note"])


class HashtagCount(unittest.TestCase):
    """#83: "해시태그 5개 이상"은 본문 #태그와 아래 태그 칸을 합친 태그 수로 봐요. 모두 지어낸 글이에요."""
    FOUR = ["#솔바람찻집", "#성수카페", "#녹차", "#디저트"]
    BODY = "솔바람 찻집에 다녀왔어요.\n\n" + " ".join(FOUR)

    def test_count_only(self):
        five = {"min": 5}
        short = one("hashtag", five, req(self.BODY, hashtags=self.FOUR, tag_area=self.FOUR))
        self.assertEqual((short["status"], short["actual"], short["expected"]), ("missing", 4, 5))
        self.assertIn("태그를 1개 더 넣어 주세요 (지금 4개 · 가이드 5개 이상)", short["note"])
        more = self.FOUR + ["#찻집"]
        self.assertEqual(one("hashtag", five, req(self.BODY, hashtags=more, tag_area=more))["status"], "kept")
        # 본문과 태그 칸에 같은 태그가 있으면 하나로 세요
        self.assertEqual(one("hashtag", five, req(self.BODY, hashtags=self.FOUR, tag_area=["녹차", "#찻집"]))["status"], "kept")
        # 태그 칸을 모르면(글쓰기 화면 복사) 모자랄 때 판단 보류예요. 넘으면 지킴이에요
        unknown = one("hashtag", five, req(self.BODY, hashtags=self.FOUR))
        self.assertEqual(unknown["status"], "hold")
        self.assertIn("태그를 적어 주시면", unknown["note"])
        self.assertEqual(one("hashtag", {"min": 3}, req(self.BODY, hashtags=self.FOUR))["status"], "kept")

    def test_tags_and_count(self):
        both = {"tags": ["#솔바람찻집"], "pick": "each", "min": 5}
        r = one("hashtag", both, req(self.BODY, hashtags=self.FOUR, tag_area=self.FOUR))
        self.assertEqual(r["status"], "missing")
        self.assertIn("#솔바람찻집 태그가 있어요. 태그를 1개 더", r["note"])
        none = one("hashtag", dict(both, tags=["#달빛정원"]), req(self.BODY, hashtags=self.FOUR + ["#찻집"], tag_area=self.FOUR))
        self.assertEqual(none["status"], "missing")                          # 정한 태그가 없으면 개수가 넘어도 빠짐
        self.assertIn("고를 태그: #달빛정원", none["note"])


class Advice(unittest.TestCase):
    """조언(검색에 잘 뜨게 · 더 많이 눌리게)과 키워드 보기, 키워드 나열 같은 제목(p10). 2026-12-02 밤 카티 결정. 모두 지어낸 글이에요."""
    DISCLOSE = "업체로부터 제품을 제공받아 작성한 글입니다."

    def test_advice_is_never_counted(self):
        text = "\n".join([self.DISCLOSE, "안녕하세요 이웃님들.", "오늘도 반가워요.", "오늘은 녹차를 소개해 드릴게요.", "", "가" * 650, "", "[사진]", "가격은 12,000원이었어요."])
        out = run(cond("title_keyword", {"keywords": ["녹차"]}), req(text, title="한 달 동안 마셔 본 후기 녹차", banner_top=False))
        groups = {t["kind"]: t["group"] for t in out["tips"] if t.get("group")}
        self.assertEqual(groups, {"title_front": "search", "heads": "search", "paragraphs": "search", "first_lines": "click",
                                  "cover_photo": "click", "title_number": "click", "title_pick": "click"})
        self.assertEqual(out["summary"], run(cond("title_keyword", {"keywords": ["녹차"]}), req("본문", title="녹차 후기"))["summary"])
        self.assertTrue(all(t["grade"] in ("A", "C") for t in out["tips"] if t.get("group")))
        number = next(t for t in out["tips"] if t["kind"] == "title_number")
        self.assertIn("'12,000원'", number["note"])
        greet = next(t for t in out["tips"] if t["kind"] == "first_lines")
        self.assertTrue(cut(text, greet["draft_spans"][0]).startswith("안녕하세요"))

    def test_no_card_when_nothing_to_point_at(self):
        text = "\n".join([self.DISCLOSE, "창가 자리가 제일 좋았어요.", "", "[사진]", "", "커피 이야기", "", "라떼가 고소했어요."])
        out = run(cond("title_keyword", {"keywords": ["녹차"]}), req(text, title="녹차 라떼 3잔 마신 후기", banner_top=False))
        self.assertEqual([t["kind"] for t in out["tips"] if t.get("group")], ["title_pick"])      # 제목 추천 틀은 늘 나와요 (가이드가 제목을 정했을 때만 숨겨요)
        banner = run([], req(text, title="녹차 3잔", banner_top=True))
        self.assertIn("협찬 배너", next(t for t in banner["tips"] if t["kind"] == "cover_photo")["note"])

    def test_keyword_view_counts_title_body_heads_tags_and_my_words(self):
        text = "\n".join(["녹차 스틱을 마셨어요.", "", "녹차 스틱 고르는 법", "", "녹차 스틱은 물에 잘 녹았어요.", "", "#녹차스틱 #사무실차"])
        conds = [cond("keyword_count", {"keywords": ["녹차 스틱"], "min": 1}), cond("exact_phrase", {"allowed": "바다숲 녹차"}, cid="c2")]
        out = run(conds, req(text, title="녹차 스틱 후기", my_keywords=["사무실차", "녹차 스틱"], tag_area=["#녹차스틱", "#사무실차"]))
        view = out["keyword_view"]
        self.assertEqual(view["rows"], [{"word": "녹차 스틱", "source": "guide", "title": 1, "body": 2, "heads": 1, "tags": 1},
                                        {"word": "사무실차", "source": "mine", "title": 0, "body": 1, "heads": 0, "tags": 1}])
        self.assertEqual(view["unused"], ["바다숲 녹차"])           # 소제목에도 태그에도 없는 가이드 말
        self.assertNotIn("keyword_view", run([], req("본문")))

    def test_title_listing_is_a_hold_only_when_it_is_just_keywords(self):
        conds = [cond("keyword_count", {"keywords": ["녹차 스틱", "사무실차", "간편녹차"], "min": 1})]
        listed = run(conds, req("본문", title="녹차 스틱 사무실차 간편녹차 후기"))
        p = rule(listed, "p10")
        self.assertEqual((p["status"], p["draft_spans"]), ("hold", [{"field": "title", "start": 0, "end": 18}]))
        self.assertIn("우리 기준", p["note"])
        self.assertIn("반복적인 키워드 나열", p["basis"])
        sentence = run(conds, req("본문", title="사무실에서 녹차 스틱으로 간편녹차 즐긴 한 달, 사무실차로 딱이었어요"))
        self.assertNotIn("p10", [p["rule_id"] for p in sentence["principles"]])
        self.assertNotIn("모두 넣되", p["note"])
        each = [cond("title_keyword", {"keywords": ["녹차 스틱", "사무실차", "간편녹차"], "pick": "each"})]
        p = rule(run(each, req("본문", title="녹차 스틱 사무실차 간편녹차 후기")), "p10")
        self.assertIn("키워드는 모두 넣되 문장으로 이어 주세요", p["note"])      # 가이드가 모두 넣으라고 했을 때

    def test_greeting_then_conclusion_is_fine(self):
        """우리 초안 차례(협찬 문구 → 인사 → 결론)에는 "첫 두세 줄에 결론" 카드가 뜨지 않아요 (2026-12-02 밤)."""
        text = "\n".join([self.DISCLOSE, "안녕하세요 이웃님들.", "결론부터 말하면 녹차 향이 제일 좋았어요.", "", "[사진]"])
        out = run([], req(text, title="녹차 3잔 후기", banner_top=False))
        self.assertNotIn("first_lines", [t["kind"] for t in out["tips"]])
        long_hello = "\n".join([self.DISCLOSE, "안녕하세요 이웃님들.", "오늘도 반가워요.", "오늘은 녹차를 소개해 드릴게요.", "녹차가 좋았어요."])
        card = next(t for t in run([], req(long_hello, title="녹차 3잔 후기", banner_top=False))["tips"] if t["kind"] == "first_lines")
        self.assertEqual(card["suggest"]["field"], "body")
        self.assertIn("○○", card["suggest"]["text"])
        self.assertEqual(long_hello[:card["suggest"]["at"]].split("\n")[-1], "안녕하세요 이웃님들.")      # 인사 바로 다음 자리

    def test_title_number_skips_example_sentences(self):
        text = "\n".join(["[예시] 가격은 12,000원이었어요.", "", "제가 직접 3번 마셔 봤어요."])
        card = next(t for t in run([], req(text, title="녹차 후기", banner_top=False))["tips"] if t["kind"] == "title_number")
        self.assertIn("'3번'", card["note"])
        self.assertNotIn("12,000원", card["note"])
        only_example = run([], req("[예시] 가격은 12,000원이었어요.", title="녹차 후기", banner_top=False))
        self.assertNotIn("title_number", [t["kind"] for t in only_example["tips"]])

    def test_banner_card_keeps_the_banner_and_hides_for_the_guide(self):
        text = "\n".join([self.DISCLOSE, "녹차가 좋았어요."])
        card = next(t for t in run([], req(text, title="녹차 3잔", banner_top=True))["tips"] if t["kind"] == "cover_photo")
        self.assertTrue(card["note"].startswith("협찬 배너는 그대로 두고, 대표 사진을 따로 지정해 보세요."))
        rule = cond("judgment", {"banner": "top"}, countable=False)
        self.assertNotIn("cover_photo", [t["kind"] for t in run(rule, req(text, title="녹차 3잔", banner_top=True))["tips"]])

    def test_our_numbers_are_said_on_heads_and_paragraphs(self):
        text = "\n".join([self.DISCLOSE, "가" * 650])
        tips = {t["kind"]: t for t in run([], req(text, title="녹차 3잔", banner_top=False))["tips"]}
        self.assertIn("우리 기준", tips["heads"]["note"])
        self.assertIn("우리 기준", tips["paragraphs"]["note"])

    def test_title_front_offers_a_title_and_steps_back_for_the_guide(self):
        c = cond("title_keyword", {"keywords": ["녹차"]})
        card = next(t for t in run(c, req("본문", title="[리뷰] 한 달 동안 마셔 본 녹차 후기"))["tips"] if t["kind"] == "title_front")
        self.assertEqual(card["suggest"], {"field": "title", "text": "[리뷰] 녹차 한 달 동안 마셔 본 후기"})
        said = dict(c, guide_quote={"text": "제목은 '후기'로 끝나게 써 주세요", "start": 0, "end": 17})
        self.assertNotIn("title_front", [t["kind"] for t in run(said, req("본문", title="[리뷰] 한 달 동안 마셔 본 녹차 후기"))["tips"]])


def no_pick(tips):
    """제목 추천 틀(title_pick)은 늘 나오는 카드라서, 다른 팁을 볼 때는 빼고 봐요 (2026-12-02 밤)."""
    return [t for t in tips if t["kind"] != "title_pick"]


class TitlePick(unittest.TestCase):
    """점검 결과의 제목 추천 (2026-12-02 밤 카티 결정): AI 없이 틀만. 습관 짜임, 없으면 업종 기본 틀. 가이드가 제목을 정하면 숨겨요. 지어낸 가이드예요."""

    def pick(self, conds, habit=None, title="솔빛 다녀온 날"):
        r = {**req("솔빛 베이커리 연남동 디저트 카페에 다녀왔어요.", title=title), **({"title_habit": habit} if habit else {})}
        out = engine.check({"version": "0.4", "conditions": conds}, r)
        return next((t for t in out["tips"] if t["kind"] == "title_pick"), None)

    def test_default_frame_by_field_with_guide_words(self):
        conds = [dict(cond("title_keyword", {"keywords": ["연남동 디저트 카페", "소금빵 맛집"], "pick": "any"}), id="t"),
                 dict(cond("exact_phrase", {"allowed": "솔빛 베이커리"}), id="e")]
        got = self.pick(conds)
        self.assertEqual((got["group"], got["grade"]), ("click", "C"))
        self.assertEqual(got["suggest"], {"field": "title", "text": "[맛집] 연남동 디저트 카페 솔빛 베이커리 ○○ ○○ 좋았던 후기"})
        self.assertIn("업종에서 흔히 쓰는 짜임", got["note"])

    def test_habit_order_and_all_keywords_when_the_guide_says_each(self):
        conds = [dict(cond("title_keyword", {"keywords": ["연남동 카페", "소금빵"], "pick": "each"}), id="t")]
        habit = {"made_from": 3, "bracket": 1, "emoji": 0, "separators": [], "tails": ["내돈내산", "방문기"], "bracket_kinds": ["지역"],
                 "order": ["대괄호", "키워드", "누구", "좋은 점", "글 종류"]}
        got = self.pick(conds, habit)
        self.assertEqual(got["suggest"]["text"], "[체험] 연남동 카페 소금빵 ○○ 찾는 분께 ○○ 좋았던 방문기")      # 지역·분야 낱말은 키워드에 있어서 겹치지 않는 말로, 내돈내산은 안 써요
        self.assertIn("내 제목 습관 짜임", got["note"])

    def test_hidden_when_the_guide_sets_the_title(self):
        said = dict(cond("title_keyword", {"keywords": ["녹차"]}), guide_quote={"text": "제목은 '후기'로 끝나게 써 주세요", "start": 0, "end": 17})
        self.assertIsNone(self.pick([said]))
        other = dict(cond("judgment", {"question": "제목 모양"}), countable=False, guide_quote={"text": "제목은 짧게 써 주세요", "start": 0, "end": 11})
        self.assertIsNone(self.pick([other]))

    def test_shown_when_the_guide_only_asks_for_keywords_in_the_title(self):
        # "제목 및 #태그에 넣어주세요"는 제목 모양을 정한 게 아니에요. 예시 가이드 셋 모두 카드가 나와야 해요
        # 제품명 표기를 제목에 정한 -2도 나와요: 표기는 그 말을 넣으라는 뜻일 뿐이에요 (2026-12-10 코디네이터 판단. 전에는 숨겼어요)
        for n in ("-2", "-3", "-4"):
            doc = json.loads((ROOT / "packages/contracts" / f"conditions.example{n}.json").read_text(encoding="utf-8"))
            kinds = [t["kind"] for t in engine.check(doc, req("본문이에요.", title="다녀온 날 후기"))["tips"]]
            self.assertIn("title_pick", kinds, n)
        said = dict(cond("title_keyword", {"keywords": ["녹차"]}), label="제목에 키워드", guide_quote={"text": "녹차를 제목 및 #태그에 넣어주세요", "start": 0, "end": 18})
        self.assertIsNotNone(self.pick([said]))

    def test_hidden_when_the_guide_says_write_this_title_as_is(self):
        """2026-12-10: "아래 제목을 그대로 써 주세요"를 못 알아봐서 제목 추천 틀이 나왔어요."""
        title = "솔빛 베이커리 연남동 소금빵 후기"
        said = dict(cond("title_keyword", {"keywords": [title]}), guide_quote={"text": "아래 제목을 그대로 써 주세요", "start": 0, "end": 15})
        self.assertIsNone(self.pick([said], title=title))

    def test_shown_when_the_title_line_only_lists_word_kinds(self):
        """2026-12-10: "제목:" 뒤에 넣을 낱말 종류만 적은 줄은 제목을 정한 게 아니에요."""
        said = dict(cond("title_keyword", {"keywords": ["연남동 카페", "소금빵"], "pick": "any"}),
                    guide_quote={"text": "제목: 브랜드 이름, 키워드 하나 골라서", "start": 0, "end": 21})
        self.assertIsNotNone(self.pick([said]))
        fixed = dict(said, guide_quote={"text": "제목: 솔빛 베이커리 소금빵 후기", "start": 0, "end": 18})
        self.assertIsNone(self.pick([fixed]))                      # 제목 글자를 적은 줄은 그대로 숨겨요


class NotesSayWhatToCheck(unittest.TestCase):
    """2026-12-08 카티 결정: 해당 없는 항목은 빼고, 흐린 안내는 무엇을 볼지 한 줄로 (지어낸 조건)."""

    def test_unverified_notice_says_what_to_check(self):
        def notice(label, quote=None):
            c = cond("judgment", {"unverified": True}, countable=False)
            c["label"] = label
            c["guide_quote"] = {"text": quote, "start": 0, "end": len(quote)} if quote else None
            return run([c], req("글"))["results"][0]
        r = notice("자동으로 확인하기 어려운 부분 (본문 키워드)")
        self.assertEqual((r["status"], r["label"], r["note"]),                       # 이름은 조건 뽑기가 붙인 그대로예요
                         ("hold", "자동으로 확인하기 어려운 부분 (본문 키워드)", "본문에 가이드 키워드가 정한 횟수만큼 들어갔는지 확인해 주세요"))
        r = notice("자동으로 확인하기 어려운 부분", "매장 안 좌석 사진을 꼭 넣어 주세요")
        self.assertEqual((r["label"], r["note"]), ("자동으로 확인하기 어려운 부분", '가이드의 "매장 안 좌석 사진을 꼭 넣…" 부분을 다시 읽고 내 글을 확인해 주세요'))
        r = notice("자동으로 확인하기 어려운 부분")
        self.assertEqual(r["note"], "자동으로 확인하지 못한 가이드 항목이 있어요. 가이드를 다시 읽고 확인해 주세요")      # 무엇이 안 됐는지 한 줄로 (2026-12-10)
        self.assertNotIn("자동으로 확인하기 어려", r["note"])
        r = notice("자동으로 확인하기 어려운 부분 (쓰면 안 되는 말)")                          # 낱말을 모를 때만 이 문장이에요
        self.assertEqual(r["note"], "가이드에 쓰지 말라는 표현이 있지만 자동으로 찾지 못했어요. 글에 그런 표현이 없는지 확인해 주세요")
        # 기기에 남은 옛 안내에 막은 낱말이 붙어 있으면 그 낱말을 글에서 직접 찾아요 (2026-12-11 카티 결정)
        c = cond("judgment", {"unverified": True}, countable=False)
        c["label"] = "자동으로 확인하기 어려운 부분 (쓰면 안 되는 말: 최고, 1등)"
        found = run([c], req("여기가 최고예요", title="지어낸 후기"))["results"][0]
        self.assertEqual((found["status"], len(found["draft_spans"])), ("missing", 1))
        self.assertEqual(run([c], req("국물이 진했어요", title="지어낸 후기"))["results"][0]["status"], "kept")

    def test_unverified_notes_ask_to_check_and_never_sound_checked(self):
        """2026-12-11 카티 결정: 우리가 확인하지 않은 항목은 "확인해 주세요"로 끝내고, 확인을 마친 말("없어요" 등)은 쓰지 않아요."""
        for kind, note in engine.CHECK_WHAT.items():
            with self.subTest(kind=kind):
                self.assertTrue(note.endswith("확인해 주세요"), note)
                for done in ("직접 봐 주세요", "없어요", "검출", "않았어요"):
                    self.assertNotIn(done, note)
        self.assertEqual(engine.CHECK_WHAT["제목 키워드"], "제목에 가이드 키워드가 들어갔는지 확인해 주세요")
        self.assertEqual(engine.CHECK_WHAT["글자 수"], "글자 수가 가이드 기준을 넘었는지 확인해 주세요")
        self.assertEqual(engine.CHECK_WHAT["사진 수"], "사진이 가이드가 정한 장수만큼 있는지 확인해 주세요")
        self.assertEqual(engine.CHECK_WHAT["꼭 넣을 문구"], "가이드가 꼭 넣으라고 한 문구가 글에 있는지 확인해 주세요")
        self.assertEqual(engine.CHECK_WHAT["글 내용"], "가이드에서 글 내용을 정한 부분을 다시 읽고 확인해 주세요")


class NameSlotsAndLockedTitle(unittest.TestCase):
    """2026-12-10: 가이드의 이름 자리("[매장명] 방문 후기")를 글자 그대로 찾아 "고칠 것"이 됐어요. 가이드는 지어낸 것이에요."""

    def test_name_slot_phrase_is_held_not_missing(self):
        p = {"phrase": "[매장명] 방문 후기", "scope": "title"}
        for title in ("붉은솥 훠궈 방문 후기", "붉은솥 훠궈 다녀왔어요"):
            got = one("required_phrase", p, req("훠궈를 먹었어요.", title=title))
            self.assertEqual(got["status"], "hold", title)
            self.assertIn("이름", got["note"])
        self.assertEqual(one("required_phrase", {"phrase": "매장명", "scope": "title"}, req("글", title="붉은솥"))["status"], "hold")

    def test_name_slot_title_keyword_is_held(self):
        got = one("title_keyword", {"keywords": ["제품명"], "pick": "any"}, req("글", title="이슬결 크림 후기"))
        self.assertEqual(got["status"], "hold")
        both = one("title_keyword", {"keywords": ["업체명", "수분크림"], "pick": "each"}, req("글", title="이슬결 수분크림 후기"))
        self.assertEqual(both["status"], "kept")                    # 이름 자리 말고 진짜 키워드는 그대로 봐요

    def test_no_title_repeat_notice_when_the_guide_fixed_the_title(self):
        words = cond("title_keyword", {"keywords": ["훠궈"], "pick": "any"}, cid="k")
        title = "훠궈 맛집 붉은솥 훠궈 방문 후기"
        free = run([words], req("훠궈를 먹었어요.", title=title))
        self.assertIn("제목에", rule(free, "p3")["note"])           # 제목을 정하지 않은 가이드에서는 알려요 (우리 기준)
        # 꼭 넣을 문구는 제목을 정한 게 아니라서 그대로 알려요 (2026-12-10 코디네이터 판단). 가이드가 제목을 적었으면 알리지 않아요
        phrase = run([words, cond("required_phrase", {"phrase": "붉은솥 방문 후기", "scope": "title"}, cid="r")], req("훠궈를 먹었어요.", title=title))
        self.assertIn("제목에", rule(phrase, "p3")["note"])
        fixed = run([words], req("훠궈를 먹었어요.", title=title, guide_text=f"제목: {title}"))
        self.assertFalse([p for p in fixed["principles"] if p["rule_id"] == "p3" and "제목에" in p["note"]])

    def test_no_keyword_list_notice_when_the_guide_fixed_the_title(self):
        words = cond("title_keyword", {"keywords": ["훠궈", "역삼 맛집", "붉은솥"], "pick": "any"}, cid="k")
        title = "붉은솥 훠궈 역삼 맛집 방문 후기"
        self.assertTrue([p for p in run([words], req("글", title=title))["principles"] if p["rule_id"] == "p10"])     # 우리 기준 알림
        phrase = run([words, cond("required_phrase", {"phrase": "방문 후기", "scope": "title"}, cid="r")], req("글", title=title))
        self.assertTrue([p for p in phrase["principles"] if p["rule_id"] == "p10"])          # 꼭 넣을 문구만으로는 잠그지 않아요 (2026-12-10)
        fixed = run([words], req("글", title=title, guide_text=f"제목: {title}"))
        self.assertFalse([p for p in fixed["principles"] if p["rule_id"] == "p10"])

    def test_name_slot_in_the_disclosure_phrase_matches_the_real_name(self):
        """2026-12-10: 협찬 문구 속 "[매장명]"을 진짜 이름으로 바꿔 쓰면 "가이드 문구와 같지 않아요"로 고칠 것이 됐어요."""
        p = {"phrase": "본 포스팅은 [매장명]으로부터 식사를 제공받아 작성되었습니다.", "position": "top"}
        for name in ("붉은솥", "노을카페"):                     # 받침이 없으면 "로부터"예요
            text = f"본 포스팅은 {name}{'으로' if name == '붉은솥' else '로'}부터 식사를 제공받아 작성되었습니다.\n\n훠궈를 먹었어요."
            out = run(cond("disclosure", p), req(text, title="훠궈 후기"))
            self.assertEqual(out["results"][0]["status"], "kept", name)
            self.assertEqual(rule(out, "p1")["status"], "kept", name)
        left = run(cond("disclosure", p), req(p["phrase"] + "\n\n훠궈를 먹었어요.", title="훠궈 후기"))["results"][0]
        # 이름 자리를 그대로 둔 글은 지킴이 아니에요 (2026-12-10 품질 점검 #3. 전에는 지킴이었어요). 직접 확인으로 이름을 넣으라고 해요
        self.assertEqual((left["status"], left["note"]), ("hold", "협찬 문구의 [매장명]에 실제 이름을 넣어 주세요"))
        other = run(cond("disclosure", p), req("붉은솥에서 협찬을 받았어요.\n\n훠궈를 먹었어요.", title="훠궈 후기"))["results"][0]
        self.assertEqual(other["status"], "missing")              # 문구가 다르면 그대로 고칠 것이에요

    def test_many_name_slots_stay_fast(self):
        """이름 자리가 많은 문구로 서버가 오래 멈추지 않아요 (이름 자리 셋부터는 글자 그대로 찾아요)."""
        import time
        phrase = "[매장명]" * 8 + "협찬"
        started = time.perf_counter()
        engine.phrase_spans("가" * 20000, phrase)
        engine.phrase_spans("가" * 20000, "[매장명][매장명]협찬")     # 둘까지는 이름과 맞춰요
        self.assertLess(time.perf_counter() - started, 1)

    def test_name_slot_spelling_is_held_not_kept(self):
        """2026-12-10: 표기 "[출판사명]"을 글자 그대로 쓴 글이 "썼어요"(지킴)가 됐어요."""
        for text in ("[출판사명]의 교재예요.", "한입출판의 교재예요."):
            got = one("exact_phrase", {"allowed": "[출판사명]", "forbidden": []}, req(text, title="교재 후기"))
            self.assertEqual(got["status"], "hold", text)
            self.assertIn("이름", got["note"])
        bad = one("exact_phrase", {"allowed": "[출판사명]", "forbidden": ["한입 출판"]}, req("한입 출판의 교재예요.", title="교재 후기"))
        self.assertEqual(bad["status"], "missing")                # 쓰면 안 되는 표기는 그대로 봐요
