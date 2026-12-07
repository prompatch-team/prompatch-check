"""고를 이유 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_usp

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from tests.reader.test_reader import Fake, answer, run


class Usp(unittest.TestCase):
    def test_a_reason_without_a_guide_sentence_is_a_guess_and_the_hypothesis_is_tentative(self):
        out = run(Fake(answer(reasons=[{"text": "혼자 앉는 자리", "quote": ""}])))
        self.assertEqual((out["reasons"][0]["source"], out["hypothesis"]["grade"]), ("guess", "tentative"))


if __name__ == "__main__":
    unittest.main()
