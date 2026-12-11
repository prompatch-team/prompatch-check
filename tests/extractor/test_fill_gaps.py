"""AI가 놓치거나 섞은 것을 코드가 가이드 원문에서 바로잡고 메우는 단계 (packages/extractor/extract.py의 fill_gaps, 2026-12-03 카티 결정).

AI를 한 번 더 부르지 않아요. 가이드는 모두 지어낸 것이에요.
"""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from packages.extractor import extract as ex

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "packages/contracts" / "conditions.schema.json").read_text(encoding="utf-8"))

GUIDE = """달빛국수 체험단 안내
블로그 리뷰
- 본문은 띄어쓰기 빼고 1,200자 이상 써 주세요
- 사진은 12장 이상 넣어 주세요
- 글 맨 위에 공정위 문구를 넣어 주세요
방문 리뷰
- 사진 2장 이상
- 40자 이상 한 줄 평
- 방문 리뷰에도 공정위 문구를 맨 위에 넣어 주세요
유의 사항
- 방문 뒤 7일 안에 올려 주세요
"""


def said(kind: str, quote: str, label: str = "조건", **fields) -> dict:
    return {"type": kind, "label": label, "quote": quote, **fields}


def build(guide: str, *conds) -> tuple[dict, list]:
    doc, dropped = ex.build(guide, {"campaign_type": "체험", "conditions": list(conds)})
    assert [e.message for e in Draft202012Validator(SCHEMA).iter_errors(doc)] == []
    return doc, dropped


def kinds(doc: dict) -> list[tuple]:
    return [(c["type"], c["label"]) for c in doc["conditions"]]


class OtherReviews(unittest.TestCase):
    """블로그 글이 아닌 부분(방문 리뷰·영수증 리뷰 등)의 조건은 블로그 원고로 세지 않아요. 지우지 않고 "원고 밖"으로 옮겨요."""

    def test_section_runs_from_its_heading_to_the_next_heading(self):
        lines = ex._guide_lines(GUIDE)
        ((start, end),) = ex.other_review_spans(lines)
        self.assertEqual(GUIDE[start:end].split("\n")[0], "방문 리뷰")
        self.assertTrue(GUIDE[start:end].endswith("방문 리뷰에도 공정위 문구를 맨 위에 넣어 주세요"))      # "유의 사항" 앞에서 끝나요

    def test_conditions_of_the_other_review_move_outside_the_draft(self):
        doc, dropped = build(GUIDE,
                             said("length", "본문은 띄어쓰기 빼고 1,200자 이상 써 주세요", "1,200자 이상", min=1200),
                             said("photo_count", "사진은 12장 이상 넣어 주세요", "사진 12장", min=12),
                             said("disclosure", "글 맨 위에 공정위 문구를 넣어 주세요", "협찬 문구", position="top"),
                             said("photo_count", "사진 2장 이상", "방문 리뷰 사진 2장", min=2),
                             said("length", "40자 이상 한 줄 평", "방문 리뷰 40자", min=40),
                             said("disclosure", "방문 리뷰에도 공정위 문구를 맨 위에 넣어 주세요", "방문 리뷰 협찬 문구", position="top"),
                             said("outside_draft", "방문 뒤 7일 안에 올려 주세요", "기한", what="기간"))
        self.assertEqual(dropped, [])
        self.assertEqual(kinds(doc), [("length", "1,200자 이상"), ("photo_count", "사진 12장"), ("disclosure", "협찬 문구"),
                                      ("outside_draft", "방문 리뷰 사진 2장"), ("outside_draft", "방문 리뷰 40자"),
                                      ("outside_draft", "방문 리뷰 협찬 문구"), ("outside_draft", "기한")])
        # 기준이 같은 조건이 방문 리뷰 쪽에 먼저 나와도 블로그 조건이 대신 버려지지 않아요 (옮긴 뒤에 겹친 것을 정리해요)
        swapped, dropped = build("방문 리뷰\n- 사진 5장 이상\n블로그 리뷰\n- 사진은 5장 이상 넣어 주세요\n",
                                 said("photo_count", "사진 5장 이상", "방문 사진", min=5), said("photo_count", "사진은 5장 이상 넣어 주세요", "블로그 사진", min=5))
        self.assertEqual((kinds(swapped), dropped), ([("outside_draft", "방문 사진"), ("photo_count", "블로그 사진")], []))
        moved = doc["conditions"][3]
        self.assertEqual((moved["countable"], moved["params"]), (False, {"what": "방문 리뷰 사진 2장"}))
        self.assertEqual(moved["guide_quote"]["text"], "사진 2장 이상")                                   # 가이드 문장은 그대로 달려 있어요

    def test_a_line_that_names_only_the_other_review_moves_too(self):
        guide = "안내\n- 영수증 리뷰는 사진 3장 이상 올려 주세요\n- 영수증 리뷰와 블로그 글 모두 사진 5장 이상 넣어 주세요\n- 방문 후기는 솔직하게 써 주세요\n"
        doc, _ = build(guide, said("photo_count", "영수증 리뷰는 사진 3장 이상 올려 주세요", "영수증 사진", min=3),
                       said("photo_count", "영수증 리뷰와 블로그 글 모두 사진 5장 이상 넣어 주세요", "사진 5장", min=5),
                       said("judgment", "방문 후기는 솔직하게 써 주세요", "솔직하게", question="솔직하게 썼는가"))
        self.assertEqual(kinds(doc), [("outside_draft", "영수증 사진"), ("photo_count", "사진 5장"), ("judgment", "솔직하게")])

    def test_a_sentence_or_a_list_item_is_not_a_heading(self):
        guide = "안내\n- 방문 리뷰 올리기\n방문 리뷰도 함께 써 주세요.\n블로그와 방문 리뷰\n- 본문 1,000자 이상\n"
        self.assertEqual(ex.other_review_spans(ex._guide_lines(guide)), [])
        doc, _ = build(guide, said("length", "본문 1,000자 이상", "1,000자", min=1000))
        self.assertEqual(kinds(doc), [("length", "1,000자")])

    def test_a_part_whose_end_is_not_clear_is_not_a_part(self):
        """2026-12-04 카티 결정: 애매하면 블로그 조건으로 남겨요. 다음 제목 줄도 가이드의 끝도 몇 줄 안에 안 나오면 부분으로 보지 않아요."""
        long = "영수증 리뷰\n" + "".join(f"- {i}번째 안내예요.\n" for i in range(40))
        self.assertEqual(ex.other_review_spans(ex._guide_lines(long)), [])
        guide = "영수증 리뷰\n" + "".join(f"영수증은 {i}번 창구에서 받아요.\n" for i in range(14)) + "본문은 1,000자 이상 써 주세요.\n"
        doc, _ = build(guide, said("length", "본문은 1,000자 이상 써 주세요.", "1,000자", min=1000))
        self.assertEqual(kinds(doc), [("length", "1,000자")])                                             # 조용히 "원고 밖"으로 가지 않아요
        # 가이드가 몇 줄 안에 끝나면 거기까지가 부분이에요
        short = "안내\n- 본문 1,000자 이상\n영수증 리뷰\n- 사진 2장 이상\n- 50자 이상\n"
        ((start, end),) = ex.other_review_spans(ex._guide_lines(short))
        self.assertEqual(short[start:end], "영수증 리뷰\n- 사진 2장 이상\n- 50자 이상")

    def test_a_blog_heading_with_a_mark_ends_the_part(self):
        """글머리표(■)가 붙은 블로그 제목 줄에서도 부분이 끝나요. 그 밑의 블로그 조건이 "원고 밖"으로 가지 않아요."""
        guide = "방문자 리뷰\n- 영수증을 인증해 주세요\n- 사진 2장 이상\n■ 블로그 리뷰\n- 본문은 1,000자 이상 써 주세요\n- 사진은 10장 이상 넣어 주세요\n"
        doc, _ = build(guide, said("photo_count", "사진 2장 이상", "방문 사진", min=2),
                       said("length", "본문은 1,000자 이상 써 주세요", "1,000자", min=1000), said("photo_count", "사진은 10장 이상 넣어 주세요", "사진 10장", min=10))
        self.assertEqual(kinds(doc), [("outside_draft", "방문 사진"), ("length", "1,000자"), ("photo_count", "사진 10장")])
        for head in ("▶ 유의 사항", "[블로그 글 안내]", "2) 원고 작성"):
            with self.subTest(head=head):
                g = f"방문자 리뷰\n- 사진 2장 이상\n{head}\n- 본문은 1,000자 이상 써 주세요\n"
                doc, _ = build(g, said("length", "본문은 1,000자 이상 써 주세요", "1,000자", min=1000))
                self.assertEqual(kinds(doc)[0], ("length", "1,000자"))

    def test_numbered_headings_split_the_parts_too(self):
        """번호가 붙은 제목 줄도 부분을 나눠요. 다른 리뷰의 글자 수가 블로그 글자 수로 나오지 않아요."""
        guide = ("1. 블로그 리뷰\n- 본문은 1,000자 이상 써 주세요\n2. 영수증 리뷰\n- 300자 이상 써 주세요\n- 사진 3장 이상\n"
                 "3. 유의 사항\n- 사진은 10장 이상 넣어 주세요\n")
        ((start, end),) = ex.other_review_spans(ex._guide_lines(guide))
        self.assertEqual(guide[start:end], "2. 영수증 리뷰\n- 300자 이상 써 주세요\n- 사진 3장 이상")
        doc, _ = build(guide, said("length", "300자 이상 써 주세요", "영수증 300자", min=300), said("photo_count", "사진 3장 이상", "영수증 사진", min=3))
        self.assertEqual(kinds(doc), [("length", "1,000자 이상"), ("outside_draft", "영수증 300자"), ("outside_draft", "영수증 사진")])      # 블로그 글자 수는 블로그 부분에서 메워요
        # 번호 붙은 제목 줄 다음의 번호 줄은 제목 줄 모양이 아니어도 옆 항목이에요. 그 줄부터는 다시 블로그 조건이에요
        siblings = "1) 블로그 후기\n- 사진 10장 이상\n2) 지도 앱 방문자 리뷰\n- 100자 이상, 사진 1장 이상\n3) 가격은 글에 적지 말아 주세요\n4) 본문은 1,000자 이상 써 주세요\n"
        ((start, end),) = ex.other_review_spans(ex._guide_lines(siblings))
        self.assertEqual(siblings[start:end], "2) 지도 앱 방문자 리뷰\n- 100자 이상, 사진 1장 이상")
        emoji = "👉 방문자 리뷰 한 줄\n영수증으로 방문자 리뷰를 남겨 주세요.\n사진 1장이면 충분해요.\n👉 마감은 방문 뒤 7일이에요\n"
        ((start, end),) = ex.other_review_spans(ex._guide_lines(emoji))
        self.assertTrue(emoji[start:end].endswith("사진 1장이면 충분해요."))
        for mark in ("①", "■", "1)"):
            other = "②" if mark == "①" else mark.replace("1", "2")
            g = f"{mark} 방문자 리뷰\n- 100자 이상\n{other} 블로그 리뷰\n- 본문은 1,000자 이상 써 주세요\n"
            with self.subTest(mark=mark):
                self.assertEqual(len(ex.other_review_spans(ex._guide_lines(g))), 1)
                self.assertEqual(kinds(build(g, said("length", "100자 이상", "방문 100자", min=100))[0]),
                                 [("outside_draft", "방문 100자"), ("length", "1,000자 이상")])

    def test_one_item_of_a_list_is_not_a_heading(self):
        """목록의 한 항목이 다른 리뷰를 말해도, 그 밑의 항목들까지 그 리뷰의 조건으로 보지 않아요."""
        for guide in ("안내\n- 영수증 리뷰 필수\n- 본문은 1,000자 이상 써 주세요\n- 사진은 10장 이상 넣어 주세요\n",
                      "안내\n1. 영수증 리뷰 필수\n2. 본문은 1,000자 이상 써 주세요\n3. 사진은 10장 이상 넣어 주세요\n"):
            with self.subTest(guide=guide):
                self.assertEqual(ex.other_review_spans(ex._guide_lines(guide)), [])
                doc, _ = build(guide, said("length", "본문은 1,000자 이상 써 주세요", "1,000자", min=1000))
                self.assertEqual(kinds(doc), [("length", "1,000자")])
        # 줄이 다른 리뷰와 본문을 같이 말하면 블로그 조건으로 남겨요
        both = "안내\n- 방문자 리뷰와 본문 모두 사진 5장 이상 넣어 주세요\n"
        self.assertEqual(kinds(build(both, said("photo_count", "방문자 리뷰와 본문 모두 사진 5장 이상 넣어 주세요", "사진 5장", min=5))[0]), [("photo_count", "사진 5장")])


class DisclosurePhrase(unittest.TestCase):
    """"꼭 넣을 문구"로 나온 협찬 문구는 협찬 표시로 바로잡아요. 자리 말이 있으면 담고, 예로 든 문구는 글자 그대로 요구하지 않아요."""

    def one(self, line: str, phrase: str, **fields) -> dict:
        doc, _ = build(f"안내\n{line}\n- 사진 10장 이상\n", said("required_phrase", line, "문구", phrase=phrase, **fields))
        return next(c for c in doc["conditions"] if c["label"] == "문구")

    def test_exact_wording_with_a_place(self):
        c = self.one("글 첫 줄에 “달빛국수에서 식사권을 제공받아 썼어요”라고 적어 주세요", "달빛국수에서 식사권을 제공받아 썼어요")
        self.assertEqual((c["type"], c["countable"]), ("disclosure", True))
        self.assertEqual(c["params"], {"phrase": "달빛국수에서 식사권을 제공받아 썼어요", "position": "top"})

    def test_an_example_wording_is_not_required_letter_for_letter(self):
        for line in ("공정위 문구를 상단에 넣어 주세요 (ex : 식사권을 제공받아 쓴 글이에요)",
                     "공정위 문구 넣기. 예) 식사권을 제공받아 쓴 글이에요",
                     "‘식사권을 제공받아 쓴 글이에요’ 등 협찬 사실을 적어 주세요"):
            with self.subTest(line=line):
                c = self.one(line, "식사권을 제공받아 쓴 글이에요")
                self.assertEqual((c["type"], c["params"]["phrase"]), ("disclosure", None))
        self.assertEqual(self.one("공정위 문구를 상단에 넣어 주세요 (ex : 식사권을 제공받아 쓴 글이에요)", "식사권을 제공받아 쓴 글이에요")["params"]["position"], "top")
        self.assertIsNone(self.one("글 끝에 ‘식사권을 제공받아 쓴 글이에요’라고 적어 주세요", "식사권을 제공받아 쓴 글이에요")["params"]["position"])

    def test_other_required_phrases_stay(self):
        self.assertEqual(self.one("본문에 ‘달빛국수 본점’이라고 적어 주세요", "달빛국수 본점")["type"], "required_phrase")
        self.assertEqual(self.one("제목에 [협찬]을 넣어 주세요", "[협찬]", scope="title")["type"], "required_phrase")     # 제목 문구는 그대로

    def test_no_second_disclosure_from_the_same_line(self):
        line = "글 첫 줄에 “식사권을 제공받아 쓴 글이에요”라고 적어 주세요"
        doc, dropped = build(f"안내\n{line}\n", said("disclosure", line, "협찬 표시", phrase="식사권을 제공받아 쓴 글이에요", position="top"),
                             said("required_phrase", line, "문구", phrase="식사권을 제공받아 쓴 글이에요"))
        self.assertEqual(kinds(doc), [("disclosure", "협찬 표시")])
        self.assertEqual([d["code"] for d in dropped], [ex.DUPLICATE])


class Fill(unittest.TestCase):
    """협찬 표시와 글자 수 항목이 하나도 없을 때만, 코드가 블로그 부분의 줄에서 찾아 만들어요 (source: rule).
    사진 수·키워드 횟수·링크는 조건이 여럿 든 줄에서만 메워요."""

    def test_disclosure_from_the_guide_line_when_the_ai_gave_none(self):
        doc, _ = build(GUIDE, said("photo_count", "사진은 12장 이상 넣어 주세요", "사진 12장", min=12))
        made = [c for c in doc["conditions"] if c.get("source") == "rule"]
        self.assertEqual([(c["type"], c["label"], c["params"]) for c in made],
                         [("length", "1,200자 이상", {"min": 1200, "count_spaces": False}),
                          ("disclosure", "협찬 표시 (글 맨 위)", {"phrase": None, "position": "top"})])
        self.assertEqual(made[1]["guide_quote"]["text"], "- 글 맨 위에 공정위 문구를 넣어 주세요")          # 블로그 부분의 줄
        self.assertEqual(GUIDE[made[1]["guide_quote"]["start"]:made[1]["guide_quote"]["end"]], made[1]["guide_quote"]["text"])

    def test_disclosure_asked_in_other_words(self):
        """협찬·광고 문구라는 말 없이 "지원받은 글이라는 사실을 밝혀 주세요"라고 한 줄도 협찬 표시를 하라는 줄이에요 (2026-12-04 밤).
        AI가 그 줄을 문구 없는 "꼭 넣을 문구"로 내서 버렸으면, 같은 줄의 "직접 봐 주세요" 안내는 내지 않아요."""
        line = "- 업체에서 지원받은 글이라는 사실을 꼭 밝혀 주세요"
        doc, _ = build(f"안내\n- 사진 8장 이상\n{line}\n", said("required_phrase", line, "협찬 문장", phrase=""))
        self.assertEqual([(c["type"], c["params"]) for c in doc["conditions"] if c["type"] != "photo_count"],
                         [("disclosure", {"phrase": None, "position": None})])
        for told_not in ("- 다른 가게 광고 문구는 넣지 마세요", "- 협찬받은 사실은 따로 밝히지 않아도 돼요"):
            with self.subTest(line=told_not):
                doc, _ = build(f"안내\n{told_not}\n")
                self.assertFalse([c for c in doc["conditions"] if c["type"] == "disclosure"])

    def test_a_phrase_that_says_what_was_received_is_a_disclosure(self):
        """협찬·제공 낱말이 없어도 "…을 받아 작성했어요"처럼 대가를 받고 썼다는 문구는 협찬 표시예요. 가이드의 자리 말도 담아요."""
        line = '- 글 첫 줄에 "가게에서 이용권을 받아 작성한 글이에요"를 넣어 주세요'
        doc, _ = build(f"안내\n{line}\n", said("required_phrase", line, "첫 줄 문구", phrase="가게에서 이용권을 받아 작성한 글이에요"))
        (c,) = doc["conditions"]
        self.assertEqual((c["type"], c["params"]), ("disclosure", {"phrase": "가게에서 이용권을 받아 작성한 글이에요", "position": "top"}))
        line = '- 본문에 "주말에 다녀온 솔직 후기"를 넣어 주세요'
        doc, _ = build(f"안내\n{line}\n", said("required_phrase", line, "문구", phrase="주말에 다녀온 솔직 후기"))
        self.assertEqual([c["type"] for c in doc["conditions"]], ["required_phrase"])

    def test_place_only_when_the_guide_says_it(self):
        doc, _ = build("안내\n- 공정위 문구를 꼭 넣어 주세요\n")
        (c,) = doc["conditions"]
        self.assertEqual((c["type"], c["label"], c["params"]), ("disclosure", "협찬 표시", {"phrase": None, "position": None}))

    def test_a_banner_line_becomes_a_banner_item_that_is_never_something_to_fix(self):
        """배너는 그림이라 글자로 셀 수 없어요. 코드가 읽는 배너 문장과 같은 모양으로 만들어서, 점검에서 "고칠 것"으로 나오지 않아요."""
        from packages.checker import engine
        for guide in ("안내\n공정위 배너\n배너를 함께 올려 주세요\n", "안내\n배너를 내려받아 글 맨 위에 붙여 주세요\n- 공정위 문구(배너)는 필수예요\n"):
            doc, _ = build(guide)
            (c,) = doc["conditions"]
            self.assertEqual((c["type"], c["label"], c["countable"], c["source"]), ("judgment", "협찬 배너 넣기", False, "rule"))
            self.assertEqual(c["params"], {"question": "글 맨 위에 협찬 배너를 넣었는가", "banner": "top"})
            self.assertIn("배너", c["guide_quote"]["text"])
            request = {"version": "0.4", "input_mode": "html", "counts_source": "parsed", "title": "달빛국수 다녀온 후기",
                       "draft_text": "국물이 진했어요.\n면이 쫄깃했어요.", "photo_count": 3, "video_count": 0, "has_map": None,
                       "links": [], "hashtags": [], "media": []}
            self.assertEqual(engine.check(doc, request)["results"][0]["status"], "hold")                       # 배너를 못 찾아도 직접 볼 것
            self.assertEqual(engine.check(doc, {**request, "banner_top": True})["results"][0]["status"], "kept")
        # 글자로 적으라는 줄에서 만든 협찬 표시는 글에 없으면 고칠 것, 있으면 지킴이에요
        doc, _ = build("안내\n- 글 맨 위에 공정위 문구를 넣어 주세요\n")
        self.assertEqual(engine.check(doc, request)["results"][0]["status"], "missing")
        with_words = {**request, "draft_text": "업체에서 식사권을 제공받아 썼어요.\n국물이 진했어요."}
        self.assertEqual(engine.check(doc, with_words)["results"][0]["status"], "kept")

    def test_a_banner_line_and_a_wording_line_make_both_items(self):
        """2026-12-04 카티 결정: 배너 줄과 협찬 문구 줄이 같이 있으면 배너 항목과 협찬 표시 항목을 둘 다 만들어요.
        배너는 직접 볼 것까지이고, 문구는 배너가 있어도 글에 없으면 고칠 것이에요."""
        from packages.checker import engine
        guide = "안내\n- 협찬 배너를 내려받아 글 맨 위에 붙여 주세요\n- 글 첫 줄에 공정위 문구도 적어 주세요\n"
        request = {"version": "0.4", "input_mode": "html", "counts_source": "parsed", "title": "달빛국수 다녀온 후기",
                   "draft_text": "국물이 진했어요.\n면이 쫄깃했어요.", "photo_count": 3, "video_count": 0, "has_map": None,
                   "links": [], "hashtags": [], "media": []}
        with_words = {**request, "draft_text": "업체에서 식사권을 제공받아 썼어요.\n국물이 진했어요."}
        status = lambda doc, req: {r["label"]: r["status"] for r in engine.check(doc, req)["results"]}
        for given in ((), (said("disclosure", "글 첫 줄에 공정위 문구도 적어 주세요", "협찬 표시 (글 맨 위)", position="top"),)):      # AI가 문구 줄만 뽑았어도 같아요
            doc, _ = build(guide, *given)
            self.assertEqual([(c["type"], c["label"], c["guide_quote"]["text"].lstrip("- ")) for c in doc["conditions"]],
                             [("judgment", "협찬 배너 넣기", "협찬 배너를 내려받아 글 맨 위에 붙여 주세요"),
                              ("disclosure", "협찬 표시 (글 맨 위)", "글 첫 줄에 공정위 문구도 적어 주세요")])
            self.assertEqual(status(doc, {**request, "banner_top": True}), {"협찬 배너 넣기": "kept", "협찬 표시 (글 맨 위)": "missing"})
            self.assertEqual(status(doc, {**with_words, "banner_top": True}), {"협찬 배너 넣기": "kept", "협찬 표시 (글 맨 위)": "kept"})
            self.assertEqual(status(doc, request), {"협찬 배너 넣기": "hold", "협찬 표시 (글 맨 위)": "missing"})
            pasted = {**request, "input_mode": "text", "counts_source": "user"}                              # 글만 붙여 넣어 그림을 못 볼 때도 문구는 문구대로 봐요
            self.assertEqual(status(doc, pasted), {"협찬 배너 넣기": "hold", "협찬 표시 (글 맨 위)": "missing"})
        # AI가 배너 줄을 협찬 표시로 읽었으면 그 줄에서 배너 항목을 또 만들지 않아요. 그때는 전처럼 맨 위 배너가 협찬 표시예요
        only = "안내\n- 협찬 배너를 내려받아 글 맨 위에 붙여 주세요\n"
        doc, _ = build(only, said("disclosure", "협찬 배너를 내려받아 글 맨 위에 붙여 주세요", "협찬 표시", position="top"))
        self.assertEqual(kinds(doc), [("disclosure", "협찬 표시")])
        self.assertEqual(status(doc, {**request, "banner_top": True}), {"협찬 표시": "kept"})

    def test_a_banner_item_even_when_the_disclosure_came_from_another_line(self):
        """2026-12-04 밤 카티 결정: 협찬 표시 항목이 다른 줄에서 이미 나왔어도, 배너를 넣으라는 줄이 있으면 배너 항목을 만들어요.
        배너 줄에서 AI가 "꼭 넣을 문구"로 낸 것("체험단 배너 이미지")은 그림이라 배너 항목으로 바꿔요. 어느 쪽도 "고칠 것"으로 나오지 않아요."""
        from packages.checker import engine
        phrase_line, banner_line = '글 맨 위에 "식사를 제공받아 쓴 글입니다" 문장을 넣어 주세요', "그 아래에 체험단 배너 이미지를 삽입해 주세요"
        guide = f"안내\n- {phrase_line}\n- {banner_line}\n"
        told = said("disclosure", phrase_line, "협찬 표시", phrase="식사를 제공받아 쓴 글입니다", position="top")
        request = {"version": "0.4", "input_mode": "html", "counts_source": "parsed", "title": "달빛국수 다녀온 후기",
                   "draft_text": "식사를 제공받아 쓴 글입니다\n국물이 진했어요.", "photo_count": 3, "video_count": 0, "has_map": None,
                   "links": [], "hashtags": [], "media": []}
        for given in ((told,), (told, said("required_phrase", banner_line, "체험단 배너 이미지 삽입", phrase="체험단 배너 이미지"))):
            with self.subTest(given=len(given)):
                doc, _ = build(guide, *given)
                self.assertEqual(sorted(kinds(doc)), [("disclosure", "협찬 표시"), ("judgment", "협찬 배너 넣기")])
                banner = next(c for c in doc["conditions"] if c["type"] == "judgment")
                self.assertEqual((banner["params"], banner["source"]), ({"question": "글 맨 위에 협찬 배너를 넣었는가", "banner": "top"}, "rule"))
                self.assertEqual(banner["guide_quote"]["text"].lstrip("- "), banner_line)
                status = {r["label"]: r["status"] for r in engine.check(doc, request)["results"]}
                self.assertEqual(status, {"협찬 표시": "kept", "협찬 배너 넣기": "hold"})          # 배너 글자가 없다고 고칠 것이 되지 않아요
        # 배너를 넣으라는 줄이 아닌 줄의 "꼭 넣을 문구"는 그대로예요. 배너를 말하는 안내 문장을 넣으라는 문구도요
        doc, _ = build("안내\n- 본문에 '달빛국수 본점'을 꼭 적어 주세요\n", said("required_phrase", "본문에 '달빛국수 본점'을 꼭 적어 주세요", "가게 이름", phrase="달빛국수 본점"))
        self.assertEqual(kinds(doc), [("required_phrase", "가게 이름")])
        told = "사진 아래 문장: 배너에 적힌 차례로 신청하시면 돼요"
        doc, _ = build(f"안내\n- {told}\n", said("required_phrase", told, "사진 아래 안내 문장", phrase="배너에 적힌 차례로 신청하시면 돼요"))
        self.assertEqual(kinds(doc), [("required_phrase", "사진 아래 안내 문장")])

    def test_banners_we_do_not_tell_apart_yet(self):
        """12/10 뒤 할 일 (지금 동작을 적어 둬요): 협찬과 상관없는 배너 줄과 "맨 아래" 배너 줄도 맨 위 협찬 배너 항목으로 만들어요.
        배너 항목은 늘 지킴 아니면 직접 볼 것이라 "고칠 것"으로 나오지는 않아요."""
        for guide in ("안내\n- 가을 행사 배너를 글 끝에 올려 주세요\n", "안내\n- 협찬 배너는 글 맨 아래에 붙여 주세요\n"):
            with self.subTest(guide=guide):
                (c,) = build(guide)[0]["conditions"]
                self.assertEqual((c["type"], c["params"].get("banner")), ("judgment", "top"))

    def test_lines_that_tell_not_to_mark_make_no_item(self):
        """협찬 표기를 하지 말라는 줄과 과장 광고 얘기에서는 협찬 표시 항목을 만들지 않아요. 빠뜨리지 말라는 줄은 하라는 줄이에요."""
        for line in ("협찬 표기는 하지 않으셔도 됩니다", "협찬 문구 없이 자연스럽게 써 주세요", "광고 표기 불필요", "대가성 문구는 넣지 말아 주세요",
                     "과장 광고 문구는 쓰지 말아 주세요", "허위·과장 광고 표시 금지", "광고 문구 사용 금지"):
            with self.subTest(line=line):
                self.assertEqual(build(f"안내\n- {line}\n")[0]["conditions"], [])
        for line in ("협찬 문구 누락 금지", "공정위 문구가 없으면 반려돼요", "협찬 문구를 넣지 않으면 다시 써야 해요", "공정위 표기 필수! 미표기 시 인정 불가",
                     "협찬 문구는 맨 위에, 다른 광고는 넣지 마세요", "광고 표시를 꼭 해 주세요"):
            with self.subTest(line=line):
                self.assertEqual([c["type"] for c in build(f"안내\n- {line}\n")[0]["conditions"]], ["disclosure"])

    def test_a_recommended_length_is_only_something_to_look_at(self):
        """2026-12-04 카티 결정: "권장" 글자 수는 꼭 지킬 숫자로 넣지 않아요. 판단 보류로만 보여 주고, AI에도 묻지 않아요."""
        from packages.checker import engine
        for line in ("본문은 1,500자 이상 권장해요", "권장 분량: 1,500자 이상", "가급적 1,500자 이상 써 주세요", "분량은 1,500자 이상이면 좋겠습니다만 강제는 아닙니다"):
            with self.subTest(line=line):
                doc, _ = build(f"안내\n- {line}\n")
                (c,) = doc["conditions"]
                self.assertEqual((c["type"], c["label"], c["countable"], c["source"]), ("judgment", "글자 수 1,500자 이상 (권장)", False, "rule"))
                self.assertEqual(c["params"], {"question": "권장 글자 수(1,500자 이상)를 채웠는가", "unverified": True})
                self.assertFalse(ex._ai_judgment(c))
                request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "후기", "draft_text": "짧은 글이에요.",
                           "photo_count": 3, "video_count": 0, "has_map": None, "links": [], "hashtags": [], "media": []}
                self.assertEqual(engine.check(doc, request)["results"][0]["status"], "hold")
        # 꼭 지킬 숫자가 따로 있으면 그 숫자를 넣어요. 숫자와 먼 "추천"은 권장으로 보지 않아요
        doc, _ = build("안내\n- 본문은 1,500자 이상 권장해요\n- 최소 800자 이상은 꼭 써 주세요\n")
        self.assertEqual([(c["type"], c["params"].get("min")) for c in doc["conditions"]], [("length", 800)])
        doc, _ = build("안내\n- 사장님 추천 메뉴를 꼭 드셔 보시고 느낀 점을 본문에 1,000자 이상 써 주세요\n")
        self.assertEqual([(c["type"], c["params"].get("min")) for c in doc["conditions"]], [("length", 1000)])
        # 2026-12-04 밤: AI가 권장 줄을 글자 수 항목으로 냈어도 같아요 ("이상"이 없는 꼴도). 권장 말이 없는 줄의 AI 항목은 그대로예요
        for line, n in (("본문은 1,500자 이상 권장해요", 1500), ("권장 분량은 1,200자예요", 1200)):
            with self.subTest(ai_line=line):
                doc, _ = build(f"안내\n- {line}\n", said("length", line, f"{n:,}자 이상", min=n))
                (c,) = doc["conditions"]
                self.assertEqual((c["type"], c["label"], c["countable"], c["source"]), ("judgment", f"글자 수 {n:,}자 이상 (권장)", False, "rule"))
                self.assertEqual(c["params"], {"question": f"권장 글자 수({n:,}자 이상)를 채웠는가", "unverified": True})
        doc, _ = build("안내\n- 본문은 1,500자 이상 써 주세요\n", said("length", "본문은 1,500자 이상 써 주세요", "1,500자 이상", min=1500))
        self.assertEqual([(c["type"], c["params"].get("min")) for c in doc["conditions"]], [("length", 1500)])

    def test_photo_keyword_and_link_the_ai_left_out(self):
        """2026-12-04 카티 결정: 한 줄에 조건이 여럿 든 가이드에서 AI가 사진 수·키워드 횟수·링크를 빠뜨리면 코드가 원문에서 메워요."""
        from packages.checker import engine
        first = "1. 동영상을 포함해서 사진은 12장 이상, 글은 900자 이상 써 주세요"
        second = "2. 제목과 본문에 정해 드린 키워드를 4회 이상 쓰고, 예약 링크를 첨부해 주세요"
        guide = f"달빛국수 체험단 안내\n{first}\n{second}\n"
        doc, _ = build(guide, said("length", first, "900자 이상", min=900))
        self.assertEqual(sorted(((c["type"], c["label"], c["params"], c.get("source"), c["guide_quote"]["text"]) for c in doc["conditions"]),
                                key=lambda item: ("length", "photo_count", "keyword_count", "link").index(item[0])), [
            ("length", "900자 이상", {"min": 900, "count_spaces": None}, None, first[3:]),
            ("photo_count", "사진 12장 이상", {"min": 12, "include_video": True}, "rule", first),
            ("keyword_count", "키워드 4회 이상", {"keywords": [], "min": 4, "pick": "any", "scope": "title_and_body", "free": True}, "rule", second),
            ("link", "링크 넣기", {"min": 1, "url": None}, "rule", second)])
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "후기", "draft_text": "짧은 글이에요.",
                   "photo_count": 3, "video_count": 0, "has_map": None, "links": [], "hashtags": [], "media": []}
        got = {r["label"]: r["status"] for r in engine.check(doc, request)["results"]}
        self.assertEqual(got, {"900자 이상": "missing", "사진 12장 이상": "missing", "키워드 4회 이상": "hold", "링크 넣기": "hold"})     # 키워드는 블로거가 적을 때까지 보류
        self.assertEqual({r["label"]: r["status"] for r in engine.check(doc, {**request, "input_mode": "html", "counts_source": "parsed"})["results"]}["링크 넣기"], "missing")
        # AI가 뽑았으면 만들지 않아요
        doc, _ = build(guide, said("length", first, "900자 이상", min=900), said("photo_count", first, "사진", min=12),
                       said("keyword_count", second, "키워드", keywords=["키워드"], min=4), said("link", second, "링크", min=1))
        self.assertEqual([c for c in doc["conditions"] if c.get("source") == "rule"], [])
        # 이런 줄에서는 만들지 않아요: 무엇이 찍힌 사진인지 말하는 줄, 권장, 지도 링크, 링크를 막는 줄, 배너 줄, 다른 리뷰의 줄,
        # 그리고 조건이 하나뿐인 줄 (AI가 놓친 한 줄짜리 조건은 메우지 않아요)
        for line, never in (("글은 900자 이상, 음식 사진 3장 이상 넣어 주세요", "photo_count"), ("글은 900자 이상, 사진은 10장 이상 권장해요", "photo_count"),
                            ("키워드는 3번 이상 쓰고 지도 링크를 첨부해 주세요", "link"), ("키워드는 3번 이상 쓰고 다른 가게 링크 삽입 금지", "link"),
                            ("글은 900자 이상, 협찬 배너(링크 포함)를 붙여 주세요", "link"), ("영수증 리뷰는 사진 2장 이상, 500자 이상 올려 주세요", "photo_count"),
                            ("글은 900자 이상, 키워드는 5회 이상 권장해요", "keyword_count"), ("사진은 12장 이상 올려 주세요", "photo_count"),
                            ("예약 링크를 첨부해 주세요", "link")):
            with self.subTest(line=line):
                self.assertNotIn(never, [c["type"] for c in build(f"안내\n- {line}\n")[0]["conditions"]])

    def test_nothing_is_made_when_an_item_is_already_there(self):
        doc, _ = build(GUIDE, said("photo_count", "사진은 12장 이상 넣어 주세요", "사진 12장", min=12),
                       said("disclosure", "글 맨 위에 공정위 문구를 넣어 주세요", "협찬 문구", position="top"),
                       said("length", "본문은 띄어쓰기 빼고 1,200자 이상 써 주세요", "1,200자", min=1200, count_spaces="no"))
        self.assertEqual([c for c in doc["conditions"] if c.get("source") == "rule"], [])

    def test_the_other_review_part_is_never_the_source(self):
        guide = "안내\n- 사진 10장 이상\n방문 리뷰\n- 공정위 문구를 맨 위에 넣어 주세요\n- 500자 이상\n"
        doc, _ = build(guide)
        self.assertEqual(doc["conditions"], [])

    def test_small_numbers_and_guides_without_a_line_make_nothing(self):
        self.assertEqual(build("안내\n- 한 줄 평 30자 이상\n- 사진을 넉넉히 넣어 주세요\n")[0]["conditions"], [])
        doc, _ = build("안내\n- 글은 공백 포함 800자 이상\n")
        self.assertEqual([(c["type"], c["params"]) for c in doc["conditions"]], [("length", {"min": 800, "count_spaces": True})])
        doc, _ = build("안내\n- 글은 800자 이상\n")
        self.assertIsNone(doc["conditions"][0]["params"]["count_spaces"])                                  # 가이드가 안 정했으면 비워요


class EmptyValues(unittest.TestCase):
    """값이 비어서 버린 조건은 조용히 버리지 않아요. 가이드 문장을 단 "직접 봐 주세요" 안내에 무슨 조건이었는지도 적어요."""

    def test_notice_says_which_kind_of_condition_it_was(self):
        guide = "안내\n- 제목에 키워드를 넣어 주세요\n- 과장 표현은 쓰지 말아 주세요\n- 사진을 넉넉히 넣어 주세요\n"
        doc, dropped = build(guide, said("title_keyword", "제목에 키워드를 넣어 주세요", "제목 키워드", keywords=[]),
                             said("banned_terms", "과장 표현은 쓰지 말아 주세요", "금지어", terms=[]),
                             said("photo_count", "사진을 넉넉히 넣어 주시기 바랍니다", "사진", min=5))
        self.assertEqual([d["code"] for d in dropped], [ex.SCHEMA_INVALID, ex.SCHEMA_INVALID, ex.QUOTE_NOT_FOUND])
        self.assertEqual([(c["label"], c["guide_quote"]["text"]) for c in doc["conditions"]],
                         [("자동으로 확인하기 어려운 부분 (제목 키워드)", "- 제목에 키워드를 넣어 주세요"),
                          ("쓰면 안 되는 내용", "- 과장 표현은 쓰지 말아 주세요"),      # 막은 낱말이 없는 줄은 글 내용 항목 (2026-12-11)
                          ("자동으로 확인하기 어려운 부분", "- 사진을 넉넉히 넣어 주세요")])           # 값이 빈 것이 아니면 이름을 붙이지 않아요
        self.assertEqual([bool(c["params"].get("unverified")) for c in doc["conditions"]], [True, False, True])
        self.assertTrue(all(c["type"] == "judgment" for c in doc["conditions"]))

    def test_the_kind_comes_from_a_fixed_list_never_from_what_the_ai_wrote(self):
        doc, _ = build("안내\n- 제목에 키워드를 넣어 주세요\n", {"type": "<b>엉뚱한 종류</b>", "label": "x", "quote": "제목에 키워드를 넣어 주세요"})
        self.assertEqual([c["label"] for c in doc["conditions"]], [ex.NOTICE_LABEL])


class SoftLength(unittest.TestCase):
    """권장 글자 수 (2026-12-04 밤): "쯤", "정도", "좋아요", "강제는 아니에요" 같은 말도 권장 말이에요. 숫자 뒤로 더 멀리 보되,
    다른 숫자·문장 끝·쉼표에서 멈추고, 숫자와 권장 말 사이에 "필수"·"꼭"·"써 주셔야" 같은 말이 있으면 꼭 지킬 숫자예요."""

    def kind(self, line: str, n: int) -> str:
        doc, _ = build(f"안내\n{line}\n", said("length", line, f"{n}자", min=n))
        (c,) = doc["conditions"]
        return "soft" if c["type"] == "judgment" and c["params"].get("unverified") else "firm" if c["type"] == "length" else c["type"]

    def test_soft_words(self):
        for line, n in (("- 글은 1,500자쯤 써 주시면 돼요", 1500), ("- 분량은 1,000자 내외로 부탁드려요", 1000),
                        ("- 글 길이는 800자 정도 써 주시면 좋고 정해진 건 없어요", 800),
                        ("- 글자 수는 1,200자 이상 써 주시면 좋아요", 1200)):
            with self.subTest(line=line):
                self.assertEqual(self.kind(line, n), "soft")

    def test_firm_when_a_must_word_comes_first_or_the_soft_word_belongs_elsewhere(self):
        for line, n in (("- 글자 수 1,200자 이상 필수, 더 길면 좋아요", 1200),
                        ("- 본문 1,000자 이상 써 주셔야 하고 사진은 추천 메뉴 위주로 담아 주세요", 1000),
                        ("- 본문은 2,000자 이상이고, 사진은 가게 안팎을 골고루 담아 주세요", 2000),
                        ("- 글자 수 1,300자 이상 (1,800자 정도면 더 좋아요)", 1300)):
            with self.subTest(line=line):
                self.assertEqual(self.kind(line, n), "firm")


if __name__ == "__main__":
    unittest.main()
