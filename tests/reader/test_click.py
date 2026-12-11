"""클릭 서브 엔진 테스트. 실행: python -m unittest tests.reader.test_click

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게·제품 이름은 전부 지어낸 것이에요 (samples/reader/).
2026-12-05에 tests/reader/test_reader.py에서 옮겼어요. 가짜 답과 돌리는 함수는 그 파일 것을 같이 써요.
"""
import unittest

from packages.draft import draft
from packages.reader import reader
from packages.reader.subengines.click import checks, prompt
from tests.reader.test_reader import GUIDE, SIDE_LINE, Fake, answer, conds, run


class Click(unittest.TestCase):
    def test_a_word_three_times_in_the_title_is_sent_back_and_cleaned(self):
        title = "시장 백반 맛집 노을빛백반, 혼밥 백반으로 딱이에요"
        fake = Fake(answer(title=title), answer(title=title))
        out = run(fake, product_name="노을빛백반")
        self.assertIn("'백반'이 세 번 넘게 나와요", fake.calls[1]["messages"][0]["content"])
        # 다시 불러도 세 번 넘으면 그 제목을 빼요. 코드가 낱말을 지워서 고치지 않아요 (2026-12-06 밤 카티 결정: 지워서 어색해지는 것보다 빼는 쪽)
        self.assertEqual((out["click"]["title"]["text"], out["click"]["titles"]), (None, []))
        twice = "시장 백반 맛집, 바쁜 점심에 먹어 본 점심 한 상"                             # 두 번은 그대로 둬요 (낱말을 지우면 문장이 깨져요)
        self.assertEqual(run(Fake(answer(title=twice)))["click"]["titles"][0]["text"], twice)
        self.assertEqual(reader.too_many("백반 백반 백반집"), "백반")

    def test_evaluation_words_get_the_example_mark_but_keyword_words_do_not(self):
        cleaner = conds("무선 청소기 추천")
        out = run(Fake(answer(title="무선 청소기 추천 바람결 B2 써 본 이야기")), conditions=cleaner, product_name="바람결 B2")
        self.assertFalse(out["click"]["title"]["text"].startswith(reader.EXAMPLE))      # 키워드 속 "추천"은 평가가 아니에요
        out = run(Fake(answer(title="무선 청소기 추천 바람결 B2, 원룸에 제격")), conditions=cleaner, product_name="바람결 B2")
        self.assertTrue(out["click"]["title"]["text"].startswith(reader.EXAMPLE))

    def test_three_titles_each_with_the_main_keyword_and_the_first_one_is_the_default(self):
        """추천 제목은 셋이고 첫째가 기본이에요 (2026-12-06 밤 카티 결정). 메인 키워드가 빠진 제목은 까닭을 붙여 다시 부르고, 그래도 빠지면 그 제목만 빼요."""
        more = ["점심시간이 짧은 직장인의 시장 백반 맛집", "시장 백반 맛집, 반찬은 매일 바뀔까요?"]
        out = run(Fake(answer(more_titles=more)))["click"]
        self.assertEqual([t["text"] for t in out["titles"]], ["시장 백반 맛집에서 반찬 여섯 가지 점심", *more])
        self.assertEqual(out["title"]["text"], out["titles"][0]["text"])
        bad = answer(more_titles=["점심시간이 짧은 직장인의 백반집", more[1]])
        fake = Fake(bad, bad)
        left = run(fake)["click"]["titles"]
        self.assertIn("title마다 메인 키워드 '시장 백반 맛집'을 글자 그대로 넣어 주세요", fake.calls[1]["messages"][0]["content"])
        self.assertEqual([t["text"] for t in left], ["시장 백반 맛집에서 반찬 여섯 가지 점심", more[1]])
        same = run(Fake(answer(more_titles=["시장 백반 맛집에서 반찬 여섯 가지 점심", more[1], more[0], "시장 백반 맛집 넷째 제목"])))["click"]["titles"]
        self.assertEqual([t["text"] for t in same], ["시장 백반 맛집에서 반찬 여섯 가지 점심", more[0], more[1]])   # 같은 제목은 한 번, 빈 자리는 더 받은 제목으로 채워요 (질문형은 셋째)
        fixed = run(Fake(answer(more_titles=more)), guide=GUIDE + "\n제목 형식: [지역] 가게 이름 후기")["click"]
        self.assertEqual((fixed["titles"], fixed["title"]["locked"]), ([], True))        # 가이드가 제목을 정했으면 추천하지 않아요

    def test_title_keywords_follow_the_guide_and_the_main_keyword_is_enough_otherwise(self):
        """가이드가 제목 키워드를 정했으면 가이드대로 (하나를 고르라고 했으면 하나, 아니면 모두). 제목 키워드 항목이 없으면 본문 키워드의 첫째가 메인이에요."""
        ctx = lambda c, **req: reader.Ctx(c, {"guide_text": GUIDE, **req})
        item = lambda kind, words, **p: {"id": "c1", "type": kind, "label": "키워드", "countable": True, "params": {"keywords": words, **p}}
        doc = lambda *items: {"version": "0.4", "conditions": list(items)}
        self.assertEqual(checks.title_musts(ctx(doc(item("title_keyword", ["시장 백반", "혼밥 점심"], pick="any")))), [["시장 백반", "혼밥 점심"]])
        self.assertEqual(checks.title_musts(ctx(doc(item("title_keyword", ["시장 백반", "혼밥 점심"], pick="each")))), [["시장 백반"], ["혼밥 점심"]])
        body = doc(item("keyword_count", ["시장 백반", "혼밥 점심"], pick="each", scope="body", min=3))
        self.assertEqual(checks.title_musts(ctx(body)), [["시장 백반"]])                 # 본문 키워드뿐이면 첫째가 메인이에요
        self.assertEqual(checks.title_musts(ctx(doc(), keywords=["혼밥 점심"])), [["혼밥 점심"]])   # 가이드에 없으면 블로거가 적은 첫 키워드
        self.assertEqual(checks.title_musts(ctx(doc())), [])
        self.assertIsNone(checks.title_problem("혼밥 점심으로 간 곳", {}, ctx(doc(item("title_keyword", ["시장 백반", "혼밥 점심"], pick="any")))))
        self.assertIn("'시장 백반'", checks.title_problem("혼밥 점심으로 간 곳", {}, ctx(doc(item("title_keyword", ["시장 백반", "혼밥 점심"], pick="each")))))

    def test_when_the_guide_lets_one_of_several_title_keywords_the_retry_lists_them_all(self):
        """가이드가 제목 키워드 여럿 가운데 하나를 고르라고 했으면, 다시 부를 때 고를 수 있는 키워드를 모두 알려 줘요 (2026-12-06 밤 실제 AI 확인)."""
        doc = conds("시장 백반 맛집")
        doc["conditions"] = [{"id": "c8", "type": "title_keyword", "label": "제목 키워드", "countable": True,
                              "params": {"keywords": ["시장 백반 맛집", "노을빛 백반"], "pick": "any"}, "guide_quote": {"text": "제목", "start": 0, "end": 2}}]
        ctx = reader.Ctx(doc, {"guide_text": GUIDE})
        self.assertEqual(checks.title_problem("솥밥 점심 후기", {}, ctx),
                         "title마다 '시장 백반 맛집', '노을빛 백반' 가운데 하나를 글자 그대로 넣어 주세요 (비슷한 말이나 제품 이름으로 바꿔 쓰지 마세요)")
        self.assertIsNone(checks.title_problem("노을빛 백반 점심 후기", {}, ctx))
        # 처음 부를 때도 제목에 꼭 넣을 키워드를 따로 알려 줘요 (<title_keywords>)
        self.assertIn("<title_keywords>\n시장 백반 맛집, 노을빛 백반 (이 가운데 하나)\n</title_keywords>", reader.user_message(ctx))
        self.assertIn("<title_keywords>\n(없음)\n</title_keywords>", reader.user_message(reader.Ctx(doc, {"guide_text": GUIDE + "\n제목 형식: [지역] 가게 이름 후기"})))

    def test_a_sub_keyword_that_is_not_in_the_guide_is_sent_back(self):
        """서브 키워드는 가이드에 있는 말만 (2026-12-06 밤 카티 결정). AI가 서브 키워드라고 적은 말이 가이드에 없으면 다시 부르고, 그래도 있으면 그 제목을 빼요."""
        made_up = answer(title="시장 백반 맛집, 가성비 한식 뷔페 점심", sub_keywords=["가성비 한식 뷔페"])
        fake = Fake(made_up, made_up)
        out = run(fake)["click"]
        self.assertIn("'가성비 한식 뷔페'는 가이드에 없어요", fake.calls[1]["messages"][0]["content"])
        self.assertEqual((out["titles"], out["title"]["text"]), ([], None))
        fine = run(Fake(answer(title="시장 백반 맛집, 반찬 여섯 가지 점심", sub_keywords=["반찬 여섯 가지"])))["click"]["titles"]
        self.assertEqual(len(fine), 1)                                                # 가이드에 있는 말은 서브 키워드로 써도 돼요

    def test_body_change_words_are_blocked_and_felt_change_is_only_marked(self):
        """병·치료·체중·재생·몸 기능·약과 견주는 말은 막고, 써 본 느낌과 생활의 변화는 고칠 자리로 표시만 해요 (2026-12-06 밤 카티 결정)."""
        for bad in ("시장 백반 맛집 한 달 먹고 3kg 감량", "시장 백반 맛집, 약 대신 챙기는 점심", "시장 백반 맛집으로 혈당 수치가 내려간 점심",
                    "시장 백반 맛집, 피부 재생에 좋은 반찬", "시장 백반 맛집으로 위염 예방", "시장 백반 맛집 먹고 체력이 좋아진 이야기"):
            asked = Fake(answer(title=bad), answer(title=bad))
            out = run(asked)["click"]
            self.assertEqual((out["titles"], len(asked.calls)), ([], 2), bad)
        felt = answer(title="시장 백반 맛집, 2주 다니고 달라진 점심시간", guesses=["달라진 점심시간"])
        got = run(Fake(felt))["click"]
        spots = [got["titles"][0]["text"][m["start"]:m["end"]] for m in got["titles"][0]["marks"]]
        self.assertEqual(spots, ["2주", "달라진 점심시간"])
        self.assertTrue(got["title"]["text"].startswith(reader.EXAMPLE))               # 고칠 자리가 있으면 첫 제목은 [예시]로 시작해요

    def test_marks_cover_periods_counts_and_numbers_that_the_guide_does_not_have(self):
        ctx = reader.Ctx(conds("시장 백반 맛집"), {"guide_text": GUIDE, "product_name": "노을빛백반 2호점"})
        spots = lambda text, **data: [text[m["start"]:m["end"]] for m in checks.title_marks(text, data, ctx)]
        self.assertEqual(spots("시장 백반 맛집, 두 번 가 보고 한 달 뒤 또 간 곳"), ["두 번", "한 달"])
        self.assertEqual(spots("노을빛백반 2호점 시장 백반 맛집 3번째 방문"), ["3번"])      # 제품 이름 속 숫자는 가이드가 정한 말이에요
        self.assertEqual(spots("시장 백반 맛집에서 반찬 여섯 가지 점심"), [])
        self.assertEqual(spots("시장 백반 맛집, 든든했던 점심"), ["시장 백반 맛집, 든든했던 점심"])   # 자리를 못 짚은 경험 말은 제목 전체예요
        self.assertEqual(spots("시장 백반 맛집, 속이 편했던 점심", guesses=["속이 편했던", "없는 말"]), ["속이 편했던"])
        priced = run(Fake(answer(title="시장 백반 맛집, 9,000원 정식 3번 먹어 본 점심")))["click"]["titles"][0]
        self.assertEqual((priced["text"], [priced["text"][m["start"]:m["end"]] for m in priced["marks"]]),
                         ("시장 백반 맛집, ○○원 정식 3번 먹어 본 점심", ["3번"]))            # 값은 제품 사실이라 빈칸, 횟수는 고칠 자리

    def test_one_of_the_three_titles_is_a_question_and_a_missing_one_is_only_asked_again(self):
        """추천 제목 셋 가운데 하나는 질문·의문형이에요 (2026-12-06 밤 카티 결정): 가이드에 있는 사실을 물음으로 바꿔요.
        없으면 까닭을 붙여 한 번 다시 부르고, 그래도 없으면 받은 제목을 그대로 써요 (못 넘은 기준으로 적지 않아요)."""
        self.assertIn("more_titles의 마지막 제목만 질문형으로 쓰고", prompt.RULE)
        plain = ["점심시간이 짧은 직장인의 시장 백반 맛집", "반찬이 매일 바뀌는 시장 백반 맛집"]
        asked = [plain[0], "시장 백반 맛집, 반찬 여섯 가지가 매일 바뀔까요?"]
        fake = Fake(answer(more_titles=plain), answer(more_titles=asked))
        out = run(fake)
        self.assertIn("more_titles의 마지막 title은 질문형으로 써 주세요", fake.calls[1]["messages"][0]["content"])
        self.assertEqual(([t["text"] for t in out["click"]["titles"]][-1], out["failed"]), (asked[1], None))
        still = Fake(answer(more_titles=plain), answer(more_titles=plain))
        out = run(still)
        self.assertEqual((len(still.calls), len(out["click"]["titles"]), out["failed"], out["hypothesis"]["links"]["facts"]), (2, 3, None, "ok"))
        ctx = reader.Ctx(conds("시장 백반 맛집"), {"guide_text": GUIDE})
        self.assertEqual(checks.check_question(answer(), ctx), [])                      # 제목 하나뿐인 옛 답은 보지 않아요
        self.assertEqual(checks.check_question(answer(more_titles=asked), ctx), [])
        locked = reader.Ctx(conds("시장 백반 맛집"), {"guide_text": GUIDE + "\n제목 형식: [지역] 가게 이름 후기"})
        self.assertEqual(checks.check_question(answer(more_titles=plain), locked), [])      # 가이드가 제목을 정했으면 묻지 않아요
        # AI가 질문형을 첫째에 써도 코드가 뒤로 보내요: 고르지 않았을 때의 제목은 보통 제목이에요
        first = run(Fake(answer(title=asked[1], more_titles=[plain[0], plain[1]])))["click"]
        self.assertEqual(([t["text"] for t in first["titles"]], first["title"]["text"]), ([plain[0], plain[1], asked[1]], plain[0]))
        # 질문형이 둘 이상이면 하나만 남겨 셋째에 두고 나머지는 보통 제목으로 채워요. 보통 제목이 모자라면 받은 대로 써요 (2026-12-06 밤 카티 결정)
        other = "시장 백반 맛집, 점심에 한 상이 금방 나올까요?"
        texts = lambda **a: [t["text"] for t in run(Fake(answer(**a)))["click"]["titles"]]
        self.assertEqual(texts(title=asked[1], more_titles=[other, plain[0], plain[1]]), [plain[0], plain[1], asked[1]])
        self.assertEqual(texts(title=asked[1], more_titles=[plain[0], other]), [plain[0], other, asked[1]])
        # 질문형도 다른 제목과 같은 검사를 지나요: 메인 키워드가 없으면 빠지고, 가이드에 없는 숫자는 고칠 자리로 표시해요
        out = run(Fake(answer(more_titles=[plain[0], "시장 백반 맛집, 10분이면 한 상이 나올까요?"])))["click"]["titles"]
        self.assertEqual([out[-1]["text"][m["start"]:m["end"]] for m in out[-1]["marks"]], ["10분"])

    def test_four_titles_are_asked_and_a_vague_question_is_dropped(self):
        """AI에는 넷을 받아 셋을 보여 줘요. 숫자도 가이드의 낱말(꼭 넣을 키워드·제품 이름 말고)도 없는 질문형은 빼고
        보통 제목으로 채워요. 보통 제목이 모자라도 쓰지 않고 둘만 보여 줘요 (2026-12-06 밤 카티 결정)."""
        self.assertIn("추천 제목은 네 개야", prompt.RULE)
        plain = ["점심시간이 짧은 직장인의 시장 백반 맛집", "반찬이 매일 바뀌는 시장 백반 맛집"]
        fact, vague = "시장 백반 맛집, 반찬 여섯 가지가 매일 바뀔까요?", "시장 백반 맛집 노을빛백반, 가 보니 어땠을까요?"
        ctx = reader.Ctx(conds("시장 백반 맛집"), {"guide_text": GUIDE, "product_name": "노을빛백반"})
        self.assertEqual([checks.vague_question(t, ctx) for t in (fact, vague, plain[0], "시장 백반 맛집, 10분이면 나올까요?")], [False, True, False, False])
        first = "시장 백반 맛집에서 반찬 여섯 가지 점심"
        texts = lambda *calls: [t["text"] for t in run(Fake(*calls), product_name="노을빛백반")["click"]["titles"]]
        self.assertEqual(texts(answer(more_titles=[*plain, fact])), [first, plain[0], fact])                   # 넷을 받으면 보통 둘과 질문형 하나
        # 두루뭉술한 질문형은 빼고 보통 제목 셋을 보여 줘요. 다시 부르지 않고, 못 넘은 기준으로 적지도 않아요
        fake = Fake(answer(more_titles=[*plain, vague]))
        out = run(fake, product_name="노을빛백반")
        self.assertEqual(([t["text"] for t in out["click"]["titles"]], out["failed"], len(fake.calls)), ([first, *plain], None, 1))
        # 보통 제목이 모자라도 두루뭉술한 질문형은 쓰지 않아요: 둘만 보여 주고 다시 부르지 않아요
        short = Fake(answer(more_titles=[plain[0], vague]))
        self.assertEqual(([t["text"] for t in run(short, product_name="노을빛백반")["click"]["titles"]], len(short.calls)), ([first, plain[0]], 1))
        # 키워드와 제품 이름의 낱말은 가이드에 있어도 사실로 세지 않아요
        self.assertTrue(checks.vague_question("시장 백반 맛집 노을빛백반 백반, 어땠을까요?", ctx))
        self.assertTrue(checks.vague_question("시장 백반 맛집 노을빛백반 한번 볼까요?", ctx))      # "한번"은 숫자가 아니에요
        # 넷 가운데 하나가 걸려도 셋을 채웠으면 다시 부르지 않아요 (걸린 제목만 빠져요)
        one = Fake(answer(more_titles=[plain[0], "점심시간이 짧은 직장인의 백반집", fact]))
        self.assertEqual(([t["text"] for t in run(one, product_name="노을빛백반")["click"]["titles"]], len(one.calls)), ([first, plain[0], fact], 1))

    def test_a_picked_or_edited_title_is_checked_again_by_code(self):
        """둘째·셋째를 고르거나 제목을 직접 고치면 제목 쪽만 코드로 다시 봐요 (2026-12-06 밤 카티 결정): 메인 키워드, 막는 말, 가이드의 금지어."""
        doc = conds("시장 백반 맛집")
        doc["conditions"].append({"id": "c7", "type": "banned_terms", "label": "쓰면 안 되는 말", "countable": True, "params": {"terms": ["최고"]},
                                  "guide_quote": {"text": "최고", "start": 0, "end": 2}})
        ctx = reader.Ctx(doc, {"guide_text": GUIDE, "product_name": "노을빛백반"})
        codes = lambda title, c=ctx: [(x["code"], x["status"]) for x in checks.recheck(title, c)]
        self.assertEqual(codes("시장 백반 맛집에서 반찬 여섯 가지 점심"), [])
        self.assertEqual(codes("노을빛백반 반찬 여섯 가지 점심"), [("keyword", "missing")])
        self.assertIn("제목에 '시장 백반 맛집'이 없어요", checks.recheck("노을빛백반 점심", ctx)[0]["note"])
        self.assertEqual(codes("시장 백반 맛집 내돈내산 후기"), [("denial", "missing")])
        self.assertEqual(codes("시장 백반 맛집, 혈당 수치가 내려간 점심"), [("efficacy", "missing"), ("body", "missing")])
        self.assertEqual(codes("시장 백반 맛집 최고 점심"), [("banned", "missing")])
        loose = reader.Ctx({"version": "0.4", "conditions": []}, {"guide_text": GUIDE, "keywords": ["혼밥 점심"]})
        self.assertEqual(codes("시장에서 먹은 한 끼", loose), [("keyword", "hold")])              # 가이드가 정하지 않은 메인 키워드는 우리 기준이라 직접 볼 것

    def test_preview_uses_the_guide_sponsor_words_as_they_are(self):
        """가이드 협찬 문구가 분명하면 그 글자 그대로 한 줄, '체험단'만이면 고정 문구 + 가이드 문구로 두 줄을 다 써요 (초안과 같아요)."""
        def with_phrase(phrase):
            c = conds("시장 백반 맛집")
            c["conditions"].append({"id": "c9", "type": "disclosure", "label": "협찬 문구", "countable": True, "params": {"phrase": phrase}})
            return c
        clear = run(Fake(answer()), conditions=with_phrase("노을빛백반에서 식사를 제공받아 썼어요."))["click"]["first_lines"]
        self.assertEqual([(x["text"], x["from"]) for x in clear["lines"]][0], ("노을빛백반에서 식사를 제공받아 썼어요.", "guide"))
        self.assertEqual(len(clear["lines"]), 2)
        fake = Fake(answer())
        vague = run(fake, conditions=with_phrase("체험단 후기"))["click"]["first_lines"]
        self.assertEqual(([x["from"] for x in vague["lines"]], vague["note"]), (["fixed", "guide"], reader.SPONSOR_FULL))
        self.assertIn("네가 쓸 줄 수: 0", fake.calls[0]["messages"][0]["content"])
        copied = run(Fake(answer(first_lines=["업체로부터 식사를 제공받아 작성했어요.", "반찬 여섯 가지가 매일 새로 나와요."])))["click"]["first_lines"]
        self.assertEqual([x["text"] for x in copied["lines"]][1:], ["반찬 여섯 가지가 매일 새로 나와요."])   # AI가 따라 쓴 협찬 줄은 버리고 다음 줄을 써요
        easy = run(Fake(answer(first_lines=["무게가 가벼워 들고 다니기 편해요."])))["click"]["first_lines"]["lines"][-1]["text"]
        self.assertTrue(easy.startswith("[예시]"), easy)   # 평가 말은 [예시]
        for bad in (["바르면 진정돼요."], ["역대급 반찬이에요."], ["반찬이 맛있다."], ["내돈내산 점심이에요."]):
            out = run(Fake(answer(first_lines=bad), answer(first_lines=bad)))["click"]["first_lines"]
            self.assertEqual([x["from"] for x in out["lines"]], ["fixed"], bad)       # 효능·낚시·해요체 아님·대가 부정 줄은 빼요


    def test_hypothesis_uses_the_reason_that_fits_the_first_reader_and_keeps_the_time_phrase_whole(self):
        dog = {**answer()["readers"][0], "who": "반려견과 나가는 사람", "situation": "주말에 쉬고 싶은", "alternative": "반려견 동반 가능한 다른 곳",
               "when": "주문 전 제형을 미리 찾아볼 때"}
        reasons = [{"text": "매일 새로 무친 반찬", "quote": ""}, {"text": "반려견 동반 테라스", "quote": ""}]
        out = run(Fake(answer(readers=[dog], reasons=reasons)), keywords=["반려견 나들이"])      # 첫 독자와 이어진 검색어가 있어야 "검색창에"를 써요 (#178)
        sentence = out["hypothesis"]["sentence"]
        self.assertIn("대신 반려견 동반 테라스 때문에", sentence)                       # 첫 독자와 이어지는 이유를 써요
        self.assertEqual([r["text"] for r in out["reasons"]], ["반려견 동반 테라스", "매일 새로 무친 반찬"])   # 차례는 USP가 정해요 (첫 독자와 이어지는 이유 먼저, #177)
        from packages.reader.subengines.usp import checks as usp_checks
        ctx = reader.Ctx(conds(), {"guide_text": GUIDE})
        self.assertEqual(out["reasons"], usp_checks.build(answer(readers=[dog], reasons=reasons), ctx))   # 클릭 엔진은 차례를 바꾸지 않아요
        self.assertIn("미리 찾아볼 때 검색창에", sentence)                              # 떼면 "미리 검색창에"로 깨져서 그대로 둬요
        self.assertIn("평일 점심 전에 검색창에", run(Fake(answer()), keywords=["혼밥 점심"])["hypothesis"]["sentence"])
        ended = {**answer()["readers"][0], "when": "주말 청소 전에 찾아봐요"}
        self.assertIn("주말 청소 전에 검색창에", run(Fake(answer(readers=[ended])), keywords=["혼밥 점심"])["hypothesis"]["sentence"])
        self.assertEqual(run(Fake(answer(reasons=reasons)))["hypothesis"]["sentence"].count("반찬 때문에"), 1)   # 겹치는 말이 없으면 첫째예요

    def test_hypothesis_uses_the_first_reason_even_when_another_reason_fits_the_first_reader(self):
        """가설은 결과의 맨 앞 이유(USP 차례)를 그대로 써요 (2026-12-08 카티 결정). 전에는 첫 독자와 겹치는 근거 없는 이유를 따로 골랐어요."""
        dog = {**answer()["readers"][0], "who": "반려견과 함께 나가는 사람", "situation": "반려견을 데리고 갈 곳이 필요한",
               "wants": "테라스에 반려견을 데려가도 되는지", "alternative": "다른 식당"}
        reasons = [{"text": "매일 새로 무친 반찬", "quote": SIDE_LINE}, {"text": "반려견 동반 테라스", "quote": ""}]
        out = run(Fake(answer(readers=[dog], reasons=reasons)))
        self.assertEqual([(r["text"], r["source"]) for r in out["reasons"]], [("매일 새로 무친 반찬", "guide"), ("반려견 동반 테라스", "guess")])
        self.assertIn("대신 매일 새로 무친 반찬 때문에", out["hypothesis"]["sentence"])   # 맨 앞 이유예요
        self.assertNotIn("테라스 때문에", out["hypothesis"]["sentence"])
        self.assertEqual(out["hypothesis"]["grade"], "holds")       # 등급은 원래 규칙대로예요: 맨 앞 이유에 가이드 근거가 있고 미리보기가 그 이유를 말해요

    def test_a_line_with_the_reason_comes_before_a_bare_call_to_look(self):
        lines = ["궁금하셨다면 아래에서 확인해 보세요.", "반찬 여섯 가지를 매일 새로 무쳐서 나와요."]
        shown = run(Fake(answer(first_lines=lines)))["click"]["first_lines"]["lines"]   # 협찬 줄 다음 남은 줄은 하나예요
        self.assertEqual([x["text"] for x in shown if x["from"] == "guess"], ["반찬 여섯 가지를 매일 새로 무쳐서 나와요."])

    def test_preview_without_the_reason_is_asked_again_then_only_noted(self):
        """#180 (2026-12-08 카티 결정): 협찬 줄 다음 AI 줄에 고를 이유 낱말이 없으면 한 번 다시 불러요. 그래도 없으면 받은 줄을 쓰고 알려요."""
        bare = answer(first_lines=["점심시간이 짧아도 든든히 먹을 수 있어요."])
        fake = Fake(bare)
        out = run(fake)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn(checks.PREVIEW_REASON, fake.calls[1]["messages"][0]["content"])
        self.assertIn("매일 새로 무친 반찬", fake.calls[1]["messages"][0]["content"])
        lines = out["click"]["first_lines"]
        self.assertEqual((lines["lines"][1]["text"], lines["note"]), (reader.EXAMPLE + "점심시간이 짧아도 든든히 먹을 수 있어요.", checks.PREVIEW_REASON_NOTE))
        self.assertIsNone(out["failed"])                                   # 못 넘은 기준으로 세지 않아요
        fixed = run(Fake(bare, answer()))                                   # 다시 받은 줄에 이유가 있으면 알리지 않아요
        self.assertEqual(fixed["click"]["first_lines"]["note"], None)
        self.assertEqual(len(Fake(answer()).calls), 0)
        once = Fake(bare)                                                    # 첫 문단이 잠기면 보지 않아요
        run(once, guide=GUIDE + "\n글 첫 문단에는 가게 이름을 넣어 주세요")
        self.assertEqual(len(once.calls), 1)

    def test_hypothesis_is_tentative_when_the_title_and_preview_tell_another_reason(self):
        """#180: 가설은 첫 독자와 이어지는 이유를 그대로 대고, 제목·미리보기가 그 이유를 말하지 않으면 "임시"로 낮춰요."""
        holds = run(Fake(answer()), keywords=["혼밥 점심"])["hypothesis"]
        self.assertEqual(holds["grade"], "holds")
        off = run(Fake(answer(title="시장 백반 맛집 점심 후기", first_lines=["점심시간이 짧아도 든든히 먹을 수 있어요."])), keywords=["혼밥 점심"])
        self.assertEqual(off["hypothesis"]["grade"], "tentative")
        self.assertIn("근처 직장인", off["hypothesis"]["sentence"])                    # 첫 독자
        self.assertIn("매일 새로 무친 반찬 때문에", off["hypothesis"]["sentence"])     # 첫 독자와 이어지는 이유는 그대로

    def test_a_cut_off_hypothesis_is_written_again_without_the_time_phrase(self):
        """#180: 때(when)의 끝말이 검색 말과 부딪혀 "…를 검색창에"로 끊기면 때를 빼고 다시 써요."""
        cut = {**answer()["readers"][0], "when": "반찬 종류를"}
        sentence = run(Fake(answer(readers=[cut])))["hypothesis"]["sentence"]
        self.assertIsNotNone(sentence)
        self.assertNotIn("종류를 검색", sentence)
        self.assertIsNone(reader.BROKEN.search(sentence))
        self.assertIn("근처 직장인은 검색", sentence)

    def test_bind_eval_counts_on_the_saved_answers(self):
        from packages.reader.subengines.__main__ import SAMPLES
        from packages.reader.subengines.click.eval import bind
        last = bind.measure(SAMPLES / "answers")[-1]
        self.assertTrue(last.startswith("click 묶기: 사례 5개"), last)
        for zero in ("독자 어긋남 0/", "이유 어긋남 0/", "끊긴 문장 0/", "어긋났는데 성립 0/", "알리지 않음 0/"):
            self.assertIn(zero, last)

    def test_measure_counts_on_the_saved_answers(self):
        from packages.reader.subengines.__main__ import SAMPLES
        from packages.reader.subengines.click import measure
        last = measure.measure(SAMPLES / "answers")[-1]
        self.assertTrue(last.startswith("click 맞물림: 사례 5개"), last)
        self.assertIn("가설 깨진 말 0개", last)


if __name__ == "__main__":
    unittest.main()


class SameMainKeyword(unittest.TestCase):
    """2026-12-08: 초안 제목과 제목 다시 점검이 같은 메인 키워드를 봐요 (draft.title_musts 하나). 지어낸 교재 가이드예요."""

    def test_product_name_is_the_main_keyword_when_nothing_else(self):
        from tests import textbook_case as tb
        ctx = lambda **req: reader.Ctx(tb.CONDITIONS, {"guide_text": tb.GUIDE, **req})
        self.assertEqual(checks.title_musts(ctx(product_name=tb.PRODUCT)), [[tb.PRODUCT]])             # 키워드가 없으면 제품 이름
        self.assertEqual(checks.title_musts(ctx(product_name=tb.PRODUCT, keywords=["영어 독학"])), [["영어 독학"]])   # 블로거 키워드가 먼저
        self.assertEqual(checks.title_musts(ctx()), [])
        missing = checks.recheck("영어 독학 2주 후기", ctx(product_name=tb.PRODUCT))
        self.assertEqual([(x["code"], x["status"]) for x in missing], [("keyword", "hold")])
        self.assertEqual(checks.recheck(f"{tb.PRODUCT} 2주 후기", ctx(product_name=tb.PRODUCT)), [])


class GuideTitleLock1210(unittest.TestCase):
    """2026-12-10 감사: "아래 제목을 그대로 써 주세요"를 못 알아보고, "제목:" 뒤에 넣을 낱말 종류를 적은 줄은 잠갔어요. 가이드는 지어낸 것이에요."""

    def test_a_title_to_copy_locks_but_a_list_of_word_kinds_does_not(self):
        lock = lambda line: reader.locks(conds(), line)["title"]
        for line in ("2. 제목 (아래 제목을 그대로 써 주세요)", "제목은 그대로 써 주세요", "제목: 바람숲 캠핑장 1박 후기", "- 제목 형식: [동네] 솔방울 카페 + 자유 문구"):
            self.assertIsNotNone(lock(line), line)
        for line in ("제목: 가게 이름 + 지역 키워드 중 택 2", "제목: 브랜드 이름, 키워드 하나 골라서", "제목: 매장명과 제목 키워드", "제목 키워드: 시장 백반"):
            self.assertIsNone(lock(line), line)

    def test_a_copied_title_gets_no_recommended_titles_and_no_repeat_notice(self):
        given = "성수 카페 추천 구름정원 카페 루프탑 디저트 후기"
        guide = GUIDE + "\n2. 제목 (아래 제목을 그대로 써 주세요)\n" + given + "\n"
        out = run(Fake(answer(title=given, more_titles=[given + " 사진", given + " 구성", given + "?"])), guide=guide, conditions=conds(given))
        self.assertTrue(out["click"]["title"]["locked"])
        self.assertEqual(out["click"]["titles"], [])
        self.assertNotIn("같은 낱말이 너무 많아서", str(out))


class StuckAndTailKeyword1211b(unittest.TestCase):
    """2026-12-11 카티 결정: 키워드를 이어 붙인 제목(괄호 꼴 포함). 지어낸 가이드예요."""

    def test_a_tail_keyword_comes_off_only_if_the_keywords_still_hold(self):
        musts = [["시장 백반 맛집", "시장 점심 맛집"]]
        one = lambda pick: {"version": "0.4", "conditions": [{"id": "c1", "type": "title_keyword", "label": "제목 키워드", "countable": True,
                                                              "params": {"keywords": musts[0], "pick": pick}, "guide_quote": {"text": "제목 키워드", "start": 0, "end": 6}}]}
        c = one("any")
        self.assertEqual(draft.untack("시장 백반 맛집 찾는다면, 노을빛백반 반찬 여섯 가지 (시장 점심 맛집)", musts, c),
                         "시장 백반 맛집 찾는다면, 노을빛백반 반찬 여섯 가지")
        self.assertEqual(draft.untack("[예시] 시장 백반 맛집 노을빛백반 한 상 후기 | 시장 점심 맛집", musts, c), "[예시] 시장 백반 맛집 노을빛백반 한 상 후기")
        for title in ("노을빛백반 반찬 여섯 가지 (시장 점심 맛집)", "시장 백반 맛집 노을빛백반 후기 (반찬 여섯 가지)"):
            self.assertEqual(draft.untack(title, musts, c), title)              # 하나뿐인 키워드나 키워드가 아닌 괄호는 그대로
        both = "시장 백반 맛집 찾는다면, 노을빛백반 반찬 여섯 가지 (시장 점심 맛집)"
        for cond in (one("both"), one("each"), None):                          # 하나만인지 분명하지 않으면 떼지 않아요 (2026-12-11 카티 결정)
            self.assertEqual(draft.untack(both, musts, cond), both)
        out = run(Fake(answer(title="시장 백반 맛집 찾는다면, 노을빛백반 반찬 여섯 가지 (시장 점심 맛집)")), conditions=c)
        self.assertEqual(out["click"]["titles"][0]["text"], "시장 백반 맛집 찾는다면, 노을빛백반 반찬 여섯 가지")

    def test_side_by_side_keywords_are_asked_again_and_go_to_the_back(self):
        c = conds("시장 백반", "노을빛 점심")
        bad = "시장 백반 노을빛 점심 반찬 여섯 가지 후기"
        good = ["시장 백반 한 상으로 즐긴 노을빛 점심 반찬 여섯 가지", "노을빛 점심이 짧은 날 고른 시장 백반 반찬 여섯 가지"]
        ask = "시장 백반 반찬 여섯 가지는 노을빛 점심에 매일 바뀔까요?"
        fake = Fake(answer(title=bad, more_titles=[good[0], ask]), answer(title=good[1], more_titles=[good[0], ask]))
        out = run(fake, conditions=c)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("나란히 붙이지", fake.calls[1]["messages"][0]["content"].split("<fix>")[1])
        self.assertNotIn(bad, [t["text"] for t in out["click"]["titles"]])
        still = run(Fake(answer(title=bad, more_titles=[good[0], ask])), conditions=c)
        self.assertEqual([t["text"] for t in still["click"]["titles"]], [good[0], bad, ask])     # 셋 밑이면 빼지 않고 뒤로 (첫째가 초안 제목)


class TackedKeyword1211(unittest.TestCase):
    """2026-12-11: 추천 제목 끝에 메인 키워드를 구분 기호나 끝난 문장 뒤에 덩그러니 붙인 꼴이 나왔어요.
    까닭을 붙여 한 번 다시 부르고, 그래도 그러면 그 제목을 빼요. 빼서 셋 밑으로 줄면 그대로 둬요. 지어낸 가이드예요."""

    ctx = reader.Ctx(conds("시장 백반 맛집"), {"guide_text": GUIDE})
    good = ["점심시간이 짧은 직장인의 시장 백반 맛집", "시장 백반 맛집, 반찬 여섯 가지가 매일 바뀔까요?"]

    def test_only_the_narrow_shape_counts(self):
        for title in ("반찬 여섯 가지 매일 새로, 시장 백반 맛집", "점심 한 상 금방 나와요 시장 백반 맛집", "반찬 여섯 가지 | 시장 백반 맛집",
                      "혼밥도 편해요! 시장 백반 맛집", "반찬 여섯 가지 · 시장 백반 맛집"):
            self.assertEqual(checks.tacked(title, self.ctx), "시장 백반 맛집", title)
        for title in ("시장 백반 맛집에서 반찬 여섯 가지 점심", "점심시간이 짧은 직장인의 시장 백반 맛집", "반찬 여섯 가지 시장 백반 맛집",
                      "시장 백반 맛집, 반찬 여섯 가지가 매일 바뀔까요?", "바다 보이는 시장 백반 맛집"):
            self.assertIsNone(checks.tacked(title, self.ctx), title)

    def test_tacked_title_is_asked_again_then_dropped_only_if_three_remain(self):
        bad = "반찬이 매일 바뀌어요, 시장 백반 맛집"
        fake = Fake(answer(more_titles=[bad, self.good[1]]), answer(more_titles=["반찬이 매일 바뀌는 시장 백반 맛집", self.good[1]]))
        out = run(fake)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("이어 붙이지", fake.calls[1]["messages"][0]["content"].split("<fix>")[1])
        self.assertNotIn(bad, [t["text"] for t in out["click"]["titles"]])
        self.assertIsNone(out["failed"])
        # 다시 불러도 그러면: 빼면 셋 밑이라 그대로 둬요 (못 넘은 기준으로 적지 않아요)
        still = Fake(answer(more_titles=[bad, self.good[1]]))
        out = run(still)
        self.assertEqual((len(still.calls), len(out["click"]["titles"]), out["failed"]), (2, 3, None))
        # 넷을 받아 깨끗한 셋이 남으면 다시 부르지 않고 그 제목만 빼요
        four = Fake(answer(more_titles=[bad, self.good[0], self.good[1]]))
        out = run(four)
        self.assertEqual(len(four.calls), 1)
        self.assertNotIn(bad, [t["text"] for t in out["click"]["titles"]])
        self.assertEqual(len(out["click"]["titles"]), 3)

