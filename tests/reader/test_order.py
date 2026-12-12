"""끝까지 읽기 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_order

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import json
import unittest

from packages.reader import reader
from packages.reader.subengines.order import checks, prompt
from tests.reader.test_reader import GUIDE, ROOT, Fake, answer, run

CONDS = ROOT / "samples" / "reader" / "conditions"
FOOD = json.loads((CONDS / "01-visit-food.json").read_text(encoding="utf-8"))        # 1,200자 · 사진 12장 · 지도는 글 하단
CLASS = json.loads((CONDS / "04-online-class.json").read_text(encoding="utf-8"))     # 800자 · 수강 화면 캡처와 완성한 그림 사진


class Order(unittest.TestCase):
    def test_shown_sentences_are_haeyo(self):
        """화면에 보이는 문장은 해요체예요 (2026-12-04 카티 결정). 가설 문장은 코드 틀이 해요체이고, 해요체가 아닌 까닭은 비워요."""
        self.assertIn("해요체", reader.SYSTEM)
        for ok in ("처음 가는 사람이 먼저 궁금해해요", "고를 이유를 보여 줘요.", "볼 거예요. 고를 거예요."):
            self.assertTrue(reader.haeyo(ok), ok)
        for bad in ("위치를 먼저 짚어야 한다", "제형을 보여 줌", "먼저 알려요. 그다음 보여 준다.", "", "핵심 차별점"):
            self.assertFalse(reader.haeyo(bad), bad)
        order = [{"part": "가게 찾아가는 길", "why": "처음 가는 사람이 헤매지 않게 위치를 먼저 짚는다"},
                 {"part": "반찬과 백반", "why": "고를 이유를 보여 줘요"}]
        out = run(Fake(answer(order=order)))
        self.assertEqual([(o["part"], o["why"]) for o in out["read_to_end"]["order"][1:]],
                         [("가게 찾아가는 길", ""), ("반찬과 백반", "고를 이유를 보여 줘요")])
        sentence = out["hypothesis"]["sentence"]
        self.assertTrue(reader.haeyo(sentence), sentence)
        self.assertNotIn("것이다", sentence)
        self.assertNotIn("것이고", sentence)

    def test_no_downside_place_unless_the_guide_asks(self):
        """아쉬운 점 자리는 가이드가 적어 달라고 했을 때만 둬요 (2026-12-12 카티 결정). 좋은 점과 같이 적은 자리는 좋았던 점으로 남겨요."""
        order = [{"part": p, "why": "골라 읽기 쉬워요"} for p in ("자리", "좋았던 점과 아쉬운 점", "아쉬운 점", "마무리")]
        parts = lambda guide: [o["part"] for o in run(Fake(answer(order=order, shape="story")), guide=guide)["read_to_end"]["order"]]
        self.assertFalse([p for p in parts(GUIDE) if "아쉬운" in p])
        self.assertIn("좋았던 점", parts(GUIDE))
        self.assertIn("아쉬운 점", parts(GUIDE + "\n- 아쉬운 점도 적어 주세요."))

    def test_order_follows_guide_size_and_puts_map_last(self):
        """차례 수는 가이드 글자 수·사진 장수의 상한까지예요 (우리 기준). 마지막 자리는 남기고, 글 하단을 정한 지도는 맨 끝이에요 (#179)."""
        names = ["가게 앞", "자리", "지도 안내", "대표 메뉴", "반찬", "먹는 장면", "마무리"]
        out = run(Fake(answer(shape="story", order=[{"part": n, "why": "고를 이유를 보여 줘요"} for n in names])), conditions=FOOD)
        self.assertEqual([o["part"] for o in out["read_to_end"]["order"]], ["협찬 표시", "가게 앞", "자리", "대표 메뉴", "마무리", "지도 안내"])
        self.assertIn(f"{checks.CAP_BY_LENGTH[0][0]:,}자 미만", prompt.RULE)      # 지시와 코드가 같은 숫자예요

    def test_order_off_the_shape_card_becomes_the_industry_order(self):
        """AI가 가이드 문장 없이 업종과 다른 꼴을 고르면 PromReader가 꼴을 바꿔요. 차례도 그 꼴의 업종 차례로 바꾸고 빠진 지도를 더해요."""
        out = run(Fake(answer(shape="criteria", shape_quote="", order=[{"part": "맛", "why": "고를 이유를 보여 줘요"}])), conditions=FOOD)
        shape = next(a for a in out["promreader"]["axes"] if a["axis"] == "shape")
        self.assertEqual((shape["side"], shape["by"]), ("story", "ref"))
        self.assertEqual([o["part"] for o in out["read_to_end"]["order"]], ["협찬 표시", "들어가는 길", "자리", "주문", "계산", "지도"])
        self.assertEqual(out["read_to_end"]["order"][-1]["why"], "가이드가 글 하단에 지도를 넣으라고 했어요")
        self.assertEqual(checks.misfits({"shape": "criteria", "meet": "visit", "order": [{"part": "맛"}]}, reader.Ctx(FOOD, {"guide_text": GUIDE})),
                         ["글 꼴과 어긋남", "분량과 안 맞는 개수", "가이드 자리 빠짐: 지도"])

    def test_closing_part_stays_when_the_map_is_already_last(self):
        """AI가 지도를 맨 끝에 두고 상한을 넘겨도, 지도를 떼어 두고 개수를 맞춰서 정리 자리가 남아요."""
        names = ["가게 앞", "자리", "대표 메뉴", "반찬", "먹는 장면", "정리", "지도 (글 하단)"]
        parts = [{"part": n, "why": ""} for n in names]
        self.assertEqual([o["part"] for o in checks.fit(parts, FOOD)], ["가게 앞", "자리", "대표 메뉴", "정리", "지도 (글 하단)"])

    def test_guide_photo_spots_are_added_before_the_last_part(self):
        """가이드가 넣으라고 한 사진 자리가 차례에 없으면 정리 자리 앞에 더해요. 이미 있으면 그대로예요."""
        parts = [{"part": "수강 화면 캡처와 첫 수업", "why": ""}, {"part": "준비물", "why": ""}, {"part": "전체 정리", "why": ""}]
        self.assertEqual([o["part"] for o in checks.fit(parts, CLASS)], ["수강 화면 캡처와 첫 수업", "준비물", "완성한 그림 사진", "전체 정리"])



if __name__ == "__main__":
    unittest.main()
