"""클릭 서브 엔진 테스트. 실행: python -m unittest ai.subengines.click.test_click

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 ai/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from ai import reader
from ai.test_reader import Fake, answer, conds, run


class Click(unittest.TestCase):
    def test_a_word_three_times_in_the_title_is_sent_back_and_cleaned(self):
        title = "시장 백반 맛집 노을빛백반, 혼밥 백반으로 딱이에요"
        fake = Fake(answer(title=title), answer(title=title))
        out = run(fake, product_name="노을빛백반")
        self.assertIn("'백반'이 세 번 넘게 나와요", fake.calls[1]["messages"][0]["content"])
        text = out["click"]["title"]["text"]
        self.assertEqual(text, reader.EXAMPLE + "시장 백반 맛집 노을빛백반, 혼밥 딱이에요")    # 뒤에 또 나온 낱말을 지우고, 평가 말이라 [예시]
        self.assertIsNone(reader.too_many(text))
        self.assertEqual(reader.too_many("백반 백반 백반집"), "백반")

    def test_evaluation_words_get_the_example_mark_but_keyword_words_do_not(self):
        cleaner = conds("무선 청소기 추천")
        out = run(Fake(answer(title="무선 청소기 추천 바람결 B2 써 본 이야기")), conditions=cleaner, product_name="바람결 B2")
        self.assertFalse(out["click"]["title"]["text"].startswith(reader.EXAMPLE))      # 키워드 속 "추천"은 평가가 아니에요
        out = run(Fake(answer(title="무선 청소기 추천 바람결 B2, 원룸에 제격")), conditions=cleaner, product_name="바람결 B2")
        self.assertTrue(out["click"]["title"]["text"].startswith(reader.EXAMPLE))

    def test_preview_uses_the_guide_sponsor_words_as_they_are(self):
        """가이드 협찬 문구가 분명하면 그 글자 그대로 한 줄, '체험단'만이면 고정 문구 + 가이드 문구로 두 줄을 다 써요 (초안과 같아요)."""
        def with_phrase(phrase):
            c = conds("시장 백반 맛집")
            c["conditions"].append({"id": "c9", "type": "disclosure", "label": "협찬 문구", "countable": True, "params": {"phrase": phrase}})
            return c
        clear = run(Fake(answer()), conditions=with_phrase("노을빛백반에서 식사를 제공받아 썼어요."))["click"]["first_lines"]
        self.assertEqual([(x["text"], x["from"]) for x in clear["lines"]][0], ("노을빛백반에서 식사를 제공받아 썼어요.", "guide"))
        self.assertEqual(len(clear["lines"]), 2)
        fake = Fake(answer())
        vague = run(fake, conditions=with_phrase("체험단 후기"))["click"]["first_lines"]
        self.assertEqual(([x["from"] for x in vague["lines"]], vague["note"]), (["fixed", "guide"], reader.SPONSOR_FULL))
        self.assertIn("네가 쓸 줄 수: 0", fake.calls[0]["messages"][0]["content"])
        copied = run(Fake(answer(first_lines=["업체로부터 식사를 제공받아 작성했어요.", "반찬 여섯 가지가 매일 새로 나와요."])))["click"]["first_lines"]
        self.assertEqual([x["text"] for x in copied["lines"]][1:], ["반찬 여섯 가지가 매일 새로 나와요."])   # AI가 따라 쓴 협찬 줄은 버리고 다음 줄을 써요
        easy = run(Fake(answer(first_lines=["무게가 가벼워 들고 다니기 편해요."])))["click"]["first_lines"]["lines"][-1]["text"]
        self.assertTrue(easy.startswith("[예시]"), easy)   # 평가 말은 [예시]
        for bad in (["바르면 진정돼요."], ["역대급 반찬이에요."], ["반찬이 맛있다."], ["내돈내산 점심이에요."]):
            out = run(Fake(answer(first_lines=bad), answer(first_lines=bad)))["click"]["first_lines"]
            self.assertEqual([x["from"] for x in out["lines"]], ["fixed"], bad)       # 효능·낚시·해요체 아님·대가 부정 줄은 빼요


if __name__ == "__main__":
    unittest.main()
