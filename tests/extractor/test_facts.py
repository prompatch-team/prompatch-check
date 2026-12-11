"""가이드에 적힌 가게 정보 줄 찾기(packages/extractor/facts.py) 테스트. 실행: python -m unittest tests.extractor.test_facts

AI API를 부르지 않아요. 가이드와 가게 이름은 지어낸 것이에요 (samples/reader/06-visit-facts.md).
"""
import unittest
from pathlib import Path

from packages.extractor import facts

ROOT = Path(__file__).resolve().parents[2]
SKEWER = (ROOT / "samples" / "reader" / "06-visit-facts.md").read_text(encoding="utf-8")


class GuideFacts(unittest.TestCase):
    def test_store_facts_by_kind_without_campaign_admin_lines(self):
        """방문 가능 시간은 영업시간과 따로예요. 모집 기간, 이용권 기한, 본인 부담, 연장·문의, 페널티 줄은 예약 낱말이 있어도 빼요."""
        self.assertEqual([(f["kind"], f["text"]) for f in facts.guide_facts(SKEWER)], [
            ("visit_hours", "체험할 수 있는 시간: 매일 12:00~21:00"),
            ("hours", "운영 시간: 화~일 12:00~23:30 (월요일 쉼)"),
            ("reservation", "예약은 받지 않아요. 금요일 저녁에는 줄을 설 수 있어요."),
            ("address", "은하시 별무리구 달빛로12길 8 (2층)"),
            ("price", "콜키지는 병마다 20,000원"),
        ])

    def test_head_lines_and_writing_asks_are_not_facts(self):
        for line in ("주차 및 예약", "체험할 수 있는 시간", "예약 시 주의할 점:", "본문에 위치와 운영 시간을 소개해 주세요.", "예약은 이 링크로 https://example.invalid/b"):
            self.assertEqual(facts.guide_facts(line), [], line)
        self.assertEqual(facts.guide_facts(None), [])
