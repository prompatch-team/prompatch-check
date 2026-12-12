"""엔진 안쪽 말이 화면에 나가지 않는지 (2026-12-12). 실행: python -m unittest tests.reader.test_inner_words

AI API를 부르지 않아요. 가이드와 가게 이름은 지어낸 것이에요 (samples/reader/).
"""
import itertools
import unittest
from unittest import mock

from packages.reader import inner_words, promreader, reader
from packages.reader import promreader_names as names
from tests.reader.test_reader import GUIDE, Fake, answer, conds, run

LABELS = {"code", "name", "title", "label", "axis", "side", "by", "kind", "meet", "claims", "from", "source", "grade", "model", "version", "chars_from", "photos_from"}


def shown(node, key=""):
    """결과에서 화면에 문장으로 나가는 글 (이름표와 안쪽 값, 블록 이름 칸은 빼요)."""
    if isinstance(node, dict):
        # 글 차례의 part는 AI가 쓴 글이라 보고, promreader의 블록 이름(layout·shots의 part)은 정해 둔 이름이라 빼요
        for k, v in node.items():
            if (k in LABELS and not isinstance(v, dict)) or (k == "part" and "why" not in node) or k == "links":
                continue
            yield from shown(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from shown(v, key)
    elif isinstance(node, str):
        yield key, node


def leaks(out: dict, known: str = "") -> list:
    return [(k, reader.find_inner(v, known), v) for k, v in shown(out) if reader.find_inner(v, known)]


class InnerWords(unittest.TestCase):
    def test_every_name_in_the_tables_is_sorted_into_a_list(self):
        """이름표나 블록을 새로 더하면 막을 말인지 흔한 말인지 꼭 정해야 해요. 안 정하면 여기서 실패해요."""
        table = {x for a in names.AXES.values() for k, v in a.items() for x in ([v] if k == "title" else [v[1]])} | set(inner_words.TYPE_NAMES)
        industry = {n for _, _, story, criteria in [*promreader.INDUSTRY.values(), promreader.OTHER] for n, _ in [*story, *criteria]}
        doc = conds("시장 백반 맛집")
        for read, time, cons, meet in itertools.product(("skim", "full"), ("now", "save"), (True, False), ("visit", "ship")):
            got = promreader.assemble({"kind": "음식점", "meet": meet, "claims": "none"}, {"shape": "story", "read": read, "time": time}, doc, {"first": "x"}, "", "", cons)
            table |= {b["part"] for b in got["layout"] if not set(b["part"].split("·")) <= industry | {"받은 모습"}}
        lost = sorted(n for n in table if n not in inner_words.ORDINARY and not reader.find_inner(n))
        self.assertEqual(lost, [], "inner_words.py의 INNER나 ORDINARY에 넣어 주세요")

    def test_finds_inner_words_but_not_everyday_words(self):
        for text in ("고를 이유가 쓰임 쪽이라 실속이에요", "키워드에 끼니 말이 있어요", "지역·끼니 이야기", "이 기준은 우리 기준이에요", "훑기 좋은 글이에요", "QGVJ 유형이에요",
                     "글 꼴에 맞춰요", "reasons에 적은 말이에요", "criteria로 나눠요", "읽는 법을 정해요", "서둘러 고르는 사람에게 맞아요"):
            self.assertTrue(reader.find_inner(text), text)
        for text in ("들어가는 길이 쉬워요", "창가 쪽 자리예요", "실속 있는 점심이에요", "총평을 먼저 보여 줘요", "대표 메뉴가 궁금해요", "고를 이유를 보여 줘요", "정말이에요", "안쪽 자리가 조용해요"):
            self.assertIsNone(reader.find_inner(text), text)
        self.assertIsNone(reader.find_inner("스토리 카페 story", "story 카페 체험단"))      # 가이드에 있는 말은 가이드 말이에요

    def test_reason_lines_of_every_type_use_plain_words(self):
        """코드가 쓰는 까닭 한 줄: 모든 갈래에 안쪽 말이 없어요."""
        said = set()
        length = lambda n: [{"id": "c9", "type": "length", "label": "글자 수", "countable": True, "params": {"min": n}}] if n else []
        for kind, meet, n, guide, words, reason, press, ai in itertools.product(
                ("음식점", "숙박·여행", "생활용품"), ("visit", "ship"), (None, 300, 900, 2000), ("가이드", "자세히 써 주세요"), (["달빛역 맛집"], ["모임"]),
                ("", "창가 분위기", "넓은 주차장"), (False, True), ({}, {"shape": "story"}, {"shape": "criteria"}, {"shape": "criteria", "shape_quote": "q"},
                                                          {"time": "save", "time_quote": "q"}, {"time": "now", "time_quote": "q"})):
            doc = {"conditions": length(n), **({"campaign_type": "기자단"} if press else {})}
            said |= {a["say"] for a in promreader.axes({"kind": kind, "meet": meet}, doc, guide, words, reason, ai)}
        self.assertGreaterEqual(len(said), 16)                      # 갈래를 거의 다 지났어요
        for line in said:
            self.assertIsNone(reader.find_inner(line), line)
            self.assertTrue(reader.haeyo(line) and len(line) <= 60, line)
        for line in [*reader.LOCK_NOTES.values(), *(t for _, t in reader.SAY), reader.BLANK_CHECK]:
            self.assertIsNone(reader.find_inner(line), line)

    def test_ai_text_with_inner_words_is_asked_again_once(self):
        bad = answer(reasons=[{"text": "쓰임 쪽이 좋은 반찬", "quote": ""}])
        fake = Fake(bad, answer())
        out = run(fake)
        self.assertEqual(len(fake.calls), 2)
        fix = fake.calls[1]["messages"][0]["content"].split("<fix>")[1]
        self.assertIn("reasons에 블로거가 모르는 안쪽 말 '쓰임 쪽'이 있어요", fix)
        self.assertEqual((out["reasons"][0]["text"], leaks(out, GUIDE)), ("매일 새로 무친 반찬", []))

    def test_what_is_left_after_the_second_call_becomes_plain_text(self):
        """다시 불러도 남으면 코드가 쉬운 말 틀로 바꿔요. "못 넘은 기준"으로는 보이지 않아요."""
        person = {"who": "실속 쪽을 보는 사람", "situation": "끼니 말을 찾는", "when": "찾는 때에", "wants": "글 꼴이 맞는지", "alternative": "훑기 좋은 곳", "quote": ""}
        order = [{"part": "한눈에 정리", "why": "훑기 쪽이라서예요"}, {"part": "반찬과 백반", "why": "고를 이유를 보여 줘요"}, {"part": "마지막 느낌", "why": "블록이 끝나요"}]
        bad = answer(readers=[person], reasons=[{"text": "쓰임 쪽이 좋은 반찬", "quote": ""}], order=order, title="시장 백반 맛집 훑기",
                     more_titles=["시장 백반 맛집 글 꼴 정하기", "시장 백반 맛집은 훑기 쪽일까요?"], first_lines=["읽는 법을 정리했어요."],
                     cover_photo="위치 한 줄이 보이는 장면", to_check=["shape 정하기", "백반 가격"])
        for meet in ("visit", "ship", "online"):
            with mock.patch.object(promreader, "meet_of", lambda guide, m: m):
                out = run(Fake({**bad, "meet": meet}))
            self.assertEqual(leaks(out, GUIDE), [], meet)
            self.assertIsNone(out["failed"])
            self.assertTrue(out["readers"] and out["reasons"] and out["click"]["title"]["text"] and out["click"]["cover_photo"]["text"])
            self.assertNotIn("shape 정하기", out["to_check"])
            self.assertIn("백반 가격", out["to_check"])
            self.assertIn("고를 이유를 보여 줘요", [o["why"] for o in out["read_to_end"]["order"]])      # 멀쩡한 줄은 그대로예요


if __name__ == "__main__":
    unittest.main()
