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


if __name__ == "__main__":
    unittest.main()
