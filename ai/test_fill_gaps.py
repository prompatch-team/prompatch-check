"""AI가 놓치거나 섞은 것을 코드가 가이드 원문에서 바로잡고 메우는 단계 (ai/extract.py의 fill_gaps, 2026-12-03 카티 결정).

AI를 한 번 더 부르지 않아요. 가이드는 모두 지어낸 것이에요.
"""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from ai import extract as ex

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "contracts" / "conditions.schema.json").read_text(encoding="utf-8"))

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

    def test_a_section_without_a_next_heading_stops_after_a_few_lines(self):
        guide = "영수증 리뷰\n" + "".join(f"- {i}번째 안내예요.\n" for i in range(40))
        ((start, end),) = ex.other_review_spans(ex._guide_lines(guide))
        self.assertEqual(guide[start:end].count("\n"), ex.SECTION_MAX_LINES)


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
    """협찬 표시와 글자 수 항목이 하나도 없을 때만, 코드가 블로그 부분의 줄에서 찾아 만들어요 (source: rule)."""

    def test_disclosure_from_the_guide_line_when_the_ai_gave_none(self):
        doc, _ = build(GUIDE, said("photo_count", "사진은 12장 이상 넣어 주세요", "사진 12장", min=12))
        made = [c for c in doc["conditions"] if c.get("source") == "rule"]
        self.assertEqual([(c["type"], c["label"], c["params"]) for c in made],
                         [("length", "1,200자 이상", {"min": 1200, "count_spaces": False}),
                          ("disclosure", "협찬 표시 (글 맨 위)", {"phrase": None, "position": "top"})])
        self.assertEqual(made[1]["guide_quote"]["text"], "- 글 맨 위에 공정위 문구를 넣어 주세요")          # 블로그 부분의 줄
        self.assertEqual(GUIDE[made[1]["guide_quote"]["start"]:made[1]["guide_quote"]["end"]], made[1]["guide_quote"]["text"])

    def test_place_only_when_the_guide_says_it(self):
        doc, _ = build("안내\n- 공정위 문구를 꼭 넣어 주세요\n")
        (c,) = doc["conditions"]
        self.assertEqual((c["type"], c["label"], c["params"]), ("disclosure", "협찬 표시", {"phrase": None, "position": None}))

    def test_a_banner_line_becomes_a_banner_item_that_is_never_something_to_fix(self):
        """배너는 그림이라 글자로 셀 수 없어요. 코드가 읽는 배너 문장과 같은 모양으로 만들어서, 점검에서 "고칠 것"으로 나오지 않아요."""
        from be import engine
        for guide in ("안내\n공정위 배너\n배너를 함께 올려 주세요\n", "안내\n배너를 내려받아 글 맨 위에 붙여 주세요\n- 공정위 문구도 적어 주세요\n"):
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

    def test_nothing_is_made_when_an_item_is_already_there(self):
        doc, _ = build(GUIDE, said("disclosure", "글 맨 위에 공정위 문구를 넣어 주세요", "협찬 문구", position="top"),
                       said("length", "본문은 띄어쓰기 빼고 1,200자 이상 써 주세요", "1,200자", min=1200, count_spaces="no"))
        self.assertEqual([c for c in doc["conditions"] if c.get("source") == "rule"], [])

    def test_the_other_review_part_is_never_the_source(self):
        guide = "안내\n- 사진 10장 이상\n방문 리뷰\n- 공정위 문구를 맨 위에 넣어 주세요\n- 500자 이상\n"
        doc, _ = build(guide)
        self.assertEqual(doc["conditions"], [])

    def test_small_numbers_and_guides_without_a_line_make_nothing(self):
        self.assertEqual(build("안내\n- 한 줄 평 30자 이상\n- 사진 10장 이상\n")[0]["conditions"], [])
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
                          ("자동으로 확인하기 어려운 부분 (쓰면 안 되는 말)", "- 과장 표현은 쓰지 말아 주세요"),
                          ("자동으로 확인하기 어려운 부분", "- 사진을 넉넉히 넣어 주세요")])           # 값이 빈 것이 아니면 이름을 붙이지 않아요
        self.assertTrue(all(c["params"].get("unverified") and c["type"] == "judgment" for c in doc["conditions"]))

    def test_the_kind_comes_from_a_fixed_list_never_from_what_the_ai_wrote(self):
        doc, _ = build("안내\n- 제목에 키워드를 넣어 주세요\n", {"type": "<b>엉뚱한 종류</b>", "label": "x", "quote": "제목에 키워드를 넣어 주세요"})
        self.assertEqual([c["label"] for c in doc["conditions"]], [ex.NOTICE_LABEL])


if __name__ == "__main__":
    unittest.main()
