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


class Score(unittest.TestCase):
    """정답지 견주기(usp/eval/score.py). 정답지 파일이 아니라 이 테스트 안에서만 쓰는 지어낸 값이에요."""
    KEY = {"reasons_ok": ["반찬 여섯"], "reasons_bad": ["맛있는"]}

    def reason(self, text, source="guide", quote=None):
        return {"text": text, "source": source, "quote": quote}

    def test_counts(self):
        from packages.reader.subengines.usp.eval import score
        reasons = [self.reason("매일 새로 무친 반찬", quote="반찬 여섯 가지를 매일 아침 새로 무쳐요."),   # quote 낱말로 맞음
                   self.reason("맛있는 백반", quote="백반이 맛있어요."),                                  # 어디에나 맞음
                   self.reason("혼자 앉는 자리", "guess")]                                             # 근거 없음
        self.assertEqual(score.score(reasons, self.KEY), {"reasons": 3, "first_ok": True, "ok": 1, "bad": 1, "guess": 1})

    def test_spacing_and_empty(self):
        from packages.reader.subengines.usp.eval import score
        self.assertTrue(score.has_word(self.reason("반찬여섯 가지"), ["반찬 여섯"]))           # 띄어쓰기는 보지 않아요
        self.assertEqual(score.score([], self.KEY)["first_ok"], False)

    def test_missing_key_file(self):
        from pathlib import Path
        from packages.reader.subengines.usp.eval import score
        self.assertIn("정답지가 없어요", score.measure(Path("없는-정답지.json"), Path("."))[0])


class ReaderFit(unittest.TestCase):
    """고를 이유를 맨 앞 읽을 사람과 이어지는 차례로 (2026-12-08, #177). 가이드는 지어낸 것이에요."""

    def test_fit_counts_shared_words(self):
        from packages.reader.subengines.usp import checks
        dog = {"who": "반려견과 함께 나가는 사람", "situation": "반려견을 데리고 갈 곳이 필요한", "wants": "테라스에 반려견을 데려가도 되는지"}
        self.assertGreater(checks.fit({"text": "반려견 동반 테라스", "quote": "반려견 동반 테라스가 있어요."}, dog), 0)
        self.assertEqual(checks.fit({"text": "매일 오전 구운 빵", "quote": "매일 오전에 구운 깜빠뉴가 대표 메뉴예요."}, dog), 0)
        self.assertEqual(checks.fit({"text": "아무 이유"}, None), 0)

    def test_reasons_tied_to_the_first_reader_come_first(self):
        """가이드 근거가 있는 이유가 먼저, 그 안에서 맨 앞 읽을 사람과 이어지는 이유가 먼저예요."""
        from packages.reader import reader
        from packages.reader.subengines.usp import checks
        from tests.reader.test_reader import GUIDE, conds
        ctx = reader.Ctx(conds(), {"guide_text": GUIDE})
        side = "반찬 여섯 가지를 매일 아침 새로 무쳐요."
        data = answer(reasons=[{"text": "혼자 앉는 자리", "quote": ""},                 # 근거 없음 → 맨 뒤
                               {"text": "매일 새로 무친 반찬", "quote": side},
                               {"text": "점심시간에 빨리 나오는 백반", "quote": side}])   # 맨 앞 사람("점심시간이 짧은")과 이어짐
        self.assertEqual([r["text"] for r in checks.build(data, ctx)],
                         ["점심시간에 빨리 나오는 백반", "매일 새로 무친 반찬", "혼자 앉는 자리"])


if __name__ == "__main__":
    unittest.main()
