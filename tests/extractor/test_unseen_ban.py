"""처음 보는 말투의 지어낸 가이드 묶음(samples/unseen)으로 AI 금지 판단을 재요 (2026-12-04). 실행: python -m unittest tests.extractor.test_unseen_ban

AI를 부르지 않아요: 가이드 문장만 보는 코드 규칙의 숫자예요 (AI가 뽑은 항목까지 보는 안전망은 tests/extractor/test_ai_ban.py에서 봐요).
묶음은 규칙을 모르는 채로 지은 가이드 36개예요. 금지 13개 가운데 처음에는 1개만 맞혔어요.
묶음에서 놓친 말을 더한 뒤 11개예요. 그래서 이 숫자는 이제 "처음 보는 말투"의 숫자가 아니에요.
"""
import json
import unittest
from pathlib import Path

from packages.extractor import extract as ex

UNSEEN = Path(__file__).resolve().parents[2] / "samples" / "unseen"
TRUTH = json.loads((UNSEEN / "truth.json").read_text(encoding="utf-8"))
# 알려진 놓침: 막는 말이 AI를 말한 문장의 다음 문장에 있는데, 앞을 가리키는 말이 "그걸로"예요 ("그걸로 쓴 글은 사양하겠습니다")
# 2026-12-04 밤에 다음 문장을 보게 해서 하나가 줄었어요
KNOWN_MISSES = {"u35"}


class UnseenBan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guides = {n: (UNSEEN / f"{n}.md").read_text(encoding="utf-8") for n in TRUTH}
        cls.got = {n: ex.ai_ban(guide) for n, guide in cls.guides.items()}
        cls.want = {n for n, t in TRUTH.items() if t["ai_text_ban"]}

    def test_the_bundle_is_the_one_we_measured(self):
        self.assertEqual((len(TRUTH), len(self.want)), (36, 13))
        self.assertEqual(sum(bool(t["ai_mention_lines"]) for t in TRUTH.values()), 8)       # 금지가 아닌데 AI 얘기가 있는 가이드

    def test_no_guide_is_called_a_ban_by_mistake(self):
        """상품의 AI 기능, AI 검색, AI를 써도 된다는 말, 그림만 막는 말은 금지가 아니에요."""
        self.assertEqual({n for n, b in self.got.items() if b["banned"]} - self.want, set())

    def test_bans_found_and_the_ones_we_still_miss(self):
        self.assertEqual(self.want - {n for n, b in self.got.items() if b["banned"]}, KNOWN_MISSES)

    def test_the_reason_shown_is_the_line_that_bans(self):
        for n in sorted(self.want - KNOWN_MISSES):
            quotes = self.got[n]["quotes"]
            self.assertTrue(quotes, n)
            for q in quotes:
                self.assertEqual(self.guides[n][q["start"]:q["end"]], q["text"], n)                # 가이드에 있는 글자 그대로
            self.assertTrue(any(q["text"].strip() in line for q in quotes for line in TRUTH[n]["ai_ban_lines"]), n)


if __name__ == "__main__":
    unittest.main()
