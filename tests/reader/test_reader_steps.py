"""단계 다시 만들기(packages/reader/reader.py의 redo) 테스트. 실행: python -m unittest tests.reader.test_reader_steps

AI API를 부르지 않아요. 가짜 답만 써요. 가이드와 가게 이름은 지어낸 것이에요 (samples/reader/).
"""
import unittest
from unittest import mock

from packages.extractor import client
from packages.reader import reader
from tests.reader.test_reader import GUIDE, RESULT, Fake, answer, conds, run

REQ = {"guide_text": GUIDE, "product_name": "노을빛백반"}


def redo(fake, old, stage, reason="other"):
    with mock.patch.object(reader, "call_llm", fake):
        out = reader.redo(conds("시장 백반 맛집"), REQ, old, stage, reason)
    errors = [e.message for e in RESULT.iter_errors(out)]
    assert not errors, errors
    return out


class Steps(unittest.TestCase):
    def setUp(self):
        self.old = run(Fake(answer()), **REQ)

    def test_only_the_stage_changes_and_the_rest_goes_in_as_keep(self):
        fake = Fake(answer(title="시장 백반 맛집 노을빛백반 혼밥 점심", readers=[{"who": "바뀌면 안 되는 사람", "situation": "", "when": "", "wants": "",
                                                                           "alternative": "", "quote": ""}]))
        out = redo(fake, self.old, "click", "title")
        self.assertEqual(out["click"]["title"]["text"], "시장 백반 맛집 노을빛백반 혼밥 점심")
        for k in ("readers", "reasons", "read_to_end", "hypothesis", "search", "to_check"):
            self.assertEqual(out[k], self.old[k], k)
        msg = fake.calls[0]["messages"][0]["content"]
        self.assertIn("<keep>", msg)
        self.assertIn("근처 직장인 · 점심시간이 짧은", msg)                      # 다른 단계는 그대로 두라고 줘요
        self.assertIn("단계: 제목·미리보기 첫 두 줄·대표 사진", msg)
        self.assertIn("블로거가 고른 까닭: 제목이 아쉬워요", msg)                  # 단계마다 까닭 말이 따로예요 (2026-12-11)
        self.assertIn(self.old["click"]["title"]["text"], msg.split("<redo>")[1])   # 앞 답과 다르게
        self.assertEqual(fake.calls[0]["system"], client.cached_system(reader.SYSTEM + reader.REDO_RULE))   # 같은 지시 끝에 다시 만들기 한 단락만
        plain = Fake(answer())
        run(plain, **REQ)
        self.assertEqual(plain.calls[0]["system"], client.cached_system(reader.SYSTEM))   # 보통 추천의 지시는 그대로예요
        self.assertNotIn("<redo>", str(plain.calls[0]))

    def test_new_readers_recount_the_sentence_and_keep_reasons(self):
        fake = Fake(answer(readers=[{"who": "시장 상인", "situation": "가게를 오래 비울 수 없는", "when": "장사 사이에", "wants": "빨리 나오는지",
                                     "alternative": "배달 도시락", "quote": ""}], reasons=[{"text": "바뀌면 안 되는 이유", "quote": ""}]))
        out = redo(fake, self.old, "who")
        self.assertEqual([r["who"] for r in out["readers"]], ["시장 상인"])
        self.assertEqual(out["reasons"], self.old["reasons"])
        self.assertTrue(out["hypothesis"]["sentence"].startswith("가게를 오래 비울 수 없는 시장 상인은 장사 사이에"))
        self.assertIn("매일 새로 무친 반찬", out["hypothesis"]["sentence"])

    def test_only_problems_of_the_stage_call_again(self):
        bad_title = answer(title="바르면 진정돼요 시장 백반 맛집")
        once = Fake(bad_title)
        redo(once, self.old, "order")                 # 다른 단계의 걸림은 어차피 버려요
        self.assertEqual(len(once.calls), 1)
        twice = Fake(bad_title, answer(title="시장 백반 맛집 반찬 여섯 가지"))
        out = redo(twice, self.old, "click")
        self.assertEqual(len(twice.calls), 2)
        self.assertIn("<fix>", twice.calls[1]["messages"][0]["content"])
        self.assertEqual(out["click"]["title"]["text"], "시장 백반 맛집 반찬 여섯 가지")

    def test_click_redo_gives_all_old_titles_and_never_keeps_one(self):
        """2026-12-11 감자님: 제목이 아쉽다고 다시 만들었는데 첫째가 그대로였어요. 지난 셋을 모두 앞 답으로 주고, 같은 제목이 오면 한 번 더 불러요."""
        titles = {"title": "시장 백반 맛집에서 반찬 여섯 가지 점심", "more_titles": ["시장 백반 맛집 혼밥 점심 후기", "혼자 가도 편한 시장 백반 맛집"]}
        old = run(Fake(answer(**titles)), **REQ)
        olds = [t["text"] for t in old["click"]["titles"]]
        self.assertEqual(len(olds), 3)
        same = answer(title=olds[0], more_titles=["시장 백반 맛집 반찬 여섯 가지 한 상", "점심이 짧은 날 시장 백반 맛집"])
        fresh = answer(title="매일 무친 반찬 시장 백반 맛집", more_titles=["시장 백반 맛집 반찬 여섯 가지 한 상", "점심이 짧은 날 시장 백반 맛집"])
        fake = Fake(same, fresh)
        out = redo(fake, old, "click", "title")
        msg = fake.calls[0]["messages"][0]["content"].split("<redo>")[1]
        for t in olds:
            self.assertIn(t, msg)                                                  # 지난 추천 제목 셋을 모두 앞 답으로 줘요
        self.assertEqual(len(fake.calls), 2)                                       # 지난 제목이 또 오면 까닭을 붙여 한 번 더
        self.assertIn("앞 답과 같은 제목", fake.calls[1]["messages"][0]["content"].split("<fix>")[1])
        got = [t["text"] for t in out["click"]["titles"]]
        self.assertFalse(set(got) & set(olds), got)
        self.assertEqual(out["click"]["title"]["text"].removeprefix("[예시] "), got[0])
        # 한 번 더 불러도 같은 제목이 오면 코드가 빼요 (다른 제목이 있을 때만)
        stuck = redo(Fake(same), old, "click", "title")
        got = [t["text"] for t in stuck["click"]["titles"]]
        self.assertTrue(got and not set(got) & set(olds), got)
        # 다른 단계를 다시 만들 때는 제목을 견주지 않아요
        self.assertEqual(redo(Fake(answer(**titles)), old, "who")["click"], old["click"])
        # 다른 까닭이면 지난 제목을 억지로 빼지 않아요 (2026-12-11 카티 결정: "제목이 아쉬워요"일 때만)
        other = Fake(same)
        kept_titles = redo(other, old, "click", "other")
        self.assertNotIn("앞 답과 같은 제목", str(other.calls[1:]))           # 질문형이 없어서 한 번 더 부를 수는 있어요
        self.assertIn(olds[0], [t["text"] for t in kept_titles["click"]["titles"]])

    def test_preview_redo_changes_only_the_preview(self):
        """2026-12-11 카티 결정: 미리보기가 아쉽다고 골랐는데 제목이 바뀌었어요. 까닭에 맞는 칸만 바꿔요."""
        fake = Fake(answer(title="새 제목이 와도 안 써요 시장 백반 맛집", cover_photo="새 대표 사진도 안 써요",
                           first_lines=["반찬이 매일 바뀌어서 점심마다 골라 먹는 재미가 있어요.", "둘째 줄은 협찬 줄 때문에 버려요."]))
        out = redo(fake, self.old, "click", "preview")
        for k in ("title", "titles", "cover_photo"):
            self.assertEqual(out["click"][k], self.old["click"][k], k)
        self.assertNotEqual(out["click"]["first_lines"], self.old["click"]["first_lines"])
        self.assertIn("반찬이 매일 바뀌어서", str(out["click"]["first_lines"]))
        self.assertIn('"미리보기가 아쉬워요"면 미리보기만', fake.calls[0]["system"][0]["text"] if isinstance(fake.calls[0]["system"], list) else fake.calls[0]["system"])
        # 버리는 칸(제목)의 걸림으로는 다시 부르지 않아요
        bad = Fake(answer(title="바르면 진정돼요 시장 백반 맛집"))
        redo(bad, self.old, "click", "preview")
        self.assertEqual(len(bad.calls), 1)

    def test_type_takes_the_new_shape_only_with_a_guide_sentence(self):
        no = redo(Fake(answer(shape="criteria", shape_quote="")), self.old, "type")
        self.assertEqual(no["promreader"], self.old["promreader"])
        line = "반찬 여섯 가지를 매일 아침 새로 무쳐요."
        yes = redo(Fake(answer(shape="criteria", shape_quote=line)), self.old, "type")
        shape = next(a for a in yes["promreader"]["axes"] if a["axis"] == "shape")
        self.assertEqual((shape["side"], shape["by"], shape["quote"]), ("criteria", "ai", line))
        again = redo(Fake(answer(order=[{"part": "반찬 소개", "why": "고를 이유를 보여 줘요"}])), yes, "order")
        self.assertEqual(again["promreader"]["code"], yes["promreader"]["code"])   # 다른 단계를 다시 받아도 AI가 고른 글 꼴은 남아요

    def test_stage_names_and_reasons_are_fixed(self):
        self.assertEqual(list(reader.STAGE_NAMES), ["who", "why", "path", "click", "order", "type"])
        self.assertNotIn("path", reader.STAGES)        # 들어오는 길은 코드가 정해서 다시 만들 것이 없어요
        self.assertEqual(list(reader.STAGE_REASONS), ["who", "why", "click", "order", "type"])
        self.assertEqual(reader.STAGE_REASONS["click"], {"title": "제목이 아쉬워요", "preview": "미리보기가 아쉬워요", "guide": "가이드와 달라요",
                                                         "other": "딱 맞는 까닭이 없어요"})


if __name__ == "__main__":
    unittest.main()
