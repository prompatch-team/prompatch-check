"""들어오는 길 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_path

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from packages.reader import reader
from tests.reader.test_reader import Fake, answer, conds, run


class Path(unittest.TestCase):
    def test_search_words_never_come_from_the_ai(self):
        out = run(Fake(answer(title="반찬 여섯 가지 점심")), conditions=conds())
        self.assertEqual(out["search"], {"words": [], "note": reader.NO_WORDS})
        self.assertEqual((out["hypothesis"]["links"]["search"], out["hypothesis"]["grade"]), ("unknown", "tentative"))
        self.assertIn("평일 점심 전에 검색해 볼 거예요.", out["hypothesis"]["sentence"])


if __name__ == "__main__":
    unittest.main()
