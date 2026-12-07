"""끝까지 읽기 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_order

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from packages.reader import reader
from tests.reader.test_reader import Fake, answer, run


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


if __name__ == "__main__":
    unittest.main()
