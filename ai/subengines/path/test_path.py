"""들어오는 길 서브 엔진 테스트. 실행: python -m unittest ai.subengines.path.test_path

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 ai/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from ai import reader
from ai.subengines.__main__ import SAMPLES
from ai.subengines.path import checks, measure
from ai.test_reader import GUIDE, WHO_LINE, Fake, answer, conds, run


class Path(unittest.TestCase):
    def test_search_words_never_come_from_the_ai(self):
        out = run(Fake(answer(title="반찬 여섯 가지 점심")), conditions=conds())
        self.assertEqual(out["search"], {"words": [], "note": reader.NO_WORDS})
        self.assertEqual((out["hypothesis"]["links"]["search"], out["hypothesis"]["grade"]), ("unknown", "tentative"))
        self.assertIn("평일 점심 전에 검색해 볼 거예요.", out["hypothesis"]["sentence"])
        self.assertEqual(checks.ties(out, GUIDE), [])

    def test_ties_link_each_word_to_the_reader_who_shares_its_words(self):
        out = run(Fake(answer()), keywords=["혼밥 점심", "주차 되는 곳"])
        tied = checks.ties(out, GUIDE)
        self.assertEqual([(t["word"], t["source"]) for t in tied], [(w["word"], w["source"]) for w in out["search"]["words"]])   # 새 검색어 없음
        self.assertEqual([(t["reader"], t["reader_by"], t["shared"]) for t in tied],
                         [(1, "guess", ["시장"]), (0, "guide", ["점심"]), (None, None, [])])     # 겹치는 낱말이 없으면 잇지 않아요
        self.assertEqual([(t["time"], t["time_by"]) for t in tied], [("now", "code"), ("now", "code"), ("save", "code")])

    def test_ties_keep_the_guide_sentence_when_the_ai_turned_the_time(self):
        tied = checks.ties(run(Fake(answer(time="save", time_quote=WHO_LINE))), GUIDE)
        self.assertEqual([(t["time"], t["time_by"], t["time_quote"]) for t in tied], [("save", "ai", WHO_LINE)])

    def test_ties_save_for_shipped_products(self):
        tied = checks.ties(run(Fake(answer(meet="ship")), keywords=["혼밥 점심"]), GUIDE)
        self.assertEqual({t["time"] for t in tied}, {"save"})

    def test_measure_gives_a_before_and_an_after_line(self):
        lines = measure.measure(SAMPLES / "answers")
        self.assertEqual([ln.split(":")[0] for ln in lines], ["path 이어짐(고치기 전)", "path 이어짐(고친 뒤)"])


if __name__ == "__main__":
    unittest.main()
