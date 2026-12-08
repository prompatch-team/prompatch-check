"""읽을 사람 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_icp

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from packages.reader import reader
from tests.reader.test_reader import GUIDE, Fake, answer, conds, run


class Icp(unittest.TestCase):
    def test_readers_are_not_named_by_age_or_gender(self):
        fake = Fake(answer(title="30대 여성을 위한 시장 백반 맛집"), answer(title="30대 여성을 위한 시장 백반 맛집"))
        out = run(fake)
        self.assertIn("나이·성별", fake.calls[1]["messages"][0]["content"])
        self.assertIsNone(out["click"]["title"]["text"])

    def test_readers_by_age_or_gender_only_when_the_guide_says_so(self):
        """가이드에 없는 나이·성별 말은 막고, 가이드에 적힌 말은 써요 (2026-12-04 카티 결정)."""
        mom = {**answer()["readers"][1], "who": "아이가 있는 집의 주부", "quote": ""}
        fake = Fake(answer(readers=[answer()["readers"][0], mom]), answer(readers=[answer()["readers"][0], mom]))
        out = run(fake)
        self.assertIn("가이드에 없는 나이·성별 말", fake.calls[1]["messages"][0]["content"])
        self.assertEqual([r["who"] for r in out["readers"]], ["근처 직장인"])          # 짐작한 독자는 빼요
        said = GUIDE + "\n- 육아 중인 주부 손님이 많아요.\n"
        out = run(Fake(answer(readers=[answer()["readers"][0], mom])), guide=said)
        self.assertIn("아이가 있는 집의 주부", [r["who"] for r in out["readers"]])     # 가이드에 있으면 써요
        ctx = reader.Ctx(conds(), {"guide_text": "지어낸 가이드"})
        self.assertEqual([reader.who_guess(w, ctx) for w in ("워킹맘", "40대 직장인", "맘에 드는 반찬")], ["워킹맘", "40대", None])


class Score(unittest.TestCase):
    """정답지 견주기(eval/score.py). 정답지 파일이 아니라 이 테스트 안에서만 쓰는 지어낸 값이에요."""
    KEY = {"target_quote": "점심시간이 짧은 근처 직장인", "readers_ok": ["직장인"], "readers_bad": ["찾는 사람"]}

    def person(self, who, source="guess", quote=None, situation=""):
        return {"who": who, "situation": situation, "source": source, "quote": quote}

    def test_counts(self):
        from packages.reader.subengines.icp.eval import score
        readers = [self.person("근처 직장인", "guide", "점심시간이 짧은 근처 직장인"),        # 맞음, 근거 맞음
                   self.person("백반집을 찾는 사람", "guide", "반찬 여섯 가지를 매일 무쳐요."),    # 어디에나 맞음, 근거 틀림
                   self.person("시장 구경 온 사람", situation="회사 다니는 직장인")]              # situation 낱말로 맞음
        self.assertEqual(score.score(readers, self.KEY),
                         {"readers": 3, "first_ok": True, "ok": 2, "bad": 1, "from_guide": 2, "wrong_ground": 1})

    def test_spacing_and_empty(self):
        from packages.reader.subengines.icp.eval import score
        self.assertTrue(score.has_word(self.person("근처 직 장인"), ["직장인"]))          # 띄어쓰기는 보지 않아요
        self.assertEqual(score.score([], self.KEY)["first_ok"], False)
        self.assertTrue(score.grounded(self.person("x", "guide", "근처 직장인이 많아요"), {"readers_ok": ["직장인"]}))

    def test_missing_key_file(self):
        from pathlib import Path
        from packages.reader.subengines.icp.eval import score
        self.assertIn("정답지가 없어요", score.measure(Path("없는-정답지.json"), Path("."))[0])


class Grounding(unittest.TestCase):
    """인용이 그 사람을 말할 때만 가이드 근거, 어디에나 맞는 사람 빼기 (2026-12-07, #176). 가이드는 지어낸 것이에요."""

    def test_quote_must_be_about_the_reader(self):
        from packages.reader.subengines.icp import checks
        self.assertFalse(checks.about_reader({"who": "빵을 사러 가는 사람"}, "매일 오전에 구운 무화과 깜빠뉴가 대표 메뉴예요."))
        self.assertTrue(checks.about_reader({"who": "수채화를 배우고 싶은 사람"}, "그림을 처음 그리는 분도 따라올 수 있어요."))
        self.assertTrue(checks.about_reader({"who": "근처 직장인"}, "점심시간이 짧은 근처 직장인"))
        self.assertFalse(checks.about_reader({"who": "근처 직장인"}, "조리는 30분 걸려요."))          # 숫자 뒤의 "분"은 사람이 아니에요
        self.assertFalse(checks.about_reader({"who": "빵을 사러 가는 사람", "situation": "갓 구운 빵을 먹고 싶은"},
                                             "오전에 구운 깜빠뉴가 대표 메뉴예요."))                     # situation 꾸밈말은 보지 않아요

    def test_generic_reader(self):
        from packages.reader.subengines.icp import checks
        self.assertTrue(checks.generic({"who": "가벼운 청소기를 찾는 사람"}))
        self.assertFalse(checks.generic({"who": "근처 직장인"}))

    def test_build_downgrades_and_drops(self):
        from packages.reader.subengines.icp import checks
        ctx = reader.Ctx(conds(), {"guide_text": GUIDE})
        side = "반찬 여섯 가지를 매일 아침 새로 무쳐요."
        base = answer()["readers"][0]
        menu_person = {**base, "who": "시장 구경 온 사람", "situation": "장 보러 나온", "quote": side}
        generic = {**base, "who": "백반집을 찾는 사람", "situation": "배고픈", "quote": ""}
        out = checks.build({"readers": [menu_person, generic, base]}, ctx)
        self.assertEqual([(r["who"], r["source"]) for r in out], [("근처 직장인", "guide"), ("시장 구경 온 사람", "guess")])
        only = checks.build({"readers": [generic]}, ctx)
        self.assertEqual([r["who"] for r in only], ["백반집을 찾는 사람"])          # 하나뿐이면 남겨요


if __name__ == "__main__":
    unittest.main()
