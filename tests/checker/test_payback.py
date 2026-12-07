"""사고 나서 돌려받는 캠페인 (2026-12-03 카티 결정 20·21·22). 실행: python -m unittest tests.checker.test_payback

- 돌려받는 표시는 코드가 낱말로 알아봐요 (packages/checker/phrases.py의 payback). AI에 묻지 않아요.
- 켜지면 글의 "직접 샀다"는 말을 막지 않고 "직접 볼 것"(원칙 점검 p11)으로 알려요.
- 가이드 문장과 글은 모두 지어낸 것이에요.
"""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from packages.extractor import extract as ex
from packages.checker import engine, phrases

ROOT = Path(__file__).resolve().parents[2]
RESULT = json.loads((ROOT / "packages/contracts" / "check-result.schema.json").read_text(encoding="utf-8"))
CONDITIONS = json.loads((ROOT / "packages/contracts" / "conditions.schema.json").read_text(encoding="utf-8"))

GUIDE = """달빛국수 체험단 안내
진행 방식
먼저 매장에서 결제한 뒤 후기를 올리면 결제 금액을 포인트로 페이백해 드려요.
- 본문 1,000자 이상
"""


def request(text: str, title: str | None = None) -> dict:
    return {"version": "0.4", "input_mode": "html", "counts_source": "parsed", "title": title, "draft_text": text,
            "photo_count": None, "video_count": None, "has_map": None, "links": [], "hashtags": [], "media": []}


def cut(text: str, s: dict) -> str:
    return text[s["start"]:s["end"]]


class Words(unittest.TestCase):
    def test_lines_that_say_the_money_comes_back(self):
        for line in ("결제 금액을 포인트로 페이백해 드려요", "쓴 돈의 절반을 돌려받는 체험단이에요", "페이백 5,000P",
                     # 2026-12-04: 낱말 둘을 더했어요
                     "후기를 올리면 구매 금액을 환급해 드려요", "결제 금액 100% 캐시백", "환급 금액: 12,000원",
                     # 앞에 조건이 붙은 줄은 돌려받는 방식의 불이익 안내예요. 빼지 않아요
                     "기한 안에 후기를 올리지 않으면 환급되지 않아요", "미작성 시 페이백 불가", "후기를 지울 경우 캐시백은 지급되지 않습니다",
                     # 제품을 사고 그 값을 돌려받는 줄은 그대로예요
                     "제품을 직접 구매한 뒤 구매 금액을 돌려받는 방식이에요", "보증금은 없고 결제 금액은 전액 페이백"):
            self.assertTrue(phrases.payback(line), line)

    def test_a_field_whose_value_is_none_is_not_a_payback(self):
        # 검증 전인 규칙이에요: 잘못 잡은 가이드 하나를 보고 만들었어요 (packages/checker/phrases.py의 주석)
        for line in ("포인트 페이백: 없음", "페이백 - 없음", "페이백 없음", "돌려받기 없음"):
            self.assertFalse(phrases.payback(line), line)
        for line in ("제품을 제공해 드려요", "", None, 3):
            self.assertFalse(phrases.payback(line), line)

    def test_lines_that_say_there_is_no_payback(self):
        """2026-12-04: "없음" 말고도 돌려받는 방식이 아니라고 하는 꼴 (지어낸 줄)."""
        for line in ("페이백은 제공되지 않습니다", "포인트 페이백 해당 없음", "페이백: X", "캐시백 X", "환급 여부: 없음", "환급 해당 사항 없음",
                     "페이백 미제공", "이 캠페인은 페이백이 없어요", "구매 금액은 돌려받지 않아요", "캐시백은 따로 지급하지 않습니다", "페이백 : 불가",
                     "따로 결제하실 것은 없어요. 그래서 환급 절차도 없습니다."):
            self.assertFalse(phrases.payback(line), line)

    def test_a_borrowed_product_or_a_deposit_coming_back_is_not_a_payback(self):
        """2026-12-04: 빌린 제품을 업체가 돌려받는 줄, 보증금·예약금을 돌려받는 줄은 사고 나서 돌려받는 방식이 아니에요."""
        for line in ("체험이 끝나면 제품은 업체가 다시 돌려받아요", "대여 기간 뒤 기기를 돌려받습니다", "샘플은 촬영 후 돌려받을 예정이에요",
                     "노쇼가 없으면 보증금은 전액 환급돼요", "예약금 10,000원은 방문 뒤 돌려받아요", "예치금 환급은 7일 안에 돼요"):
            self.assertFalse(phrases.payback(line), line)

    def test_words_that_say_i_bought_it_myself(self):
        for text in ("직접 구매했어요", "직접 샀어요", "직접 사서 써 봤어요", "제 돈으로 샀어요", "내 돈으로 산", "제 돈 주고 먹었어요",
                     "돈 주고 산 보람", "사비로 다녀왔어요", "자비로 결제"):
            self.assertTrue(phrases.BOUGHT.search(text), text)
        # "구매 후기"·"구매 리뷰"는 직접 샀다는 말이 아니에요 (2026-12-04 카티 결정). 내돈내산은 대가 부정 말이에요 (여기 규칙이 아니에요)
        for text in ("직접 가 봤어요", "제공받아 썼어요", "내돈내산", "솔직한 구매 후기", "구매 리뷰", "달빛국수 구매후기"):
            self.assertFalse(phrases.BOUGHT.search(text), text)


class GuideItem(unittest.TestCase):
    """가이드를 읽는 코드가 돌려받는 줄을 "원고 밖" 항목으로 실어요 (형식에 칸을 더하지 않아요)."""

    def test_the_payback_line_becomes_an_outside_item_made_by_code(self):
        doc, _ = ex.build(GUIDE, {"campaign_type": "체험", "conditions": []})
        self.assertEqual([e.message for e in Draft202012Validator(CONDITIONS).iter_errors(doc)], [])
        (c,) = [c for c in doc["conditions"] if c["label"] == ex.PAYBACK_LABEL]
        self.assertEqual((c["type"], c["countable"], c["source"]), ("outside_draft", False, "rule"))
        self.assertEqual(c["guide_quote"]["text"], "먼저 매장에서 결제한 뒤 후기를 올리면 결제 금액을 포인트로 페이백해 드려요.")
        self.assertEqual(GUIDE[c["guide_quote"]["start"]:c["guide_quote"]["end"]], c["guide_quote"]["text"])
        self.assertEqual(engine.payback_quotes(doc["conditions"]), [c["guide_quote"]])

    def test_the_fuller_sentence_is_quoted_rather_than_the_field_name(self):
        doc, _ = ex.build("페이백\n페이백 5,000P\n쓴 돈의 일부를 포인트로 돌려받는 체험단이에요.\n", {"conditions": []})
        self.assertEqual([c["guide_quote"]["text"] for c in doc["conditions"]], ["쓴 돈의 일부를 포인트로 돌려받는 체험단이에요."])

    def test_no_item_without_the_words_or_when_the_value_is_none(self):
        for guide in ("달빛국수 체험단 안내\n- 본문 1,000자 이상\n", "제공 내역\n포인트 페이백: 없음\n- 사진 10장 이상\n",
                      "제공 내역\n페이백은 제공되지 않습니다\n- 사진 10장 이상\n", "대여 안내\n체험이 끝나면 제품은 업체가 다시 돌려받아요\n- 사진 10장 이상\n"):
            doc, _ = ex.build(guide, {"conditions": []})
            self.assertEqual(engine.payback_quotes(doc["conditions"]), [])
            self.assertFalse(any(c["label"] == ex.PAYBACK_LABEL for c in doc["conditions"]))

    def test_no_second_item_when_the_ai_already_quoted_the_line(self):
        said = {"type": "outside_draft", "label": "포인트 지급", "what": "기간",
                "quote": "먼저 매장에서 결제한 뒤 후기를 올리면 결제 금액을 포인트로 페이백해 드려요."}
        doc, _ = ex.build(GUIDE, {"conditions": [said]})
        self.assertEqual([c["label"] for c in doc["conditions"] if c["type"] == "outside_draft"], ["포인트 지급"])
        self.assertEqual(len(engine.payback_quotes(doc["conditions"])), 1)


class BoughtMyself(unittest.TestCase):
    """원칙 점검 p11: 돌려받는 캠페인의 글에 직접 샀다는 말이 있으면 "직접 볼 것". 막지 않아요."""

    def check(self, guide: str, text: str, title: str | None = None) -> dict:
        doc, _ = ex.build(guide, {"conditions": []})
        out = engine.check(doc, request(text, title))
        self.assertEqual([e.message for e in Draft202012Validator(RESULT).iter_errors(out)], [])
        return out

    def test_hold_with_the_places_when_the_campaign_pays_back(self):
        text = "달빛국수에서 직접 구매했어요.\n국물이 진했어요.\n제 돈으로 먹은 만큼 솔직하게 써요."
        out = self.check(GUIDE, text, title="달빛국수 직접 구매 후기")
        (p,) = [p for p in out["principles"] if p["rule_id"] == "p11"]
        self.assertEqual((p["status"], p["label"]), ("hold", "직접 샀다는 말"))
        self.assertIn("가이드에 사고 나서 돌려받는다는 안내가 있어요", p["note"])
        self.assertIn("3곳", p["note"])
        self.assertIn("직접 봐 주세요", p["note"])
        self.assertIn("공정위는 돌려받는 글도 협찬 표시를 하라고 안내해요", p["note"])
        self.assertIn("구매대금을 환급받는 경우", p["basis"])
        self.assertIn("우리 기준", p["note"] + p["basis"])
        self.assertEqual([s.get("field", "body") for s in p["draft_spans"]], ["title", "body", "body"])
        self.assertEqual([cut(text, s) for s in p["draft_spans"][1:]], ["직접 구매", "제 돈으로"])
        for word in ("보장", "상위노출", "위반", "불법", "처벌", "안 돼요"):     # 단정하는 말은 쓰지 않아요
            self.assertNotIn(word, p["note"])

    def test_nothing_when_the_campaign_does_not_pay_back_or_the_words_are_absent(self):
        plain = "달빛국수 체험단 안내\n- 본문 1,000자 이상\n"
        for guide, text in ((plain, "직접 구매했어요."), ("제공 내역\n포인트 페이백: 없음\n", "직접 구매했어요."), (GUIDE, "국물이 진했어요.")):
            self.assertNotIn("p11", [p["rule_id"] for p in self.check(guide, text)["principles"]])

    def test_it_never_counts_as_something_to_fix(self):
        out = self.check(GUIDE, "직접 구매했어요.")
        self.assertNotIn("p11", [p["rule_id"] for p in out["principles"] if p["status"] == "missing"])


if __name__ == "__main__":
    unittest.main()
