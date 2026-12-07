"""처음 보는 말투의 지어낸 가이드 묶음(samples/unseen)으로 "사고 나서 돌려받는 캠페인" 표시를 재요 (2026-12-04). 실행: python -m unittest tests.checker.test_unseen_payback

AI를 부르지 않아요: 낱말 규칙(packages/checker/phrases.py의 payback)만의 숫자예요.
묶음은 규칙을 모르는 채로 지은 가이드 36개예요. 놓치는 가이드는 "알려진 놓침"으로 적어 둬요: 낱말을 더해서 숫자가 달라지면 이 목록도 같이 고쳐요.
"""
import json
import unittest
from pathlib import Path

from packages.extractor import extract as ex
from packages.checker import engine

UNSEEN = Path(__file__).resolve().parents[2] / "samples" / "unseen"
TRUTH = json.loads((UNSEEN / "truth.json").read_text(encoding="utf-8"))
# 알려진 놓침: "페이백·돌려받·환급·캐시백"이라는 말 없이 풀어 썼어요 ("결제하신 금액을 계좌로 돌려드립니다", "상품값을 입금해 줌", "결제액과 같은 포인트 지급")
KNOWN_MISSES = {"u02", "u06", "u17", "u24", "u29", "u36"}


class UnseenPayback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docs = {n: ex.build((UNSEEN / f"{n}.md").read_text(encoding="utf-8"), {"campaign_type": None, "conditions": []})[0] for n in TRUTH}
        cls.flagged = {n for n, doc in docs.items() if engine.payback_quotes(doc["conditions"])}
        cls.want = {n for n, t in TRUTH.items() if t["payback"]}

    def test_the_bundle_is_the_one_we_measured(self):
        self.assertEqual((len(TRUTH), len(self.want)), (36, 9))
        self.assertEqual(sum(bool(t["payback_decoy_lines"]) for t in TRUTH.values()), 7)      # 돌려받는 방식이 아닌데 헷갈리는 줄이 있는 가이드

    def test_no_guide_is_flagged_by_mistake(self):
        """"페이백 해당 없음", "환급 절차도 없습니다", 빌린 제품 반납, 보증금·예약금을 돌려받는 줄은 돌려받는 캠페인이 아니에요."""
        self.assertEqual(self.flagged - self.want, set())

    def test_found_and_the_ones_we_still_miss(self):
        self.assertEqual(self.want - self.flagged, KNOWN_MISSES)


if __name__ == "__main__":
    unittest.main()
