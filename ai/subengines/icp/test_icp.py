"""읽을 사람 서브 엔진 테스트. 실행: python -m unittest ai.subengines.icp.test_icp

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 ai/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from ai import reader
from ai.test_reader import GUIDE, Fake, answer, conds, run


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


if __name__ == "__main__":
    unittest.main()
