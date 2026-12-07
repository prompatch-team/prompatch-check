"""처음 보는 말투의 지어낸 가이드 묶음(samples/unseen)으로 가이드 읽기의 메우기 단계를 재요 (2026-12-04). 실행: python -m unittest tests.extractor.test_unseen_parts

AI를 부르지 않아요: AI 답이 비었을 때 코드 규칙만으로 나오는 숫자예요. AI가 낸 항목을 옮기고 바로잡는 것은 tests/extractor/test_fill_gaps.py에서 봐요.
묶음은 규칙을 모르는 채로 지은 가이드 36개예요. 놓치는 가이드는 "알려진 놓침"으로 적어 둬요: 규칙을 고쳐서 숫자가 달라지면 이 목록도 같이 고쳐요.
"""
import json
import unittest
from pathlib import Path

from packages.extractor import extract as ex

UNSEEN = Path(__file__).resolve().parents[2] / "samples" / "unseen"
TRUTH = json.loads((UNSEEN / "truth.json").read_text(encoding="utf-8"))

# 알려진 놓침 (2026-12-04에 잰 것)
# 다른 리뷰(방문자 리뷰·구매평 등)의 줄을 블로그 줄로 본 가이드: 제목 줄에 우리 낱말이 없거나 부분의 끝이 분명하지 않아요. 애매하면 블로그 쪽이에요
OTHER_AS_BLOG = {"u04", "u07", "u09", "u12", "u23", "u33"}
# 꼭 지킬 글자 수가 있는데 항목이 없는 가이드: "1,000자 ↑", "1,000자를 넘겨", 한글 숫자처럼 "N자 이상" 꼴이 아니에요
LENGTH_MISSED = {"u01", "u08", "u16", "u25", "u31"}
# 협찬 표시를 요구하는데 항목이 없는 가이드: "문구·표기·배너"라는 말 없이 적었어요 ("협찬 사실 명시", "제공받았다고 밝혀 주세요")
DISCLOSURE_MISSED = {"u02", "u03", "u05", "u09", "u11", "u12", "u14", "u23", "u31", "u33", "u35"}      # u01은 2026-12-04 밤에 메워요 ("제공받아 쓴 글입니다" 문장을 넣어 달라는 줄)
# 협찬과 상관없는 배너(행사 배너 등)를 협찬 배너 항목으로 만든 가이드. 12/10 뒤 할 일이에요. 배너 항목은 "고칠 것"으로 나오지 않아요
OTHER_BANNER = {"u10", "u34"}


class UnseenParts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guides = {n: (UNSEEN / f"{n}.md").read_text(encoding="utf-8") for n in TRUTH}
        cls.docs = {n: ex.build(guide, {"campaign_type": None, "conditions": []})[0] for n, guide in cls.guides.items()}

    def items(self, name: str, test) -> list[dict]:
        return [c for c in self.docs[name]["conditions"] if test(c)]

    def test_a_blog_line_is_never_taken_for_another_review(self):
        """블로그 조건이 조용히 "원고 밖"으로 가지 않아요. 거꾸로(다른 리뷰의 줄을 블로그 줄로 봄)는 알려진 놓침이에요."""
        swallowed, leaked = set(), set()
        for n, guide in self.guides.items():
            lines = ex._guide_lines(guide)
            spans = ex.other_review_spans(lines)
            other = set(TRUTH[n]["other_review_lines"])
            for start, _, text in lines:
                away = ex._not_blog(lines, spans, start)
                (swallowed if away and text not in other else leaked if not away and text in other else set()).add(n)
        self.assertEqual(swallowed, set())
        self.assertEqual(leaked, OTHER_AS_BLOG)
        self.assertEqual(sum(bool(t["other_review_lines"]) for t in TRUTH.values()), 13)

    def test_length(self):
        counted = {n: [c["params"]["min"] for c in self.items(n, lambda c: c["type"] == "length" and c["countable"])] for n in TRUTH}
        must = {n for n, t in TRUTH.items() if t["length"] and t["length"]["required"]}
        soft = {n for n, t in TRUTH.items() if t["length"] and not t["length"]["required"]}
        self.assertEqual((len(must), len(soft)), (18, 6))
        self.assertEqual({n for n in must if not counted[n]}, LENGTH_MISSED)
        for n in must - LENGTH_MISSED:
            self.assertEqual(counted[n], [TRUTH[n]["length"]["min"]], n)                    # 다른 리뷰의 글자 수가 블로그 글자 수로 나오지 않아요
        # "권장" 글자 수는 꼭 지킬 숫자로 넣지 않아요. 판단 보류로만 보여 줘요
        self.assertEqual({n for n in soft if counted[n]}, set())
        held = {n for n in soft if self.items(n, lambda c: c["type"] == "judgment" and "(권장)" in c["label"] and c["params"].get("unverified"))}
        self.assertEqual(len(held), 4)
        self.assertEqual({n for n, t in TRUTH.items() if t["length"] is None and counted[n]}, set())      # 블로그 글자 수가 없는 가이드에는 만들지 않아요

    def test_disclosure_and_banner(self):
        marked = {n: (self.items(n, lambda c: c["type"] == "disclosure"), self.items(n, lambda c: c["params"].get("banner"))) for n in TRUTH}
        kind = lambda value: {n for n, t in TRUTH.items() if t["disclosure"] == value}
        self.assertEqual((len(kind("required")), len(kind("told_not_to")), len(kind("none"))), (20, 4, 12))
        self.assertEqual({n for n in kind("required") if not any(marked[n])}, DISCLOSURE_MISSED)
        # 협찬 표기를 하지 말라는 가이드에서는 항목을 만들지 않아요
        self.assertEqual({n for n in kind("told_not_to") if any(marked[n])}, set())
        self.assertEqual({n for n in kind("none") if any(marked[n])}, OTHER_BANNER)
        self.assertEqual({n for n in OTHER_BANNER if marked[n][0]}, set())                 # 만든 것은 배너 항목뿐이에요 (협찬 표시 항목이 아니에요)
        # 배너만 요구하는 가이드("문구는 따로 안 써도 돼요")에는 협찬 문구 항목까지 만들지 않아요
        only_banner = {n for n in kind("required") if TRUTH[n]["banner"] and not TRUTH[n]["disclosure_phrase_asked"]}
        self.assertEqual((len(only_banner), {n for n in only_banner if marked[n][0]}), (2, set()))
        # 배너와 문구를 둘 다 요구하는 가이드 4개. 2026-12-04 밤부터 "제공받아 작성한 문장을 넣어 주세요"처럼 문구라는 말 없이 요구해도 둘이 나와요.
        # 알려진 놓침 둘은 문구 줄에 그런 말도 없어요. AI가 그 줄을 뽑으면 둘 다 나와요 (tests/extractor/test_fill_gaps.py의 test_a_banner_line_and_a_wording_line_make_both_items)
        both = {n for n in kind("required") if TRUTH[n]["banner"] and TRUTH[n]["disclosure_phrase_asked"]}
        self.assertEqual((len(both), {n for n in both if all(marked[n])}), (4, {"u16", "u21"}))

    def test_photo_keyword_and_link_only_from_crowded_lines(self):
        """사진 수·키워드 횟수·링크는 조건이 여럿 든 줄에서만 메워요. 만든 것은 모두 정답과 같아요."""
        made = {n: self.items(n, lambda c: c.get("source") == "rule" and c["type"] in ("photo_count", "keyword_count", "link")) for n in TRUTH}
        photo = {n: [c["params"]["min"] for c in cs if c["type"] == "photo_count"] for n, cs in made.items()}
        self.assertEqual(sum(bool(v) for v in photo.values()), 4)
        for n, mins in photo.items():
            if mins:
                self.assertEqual(mins, [TRUTH[n]["photo_min"]], n)
        self.assertEqual([c for cs in made.values() for c in cs if c["type"] != "photo_count"], [])


if __name__ == "__main__":
    unittest.main()
