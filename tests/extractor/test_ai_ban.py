"""생성형 AI 금지 판단 (packages/extractor/extract.py의 ai_ban). 판단은 이 한 곳에서만 해요 (2026-12-03 카티 결정).
가이드 원문의 문장과 AI가 뽑은 항목 가운데 하나라도 금지면 금지예요 (2026-12-04).

가이드 문장은 모두 지어낸 것이에요. AI를 부르지 않아요.
"""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from packages.draft import draft
from packages.extractor import extract as ex
from tests.extractor.test_extract import said

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "packages/contracts" / "conditions.schema.json").read_text(encoding="utf-8"))

BANNED = (
    "- 생성형 AI는 글 작성에 이용 불가하며, 적발 시 수정을 요청드려요",
    "★ 생성형 AI(챗봇 등)를 활용한 원고가 확인되면 제공 내역 비용이 청구됩니다.",
    "AI로 쓴 후기는 다음 선정이 제한될 수 있어요",
    "챗GPT 같은 인공지능으로 쓴 글은 등록하지 말아 주세요. 확인되면 다음 캠페인에 불이익이 있어요",
    "AI 사용 금지",
    "AI로 쓴 글은 수정 요청이 가능하며 불이익이 있어요",                  # 뒤쪽의 "가능"은 허락이 아니에요
    "AI 작성이 확인되면 재작성 요청 가능, 안 고치면 페널티",
    "AI 사용 시 제재될 가능성이 있고 포인트가 제한돼요",
    # 2026-12-04: 놓치던 꼴
    "금지: AI로 작성한 원고",                                             # 막는 말이 AI보다 앞에 와요
    "원고 작성 시 금지되는 것 - 생성형 AI 사용",
    "생성형 AI를 써서 만든 원고는 인정되지 않습니다.",
    "AI로 작성한 글은 적발 시 다시 써야 해요.",
    "AI 사용은 안 됩니다",
    "AI 사용 가능 여부: 불가",                                            # "가능 여부"는 허락하는 말이 아니에요
    "생성형 AI 사용 가능 여부: 불가",
    "AI 사용은 가능하지만 AI로만 쓴 글은 금지예요.",                        # 앞의 AI 말은 허락, 뒤의 AI 말은 금지
    # 2026-12-04: 지어낸 묶음에서 놓친 말투 (묶음을 본 뒤에 더한 낱말이에요)
    "AI가 써 준 후기는 안 받습니다",
    "챗봇한테 시킨 글 X",
    "인공지능 자동 작성 원고 일절 불가",
    "인공지능이 대신 써 준 글은 접수하지 않습니다.",
    "AI 대필은 받지 않음",
    "생성형 AI로 쓴 티가 나는 글은 반려하고 다시 써 달라고 요청드려요.",
    "AI 글쓰기 도구로 뽑은 문장을 붙여 넣은 글은 검수에서 걸러지며 재작성을 요청드립니다.",
    "생성형 AI 서비스가 만든 문장으로 채운 후기는 약정 위반으로 봅니다.",
    "AI 생성 문장이 섞인 글은 수정 요청 대상입니다.",
    # 2026-12-04 밤: AI라는 말 없이 도구 이름으로 말하는 꼴
    "대필 업체나 자동 생성 프로그램으로 만든 원고는 받지 않아요",
    "글쓰기 도구로 뽑아낸 후기는 반려돼요.",
    # 2026-12-04 밤: 막는 말이 다음 문장(다음 줄까지)에 있고 그 문장이 앞을 가리키거나 주어 없이 바로 막을 때
    "인공지능으로 쓴 글 얘기도 할게요. 그런 글은 다시 써 달라고 해요.",
    "후기를 대신 써 주는 글 생성 툴 얘기를 해 둘게요.\n저희는 받지 않아요.",
    # AI와 상관없는 금지지만 같은 문장 60자 안이라 금지로 봐요. 애매하면 금지 쪽이에요 (12/10 뒤에 좁혀요)
    "AI 사용 여부와 관계없이 다른 블로그 글을 복사하는 것은 금지예요.",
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
    # 2026-12-04: 허락하는 말 검사가 "생성형 AI" 꼴과 "AI 글 작성" 꼴에서도 먹어요
    "생성형 AI 사용은 가능하지만 다른 글을 복사하는 것은 금지예요.",
    "AI 글 작성은 가능하지만 그대로 붙여 넣는 것은 금지예요.",
    "AI 사용 가능 여부: 가능",
    "복사 금지, AI 사용 가능",                                            # 막는 말이 앞에 있어도 AI 말 뒤가 허락이면 아니에요
    "타사 제품 언급 금지 및 AI 이미지 사용",                               # 그림 얘기예요
    # 묶음을 본 뒤에 낱말을 더했어도 이런 줄은 금지가 아니에요
    "AI 자동 추천 기능을 써 보고 느낀 점을 적어 주세요",
    "챗봇 상담 기능이 편리했는지 알려 주세요",
    "반려동물 동반 가능, AI 스피커 체험 포함",
    # 다음 문장의 막는 말이 다른 것을 막을 때, 도구 이름이 상품 기능일 때 (2026-12-04 밤)
    "AI가 만든 추천 메뉴를 먹어 본 소감을 적어 주세요. 가격 언급은 금지예요.",
    "자동 작성 기능이 있는 키보드를 써 보고 느낀 점을 적어 주세요",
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

    def test_items_under_a_heading_that_bans(self):
        """막는 말이 든 제목 줄("금지 사항") 밑의 목록에 AI 말이 있으면 금지예요 (2026-12-04)."""
        got = ex.ai_ban("금지 사항\n- 생성형 AI로 쓴 글\n- 다른 글 복사\n\n작성 안내\n- 사진 10장 이상")
        self.assertEqual([q["text"] for q in got["quotes"]], ["- 생성형 AI로 쓴 글"])
        self.assertTrue(ex.ai_ban("■ 이런 글은 불가\n1) 남의 사진을 쓴 글\n2) 챗GPT로 작성한 글")["banned"])
        self.assertTrue(ex.ai_ban("아래 항목은 금지예요:\n남의 사진\n인공지능으로 쓴 원고")["banned"])           # 글머리표 없는 목록
        for guide in ("- 타사 언급 금지\n- AI로 작성했으면 글 끝에 표시해 주세요",                              # 제목 줄이 아니라 옆 항목이에요
                      "금지 사항\n- AI로 만든 이미지\n- 과장 표현",                                           # 그림만 막아요
                      "금지 사항\n- 과장 표현\n작성 안내\n- AI 사용 가능",                                    # 목록이 끝난 뒤의 줄
                      "금지 사항\n- 과장 표현\n- AI 도구 사용은 괜찮아요"):                                    # 목록 안이어도 허락하는 말이면 아니에요
            with self.subTest(guide=guide):
                self.assertFalse(ex.ai_ban(guide)["banned"])

    def test_an_item_the_ai_named_as_a_ban_is_a_ban_too(self):
        """안전망 (2026-12-04 카티 결정): 가이드 문장 규칙이 놓쳐도 AI가 뽑은 항목의 이름·물음이 금지를 말하면 금지예요. 하나라도 금지면 금지."""
        line = "- 사람이 직접 쓰지 않은 원고는 받지 않아요"                          # AI나 도구 이름이 없어요
        guide = f"리뷰 안내\n- 본문 1,000자 이상\n{line}\n"
        at = guide.index(line)
        item = {"type": "judgment", "label": "생성형 AI 사용 금지", "countable": False, "params": {"question": "직접 썼는가"},
                "guide_quote": {"text": line, "start": at, "end": at + len(line)}}
        self.assertFalse(ex.ai_ban(guide)["banned"])                                  # 문장 규칙만으로는 놓쳐요
        self.assertEqual(ex.ai_ban(guide, [item]), {"banned": True, "quotes": [item["guide_quote"]]})      # 까닭은 그 항목이 가리킨 가이드 문장
        asked = {**item, "label": "직접 작성", "params": {"question": "챗GPT 같은 AI를 쓰지 않고 직접 썼는가"}}
        self.assertTrue(ex.ai_ban(guide, [asked])["banned"])                           # 물음이 말해도 금지예요
        # 2026-12-04 밤 카티 결정: 막는 낱말이 없어도 이름이 "AI로 쓰지 말라"는 부정 꼴이면 금지예요 (AI가 항목 이름을 이렇게 지어요)
        for label in ("AI로 쓴 글이 아닐 것", "챗봇으로 쓰지 않음", "AI 도구 문장을 그대로 붙여 넣지 않음", "AI 생성 문장 없이 사람이 작성",
                      "인공지능으로 쓴 글이 아닌지", "챗GPT가 대신 쓴 글이 아님"):
            with self.subTest(label=label):
                self.assertTrue(ex.ai_ban(guide, [{**item, "label": label}])["banned"])
                self.assertTrue(ex.ai_ban(guide, [{**item, "label": "직접 작성", "params": {"question": label}}])["banned"])
        for not_a_ban in ({**item, "source": "rule"},                                 # 코드가 만든 항목의 이름(틀의 칸 이름)은 보지 않아요
                          {**item, "label": "AI로 만든 이미지 사용 금지"},              # 그림만 막는 항목
                          {**item, "label": "AI 생성 이미지를 넣지 않음"},              # 부정 꼴이어도 그림만 말하면 아니에요
                          {**item, "label": "AI 스피커 후기를 과장 없이 작성"},         # AI가 상품 이름의 일부예요
                          {**item, "label": "AI 추천 기능을 과장하지 않음"},
                          {**item, "label": "AI로 쓴 글도 괜찮음"},                     # 부정하는 말이 없어요
                          {**item, "label": "AI 검색에 실리게 쓰기"}, "엉뚱한 값"):
            with self.subTest(item=not_a_ban):
                self.assertFalse(ex.ai_ban(guide, [not_a_ban])["banned"])
        # 가이드 문장과 항목이 같은 줄을 가리키면 까닭은 한 번만 실어요
        both = "리뷰 안내\n- 생성형 AI 사용 금지\n"
        same = {**item, "guide_quote": {"text": "- 생성형 AI 사용 금지", "start": 6, "end": 20}}
        self.assertEqual(len(ex.ai_ban(both, [same])["quotes"]), 1)

    def test_the_field_is_built_from_the_guide_and_the_items_the_ai_gave(self):
        """조건 목록을 만들 때: AI가 뭐라고 답하든 가이드 문장이 금지면 금지이고, AI가 뽑은 항목이 금지를 말해도 금지예요."""
        guide = "리뷰 안내\n- 본문 1,000자 이상\n- 생성형 AI는 글 작성에 이용 불가\n"
        for raw in ({"campaign_type": None, "conditions": []}, "엉뚱한 답"):
            doc, _ = ex.build(guide, raw)
            self.assertTrue(doc["ai_ban"]["banned"])
            self.assertEqual(doc["ai_ban"]["quotes"][0]["text"], "- 생성형 AI는 글 작성에 이용 불가")
            self.assertEqual([e.message for e in Draft202012Validator(SCHEMA).iter_errors(doc)], [])
        line = "사람이 직접 쓰지 않은 원고는 받지 않으니 꼭 직접 써 주세요"
        quiet = f"리뷰 안내\n- 본문 1,000자 이상\n{line}\n"
        named = said("judgment", line, "생성형 AI 사용 금지", question="AI를 쓰지 않고 직접 썼는가")
        doc, _ = ex.build(quiet, {"campaign_type": None, "conditions": [named]})
        self.assertEqual(doc["ai_ban"], {"banned": True, "quotes": [{"text": line, "start": quiet.index(line), "end": quiet.index(line) + len(line)}]})
        self.assertEqual([e.message for e in Draft202012Validator(SCHEMA).iter_errors(doc)], [])
        doc, _ = ex.build(quiet, {"campaign_type": None, "conditions": []})
        self.assertEqual(doc["ai_ban"], {"banned": False, "quotes": []})
    def test_draft_and_title_requests_leave_out_the_ban_items(self):
        """2026-12-04 밤 카티 결정: 금지 캠페인도 경고를 본 뒤 초안·추천 제목을 만들어요. 그때 AI 금지 항목은 AI 요청에 싣지 않아요.
        알아보는 규칙은 금지 판단의 안전망과 같아요 (named_ban). 다른 항목과 AI가 상품 이름의 일부인 항목은 그대로 가요. AI를 부르지 않아요."""
        def item(cid, kind, label, **params):
            return {"id": cid, "type": kind, "label": label, "countable": kind != "judgment", "params": params,
                    "guide_quote": {"text": label, "start": 0, "end": len(label)}}
        keep = item("c1", "photo_count", "사진 12장 이상", min=12)
        speaker = item("c2", "judgment", "AI 스피커 후기를 과장 없이 작성", question="과장 없이 썼는가")
        bans = [item(f"b{i}", "judgment", label, question=question) for i, (label, question) in enumerate((
            ("AI로 작성한 글이 아닐 것", "생성형 AI로 쓴 티가 나는 글이 아닌가"),
            ("직접 작성", "챗GPT 같은 AI를 쓰지 않고 직접 썼는가"),
            ("생성형 AI 사용 금지", "직접 썼는가")))]
        doc = {"version": "0.4", "platform": None, "campaign_type": "체험", "conditions": [keep, speaker, *bans]}
        self.assertEqual([c["label"] for c in draft.brief(doc)], ["사진 12장 이상", "AI 스피커 후기를 과장 없이 작성"])
        sent = []
        real = draft.call_llm
        draft.call_llm = lambda request: (sent.append(request["messages"][0]["content"]), ({"title": "사진 12장 후기", "blocks": []}, None))[1]
        try:
            draft.suggest_title(doc, {"version": "0.1", "title": "", "text": "사진 12장 후기"})
            draft.call_llm = lambda request: (sent.append(request["messages"][0]["content"]), ({"title": "제목", "blocks": [
                {"kind": "text", "parts": [{"text": "지어낸 문장이에요.", "from": ["example"]}]}]}, None))[1]
            draft.make(doc, None)
        finally:
            draft.call_llm = real
        self.assertEqual(len(sent), 2)                                   # 추천 제목 한 번, 초안 한 번
        for content in sent:
            self.assertIn("사진 12장 이상", content)
            for word in ("AI로 작성한", "챗GPT", "생성형 AI 사용 금지"):
                self.assertNotIn(word, content, word)


if __name__ == "__main__":
    unittest.main()
