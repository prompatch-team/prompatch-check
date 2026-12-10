"""들어오는 길 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_path

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from packages.reader import reader
from packages.reader.subengines.__main__ import SAMPLES
from packages.reader.subengines.path import checks, measure
from tests.reader.test_reader import GUIDE, WHO_LINE, Fake, answer, conds, run

# 첫 독자의 궁금한 것에 '백반'을 넣어 검색어와 겹치게 해요 (공통 파일 test_reader.py의 가짜 답은 그대로 둬요)
READERS = [{"who": "근처 직장인", "situation": "점심시간이 짧은", "when": "평일 점심 전에", "wants": "백반이 빨리 나오는지",
            "alternative": "근처 다른 백반집", "quote": WHO_LINE},
           {"who": "시장 구경 온 사람", "situation": "장 보러 나온", "when": "주말 낮에", "wants": "혼자 먹기 편한지",
            "alternative": "시장 분식집", "quote": ""}]


class Path(unittest.TestCase):
    def test_search_words_never_come_from_the_ai(self):
        out = run(Fake(answer(title="반찬 여섯 가지 점심")), conditions=conds())
        self.assertEqual(out["search"], {"words": [], "note": reader.NO_WORDS})
        self.assertEqual((out["hypothesis"]["links"]["search"], out["hypothesis"]["grade"]), ("unknown", "tentative"))
        self.assertIn("평일 점심 전에 검색해 볼 거예요.", out["hypothesis"]["sentence"])
        self.assertEqual(checks.ties(out, GUIDE), [])


    def test_ties_link_each_word_to_the_reader_who_shares_its_words(self):
        out = run(Fake(answer(readers=READERS)), keywords=["혼밥 점심", "주차 되는 곳", "시장 구경"])
        tied = checks.ties(out, GUIDE)
        self.assertEqual([(t["word"], t["source"]) for t in tied], [(w["word"], w["source"]) for w in out["search"]["words"]])   # 새 검색어 없음
        self.assertEqual([(t["reader"], t["reader_by"], t["shared"]) for t in tied],
                         [(0, "guide", ["백반"]), (0, "guide", ["점심"]), (None, None, []), (1, "guess", ["시장", "구경"])])   # 겹치는 낱말이 없으면 잇지 않아요
        self.assertEqual([(t["time"], t["time_from"]) for t in tied], [("now", "word"), ("now", "word"), ("now", "card"), ("now", "card")])

    def test_a_word_without_region_or_meal_words_keeps_the_card_time(self):
        out = run(Fake(answer()), keywords=["주차 되는 곳"])     # 검색어 하나로 규칙을 다시 쓰면 저장으로 뒤집혔어요
        card = next(a["side"] for a in out["promreader"]["axes"] if a["axis"] == "time")
        self.assertEqual([(t["word"], t["time"], t["time_from"]) for t in checks.ties(out, GUIDE)][-1], ("주차 되는 곳", card, "card"))
        self.assertEqual(card, "now")

    def test_common_words_alone_do_not_link_a_reader(self):
        result = {"readers": [{"who": "근처 직장인", "situation": "점심시간이 짧은", "wants": "후기에서 주차 되는지", "source": "guess", "quote": None}],
                  "search": {"words": [{"word": "주차장 되는 후기", "source": "blogger"}]}}
        tied = checks.ties(result, GUIDE)
        self.assertEqual([(t["reader"], t["shared"]) for t in tied], [(None, [])])

    def test_ties_keep_the_guide_sentence_when_the_ai_turned_the_time(self):
        tied = checks.ties(run(Fake(answer(time="save", time_quote=WHO_LINE))), GUIDE)
        self.assertEqual([(t["time"], t["time_from"], t["time_quote"]) for t in tied], [("save", "guide", WHO_LINE)])

    def test_ties_save_for_shipped_products(self):
        tied = checks.ties(run(Fake(answer(meet="ship")), keywords=["혼밥 점심"]), GUIDE)
        self.assertEqual({(t["time"], t["time_from"]) for t in tied}, {("save", "card")})

    def test_measure_gives_a_before_and_an_after_line(self):
        lines = measure.measure(SAMPLES / "answers")
        self.assertEqual([ln.split(":")[0] for ln in lines], ["path 이어짐(고치기 전)", "path 이어짐(고친 뒤)"])

    def test_name_slots_are_not_search_words(self):
        """2026-12-10 감사: 가이드의 "매장명", "제품명"(이름 자리)이 검색어로 들어갔어요. 확인한 이름이 있으면 그 이름이에요."""
        doc = {"version": "0.4", "conditions": [{**conds("매장명")["conditions"][0], "params": {"keywords": ["매장명", "제품명"], "pick": "each"}},
                                                {**conds("바닷가숙소")["conditions"][0], "id": "c2"}]}
        words = lambda **req: [w["word"] for w in run(Fake(answer()), conditions=doc, **req)["search"]["words"]]
        self.assertEqual(words(), ["바닷가숙소"])
        self.assertEqual(words(product_name="솔밭호텔"), ["솔밭호텔", "바닷가숙소"])


if __name__ == "__main__":
    unittest.main()
