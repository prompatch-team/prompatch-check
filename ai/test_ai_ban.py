"""생성형 AI 금지 판단 (ai/extract.py의 ai_ban). 판단은 이 한 곳에서만 하고, 가이드 원문의 문장에서 찾아요 (2026-12-03 카티 결정).

가이드 문장은 모두 지어낸 것이에요. AI를 부르지 않아요.
"""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from ai import extract as ex

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "contracts" / "conditions.schema.json").read_text(encoding="utf-8"))

BANNED = (
    "- 생성형 AI는 글 작성에 이용 불가하며, 적발 시 수정을 요청드려요",
    "★ 생성형 AI(챗봇 등)를 활용한 원고가 확인되면 제공 내역 비용이 청구됩니다.",
    "AI로 쓴 후기는 다음 선정이 제한될 수 있어요",
    "챗GPT 같은 인공지능으로 쓴 글은 등록하지 말아 주세요. 확인되면 다음 캠페인에 불이익이 있어요",
    "AI 사용 금지",
    "AI로 쓴 글은 수정 요청이 가능하며 불이익이 있어요",                  # 뒤쪽의 "가능"은 허락이 아니에요
    "AI 작성이 확인되면 재작성 요청 가능, 안 고치면 페널티",
    "AI 사용 시 제재될 가능성이 있고 포인트가 제한돼요",
)
NOT_BANNED = (
    "AI 검색 결과에 인용되도록 질문과 답 형식으로 써 주세요",              # 막는 말이 없어요
    "AI 검색에 잘 실리게 소제목을 달아 주세요. 타 업체 언급 금지",          # 막는 것은 AI가 아니에요
    "AI로 만든 이미지는 사용 금지 (직접 찍은 사진만 올려 주세요)",          # 그림만 막아요. 글 금지가 아니에요
    "AI 스피커 체험단 가이드입니다. 과장 표현 금지",                       # 제품 이름
    "RAIN 우산 체험단: 사용 후기에 타사 제품 언급 금지",                   # 낱말 속의 AI
    "키워드는 본문에 3회 이상, 사진은 10장 이상",
    "AI 도구로 초안을 잡아도 돼요. 과장 표현은 금지예요",                  # 막는 말이 다음 문장에 있어요 (문장 단위로 봐요)
    "생성형 AI를 썼으면 글 끝에 적어 주세요. 타 업체 언급 금지",
    "AI 사용은 가능하지만 과장 표현은 금지",                              # 허락하는 말이 AI 사용 바로 뒤에 붙어요
    "AI 사용 가능, 단 과장 표현 금지",
)


class AiBan(unittest.TestCase):
    def test_sentences_that_ban_writing_with_ai(self):
        for line in BANNED:
            with self.subTest(line=line):
                got = ex.ai_ban(f"리뷰 안내\n{line}\n- 사진 10장 이상")
                self.assertTrue(got["banned"])
                self.assertEqual(len(got["quotes"]), 1)

    def test_lines_that_only_mention_ai_are_not_a_ban(self):
        for line in NOT_BANNED:
            with self.subTest(line=line):
                self.assertEqual(ex.ai_ban(f"리뷰 안내\n{line}\n- 사진 10장 이상"), {"banned": False, "quotes": []})
        self.assertEqual(ex.ai_ban(""), {"banned": False, "quotes": []})

    def test_quote_is_the_guide_sentence_at_its_place(self):
        guide = "리뷰 안내\n- 사진은 10장 이상 올려 주세요. 생성형 AI는 글 작성에 이용 불가해요. 지도도 넣어 주세요.\n- 끝"
        got = ex.ai_ban(guide)
        (q,) = got["quotes"]
        self.assertEqual(q["text"], "생성형 AI는 글 작성에 이용 불가해요.")           # 줄 전체가 아니라 걸린 문장만
        self.assertEqual(guide[q["start"]:q["end"]], q["text"])
        many = "\n".join(f"{i}. 생성형 AI 사용 금지" for i in range(6))
        self.assertEqual(len(ex.ai_ban(many)["quotes"]), ex.MAX_BAN_QUOTES)           # 보여 줄 문장은 3개까지
        long = "생성형 AI 사용 금지 " + "가" * 500
        self.assertLessEqual(len(ex.ai_ban(long)["quotes"][0]["text"]), ex.MAX_QUOTE)

    def test_a_ban_on_ai_pictures_and_text_in_one_line_is_a_ban(self):
        self.assertTrue(ex.ai_ban("- 생성형 AI로 만든 글과 그림은 고쳐 달라고 요청드리고 페널티가 있어요")["banned"])

    def test_the_field_comes_from_the_guide_not_from_the_answer(self):
        """AI가 뭐라고 답하든, AI를 부르지 않았든, 칸은 가이드 문장에서만 나와요. 항목 이름으로 정하지 않아요."""
        guide = "리뷰 안내\n- 본문 1,000자 이상\n- 생성형 AI는 글 작성에 이용 불가\n"
        named = {"type": "judgment", "label": "생성형 AI 사용 금지", "countable": False, "params": {"question": "AI를 쓰지 않았는가"},
                 "guide_quote": {"text": "본문 1,000자 이상"}}
        for raw in ({"campaign_type": None, "conditions": []}, {"campaign_type": None, "conditions": [named]}, "엉뚱한 답"):
            doc, _ = ex.build(guide, raw)
            self.assertTrue(doc["ai_ban"]["banned"])
            self.assertEqual(doc["ai_ban"]["quotes"][0]["text"], "- 생성형 AI는 글 작성에 이용 불가")
            self.assertEqual([e.message for e in Draft202012Validator(SCHEMA).iter_errors(doc)], [])
        doc, _ = ex.build("리뷰 안내\n- 본문 1,000자 이상\n", {"campaign_type": None, "conditions": [named]})
        self.assertEqual(doc["ai_ban"], {"banned": False, "quotes": []})              # 이름만 금지인 항목으로는 금지가 되지 않아요


if __name__ == "__main__":
    unittest.main()
