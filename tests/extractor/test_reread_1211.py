"""품질 점검 7회차(2026-12-11): 같은 가이드도 AI가 읽을 때마다 놓치는 것이 달라서, 가이드 줄의 모양으로 코드가 읽는 것. AI를 부르지 않아요.
가이드·가게·상품 이름과 문장은 모두 지어낸 것이에요."""
import unittest

from tests.extractor.test_quality_1210 import NOTE_GUIDE, build, said


def of(doc: dict, kind: str) -> list[dict]:
    return [c for c in doc["conditions"] if c["type"] == kind]


CHIP_GUIDE = """캠페인 미션
키워드
12장 이상
지도 첨부
1200자 이상

추가 안내사항
- 등록 기간을 지켜 주세요

1. 제목 앞쪽에 가게 이름을 적어 주세요
2. 주문 페이지 주소를 넣어 주세요
주문 : https://example.invalid/order/42
3. 가게 가는 길과 지도를 같이 보여 주세요
4. 글 끝에 아래 해시태그도 달아 주세요
#달빛동카페#달빛역카페#노을빛라떼
"""


class FieldShapes(unittest.TestCase):
    def test_keyword_rows_keep_spaces_and_split_commas(self):
        guide = NOTE_GUIDE.replace("달빛역카페\n이슬결카페\n달빛동디저트", "달빛 역 카페\n보습, 촉촉\n이슬결카페")
        (kw,) = [c for c in of(build(guide)[0], "keyword_count") if c.get("source") == "rule"]
        self.assertEqual(kw["params"]["keywords"], ["달빛 역 카페", "보습", "촉촉", "이슬결카페"])

    def test_a_link_mission_becomes_a_link(self):
        guide = NOTE_GUIDE.replace("- 지도 첨부\n", "- 지도 첨부\n- 링크 삽입\n")
        self.assertEqual([c["params"] for c in of(build(guide)[0], "link")], [{"min": 1, "url": None}])

    def test_chip_map_hashtag_line_and_address_line(self):
        doc, _ = build(CHIP_GUIDE)
        self.assertEqual([c["params"] for c in of(doc, "map")], [{"position": None}])
        self.assertEqual([c["params"] for c in of(doc, "link")], [{"min": 1, "url": "https://example.invalid/order/42"}])
        self.assertEqual([c["params"] for c in of(doc, "hashtag")], [{"tags": ["#달빛동카페", "#달빛역카페", "#노을빛라떼"], "pick": "each"}])

    def test_a_tag_list_to_choose_from_is_not_all_tags(self):
        for ask in ("해시태그는 아래에서 3개 이상 달아 주세요", "해시태그 중 2개를 골라 주세요", "해시태그 예시예요", "추천 해시태그"):
            doc, _ = build(f"{ask}\n#달빛동카페#달빛역카페#노을빛라떼\n")
            self.assertEqual([c for c in of(doc, "hashtag") if c["params"].get("tags")], [], ask)


class OneMap(unittest.TestCase):
    """AI가 지도를 주소 없는 링크로 읽거나, 두 개로 읽거나, 가이드에 없는 "하단"을 붙여도 지도는 하나예요."""

    def test_a_map_link_becomes_the_map_and_maps_merge(self):
        doc, _ = build(CHIP_GUIDE, said("link", "지도 첨부", min=1), said("map", "가게 가는 길과 지도를 같이 보여 주세요", position="bottom"))
        (m,) = of(doc, "map")
        self.assertEqual(m["params"], {"position": None})
        self.assertEqual(len(m.get("extra_quotes", [])), 1)
        self.assertEqual(of(doc, "link")[0]["params"]["url"], "https://example.invalid/order/42")

    def test_bottom_only_when_the_quoted_line_says_so(self):
        guide = CHIP_GUIDE.replace("3. 가게 가는 길과 지도를 같이 보여 주세요", "3. 지도는 글 하단에 붙여 주세요")
        doc, _ = build(guide, said("map", "지도는 글 하단에 붙여 주세요", position=""))
        self.assertEqual([c["params"]["position"] for c in of(doc, "map")], ["bottom"])


class ConveyAndNameSlot(unittest.TestCase):
    """2026-12-11 카티 결정: "…강조"·"…어필"·"…소개" 줄은 판단 항목, 제목의 이름 자리 줄은 코드가 제목 항목 하나로."""

    def test_a_line_to_emphasize_is_a_judgment(self):
        guide = "★ 첫 방문 손님 10% 할인 혜택 강조\n- 노을빛 라떼가 동네에서 인기라는 점을 어필\n- \"달빛 세트\" 문구를 넣어 강조해 주세요\n"
        doc, _ = build(guide, said("required_phrase", "★ 첫 방문 손님 10% 할인 혜택 강조", phrase="첫 방문 손님 10% 할인 혜택", scope="body"),
                       said("required_phrase", "- 노을빛 라떼가 동네에서 인기라는 점을 어필", phrase="노을빛 라떼가 동네에서 인기", scope="body"),
                       said("required_phrase", "- \"달빛 세트\" 문구를 넣어 강조해 주세요", phrase="달빛 세트", scope="body"))
        kinds = {c["guide_quote"]["text"][:6]: (c["type"], c["countable"]) for c in doc["conditions"]}
        self.assertEqual(kinds["★ 첫 방문"], ("judgment", False))
        self.assertEqual(kinds["- 노을빛 "], ("judgment", False))
        self.assertEqual(kinds['- "달빛 '], ("required_phrase", True))

    def test_a_name_slot_line_is_one_title_item_however_the_ai_read_it(self):
        guide = "1. 제목에 가게명을 꼭 넣어 주세요\n- 제목 앞에 가게명(상품명)과 키워드를 넣어 주세요\n키워드: 달빛역맛집\n"
        line2 = "- 제목 앞에 가게명(상품명)과 키워드를 넣어 주세요"
        readings = ((said("judgment", line2, question="제목에 가게명과 키워드가 있는가"),),
                    (said("title_keyword", line2, keywords=["가게명", "상품명"], pick="each"),),
                    (said("required_phrase", "1. 제목에 가게명을 꼭 넣어 주세요", phrase="가게명", scope="title"),), ())
        for ai in readings:
            doc, _ = build(guide, *ai)
            got = [(c["type"], c["params"]) for c in doc["conditions"] if "제목" in c["label"] or c["type"] in ("title_keyword", "judgment")]
            self.assertEqual(got, [("title_keyword", {"keywords": ["가게명"], "pick": "any"})], ai)

    def test_the_draft_check_looks_for_the_confirmed_name(self):
        from packages.checker import engine
        from packages.draft import draft
        doc, _ = build("1. 제목에 가게명을 꼭 넣어 주세요\n")
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "노을빛백반 점심 후기", "draft_text": "글",
                   "photo_count": 0, "video_count": 0, "has_map": False, "links": [], "hashtags": [], "media": []}
        status = lambda d, title: engine.check(d, {**request, "title": title})["results"][0]["status"]
        self.assertEqual(status(draft.named(doc, "노을빛백반"), "노을빛백반 점심 후기"), "kept")
        self.assertEqual(status(draft.named(doc, "노을빛백반"), "시장 점심 후기"), "missing")
        self.assertEqual(status(draft.named(doc, None), "노을빛백반 점심 후기"), "hold")        # 이름을 모르면 직접 확인


if __name__ == "__main__":
    unittest.main()
