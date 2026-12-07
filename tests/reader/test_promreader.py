"""PromReader(packages/reader/promreader.py) 테스트. 실행: python -m unittest tests.reader.test_promreader

AI를 부르지 않아요. 가이드·가게·제품 이름은 모두 지어낸 것이에요.
"""
import itertools
import pathlib
import re
import unittest

from packages.reader import promreader as pr
from packages.reader import promreader_names as names

ROOT = pathlib.Path(__file__).resolve().parents[2]
NO_AI = {"shape": None, "shape_quote": None, "time": None, "time_quote": None}


def conds(length=None, photos=None, kind=None, extra=()):
    out = []
    if length:
        out.append({"type": "length", "params": {"min": length}})
    if photos:
        out.append({"type": "photo_count", "params": {"min": photos}})
    out += [{"type": t, "params": p} for t, p in extra]
    return {"conditions": out, **({"campaign_type": kind} if kind else {})}


def decide(c=None, guide="", product="", words=("해오름동 백반",), locked=None, meet="visit", reason="반찬 여덟 가지", cover="", ai=None):
    return pr.decide(c or conds(), guide, product, list(words), locked or {}, meet, reason, cover, {**NO_AI, **(ai or {})})


def side(out, axis):
    return next(a for a in out["axes"] if a["axis"] == axis)


class Names(unittest.TestCase):
    def test_sixteen_types_with_unique_codes_and_names(self):
        sides = [[k for k in names.AXES[a] if k != "title"] for a in ("read", "time", "value", "shape")]
        keys = list(itertools.product(*sides))
        self.assertEqual(sorted(keys), sorted(names.TYPES))
        codes = {"".join(names.AXES[a][dict(zip(("read", "time", "value", "shape"), k))[a]][0] for a in names.ORDER) for k in keys}
        self.assertEqual(len(codes), 16)
        self.assertEqual(len({v[0] for v in names.TYPES.values()}), 16)
        for ko, _ in names.TYPES.values():
            self.assertTrue(ko.endswith("사람"), ko)           # 이름은 독자를 가리켜요

    def test_banned_words_are_nowhere(self):
        """화면과 코드 어디에도 쓰지 않는 두 낱말 (2026-12-05 카티 결정). 이 파일은 낱말을 쪼개 적어서 걸리지 않아요."""
        banned = re.compile("|".join(["MB" + "TI", "Patch" + "Type"]), re.IGNORECASE)
        hits = []
        for area in ("apps", "packages", "tests", "docs"):
            self.assertTrue((ROOT / area).is_dir(), area)       # 없는 폴더를 훑으면 오류 없이 0개라서, 폴더가 있는지 먼저 봐요
            for p in (ROOT / area).rglob("*"):
                if p.is_file() and p.suffix in (".py", ".js", ".json", ".md", ".html", ".css", ".txt") and "cache" not in p.parts:
                    if banned.search(p.read_text(encoding="utf-8", errors="ignore")):
                        hits.append(str(p.relative_to(ROOT)))
        self.assertEqual(hits, [])


class Axes(unittest.TestCase):
    def test_value_comes_from_the_reason_words(self):
        self.assertEqual(side(decide(reason="객실마다 따로 있는 야외 욕조"), "value")["side"], "aura")
        self.assertEqual(side(decide(reason="접으면 폭 12cm"), "value")["side"], "worth")
        self.assertEqual(side(decide(reason=""), "value")["side"], "worth")

    def test_time_default_and_flip_only_with_a_guide_sentence(self):
        self.assertEqual(side(decide(), "time")["side"], "now")                            # 가서 씀 + 지역·끼니 키워드
        self.assertEqual(side(decide(meet="ship", words=("건성 수분크림",)), "time")["side"], "save")
        self.assertEqual(side(decide(product="구름마루 스테이", words=("해오름 숙소",)), "time")["side"], "save")
        no_quote = side(decide(ai={"time": "save"}), "time")
        self.assertEqual((no_quote["side"], no_quote["by"]), ("now", "code"))             # 문장 없이는 뒤집지 않아요
        flip = side(decide(ai={"time": "save", "time_quote": "기념일 상차림 예약제로만 받아요"}), "time")
        self.assertEqual((flip["side"], flip["by"], flip["quote"]), ("save", "ai", "기념일 상차림 예약제로만 받아요"))

    def test_read_follows_time_and_the_guide_length(self):
        self.assertEqual(side(decide(conds(1000)), "read")["side"], "skim")                # 지금 → 훑기
        self.assertEqual(side(decide(conds(1500)), "read")["side"], "full")                # 1,500자 이상 → 끝까지
        self.assertEqual(side(decide(conds(1000), meet="ship", words=("원룸 건조대",)), "read")["side"], "full")
        self.assertEqual(side(decide(conds(500), meet="ship", words=("원룸 건조대",)), "read")["side"], "skim")
        self.assertEqual(side(decide(None, meet="ship"), "read")["side"], "skim")         # 글자 수 없음

    def test_shape_press_is_fixed_and_a_different_pick_needs_a_sentence(self):
        press = side(decide(conds(kind="기자단"), ai={"shape": "story"}), "shape")
        self.assertEqual((press["side"], press["by"]), ("criteria", "rule"))
        self.assertEqual(side(decide(ai={"shape": "story"}), "shape")["by"], "ai")       # 음식점 참고값과 같아요
        other = side(decide(ai={"shape": "criteria"}), "shape")
        self.assertEqual((other["side"], other["by"]), ("story", "ref"))
        quoted = side(decide(ai={"shape": "criteria", "shape_quote": "메뉴별 장단점을 정리해 주세요"}), "shape")
        self.assertEqual((quoted["side"], quoted["by"]), ("criteria", "ai"))
        self.assertEqual(side(decide(ai={"shape": "nonsense"}), "shape")["by"], "ref")

    def test_industry_three_slots(self):
        self.assertEqual(decide(product="이슬결 수분크림", meet="ship")["industry"], {"kind": "화장품·뷰티", "meet": "ship", "claims": "body"})
        self.assertEqual(decide(product="바람결 무선 청소기", meet="ship")["industry"]["kind"], "생활용품")
        self.assertEqual(decide(product="솔빛", words=(), guide="그림 수업이에요")["industry"]["kind"], "교육·강의")
        self.assertEqual(decide(product="무명", words=(), guide="")["industry"]["kind"], "기타")


class Assembly(unittest.TestCase):
    def test_every_type_industry_and_lock_keeps_the_guide(self):
        products = ["노을빛백반", "달빛 카페", "이슬결 크림", "구름마루 스테이", "솔빛 영어 수업", "바다숲 녹차스틱", "바람결 건조대", "무명"]
        extra = (("map", {"position": "bottom"}), ("required_phrase", {"phrase": "블로그 보고 왔어요"}), ("link", {"url": "주소"}))
        for product, meet, length, photos, kind, ai_shape, time, first, cover in itertools.product(
                products, ("visit", "ship", "online"), (None, 500, 1000, 1600), (None, 3, 15), (None, "기자단"),
                ("story", "criteria"), ("now", "save"), (False, True), (False, True)):
            c = conds(length, photos, kind, extra)
            out = decide(c, product=product, meet=meet, reason="한 상 차림",
                         ai={"shape": ai_shape, "shape_quote": "장단점을 써 주세요", "time": time, "time_quote": "예약제로만 받아요"},
                         locked={"first": first, "cover": cover})
            layout, size = out["layout"], out["size"]
            label = (product, meet, length, photos, kind, ai_shape, time, first, cover)
            self.assertIn(out["code"], {"".join(names.AXES[a][dict(zip(("read", "time", "value", "shape"), k))[a]][0] for a in names.ORDER)
                                        for k in names.TYPES}, label)
            self.assertEqual(layout[0]["part"], "협찬 문구", label)
            self.assertGreaterEqual(sum(b["chars"] for b in layout), length or 0, label)
            self.assertGreaterEqual(sum(b["photos"] for b in layout), photos or 0, label)
            self.assertEqual(size["chars_from"], "guide" if length else "ours")
            parts = [b["part"] for b in layout]
            for must in ("지도", "꼭 넣을 문구", "링크", "아쉬운 점", "총평", "대표 사진"):
                self.assertIn(must, parts, label)
            self.assertEqual(next(b for b in layout if b["part"] == "대표 사진")["locked"], cover, label)
            self.assertEqual("가이드가 정한 첫 문단" in parts, first, label)
            self.assertEqual(sum(1 for p in parts if p.startswith(("정리", "한눈에 정리"))), 1, label)    # 정리는 한 번만
            self.assertTrue(all(len(b["part"]) <= 30 for b in layout), label)
            if kind == "기자단":
                self.assertEqual(side(out, "shape")["side"], "criteria")

    def test_locked_order_gives_no_block_order(self):
        out = decide(conds(1200, 12), locked={"order": True, "cover": True})
        self.assertEqual(out["layout"], [])
        self.assertTrue(out["order_locked"])
        self.assertEqual(out["shots"][0]["from"], "guide")
        self.assertEqual(out["size"], {"chars": 1250, "photos": 12, "chars_from": "guide", "photos_from": "guide"})

    def test_subject_photos_are_not_the_total(self):
        c = conds(800, extra=(("photo_count", {"min": 1, "subject": "수강 화면 캡처"}), ("photo_count", {"min": 1, "subject": "완성한 그림"})))
        out = decide(c, product="솔빛 수채화 수업", meet="online", words=())
        self.assertEqual((out["size"]["photos"], out["size"]["photos_from"]), (5, "ours"))
        self.assertEqual([s["scene"] for s in out["shots"] if s["from"] == "guide"], ["수강 화면 캡처", "완성한 그림"])
        self.assertIn("가이드가 허락한 화면만 찍어 주세요", out["notes"])

    def test_example_four_shortlister(self):
        """12/3 기획 6-5의 ④ (지어낸 건조대): 500자 → 훑기, 받아서 씀 → 저장, 접은 폭 → 실속, 생활용품 → 기준별로."""
        out = decide(conds(500, 10, extra=(("link", {"url": "주소"}),)), product="바람결 건조대", words=("원룸 빨래건조대",), meet="ship",
                     reason="접으면 폭 12cm", ai={"shape": "criteria"})
        self.assertEqual(out["code"], "QPVB")
        parts = [b["part"] for b in out["layout"]]
        self.assertLess(parts.index("한눈에 정리 표"), parts.index("설치"))                   # 훑기: 정리를 앞에
        self.assertEqual(parts[-3:], ["구하는 길", "링크", "마무리 · 태그"])
        self.assertEqual(sum(b["photos"] for b in out["layout"]), 10)


class DraftPayload(unittest.TestCase):
    def test_the_draft_gets_the_type_only_when_it_came(self):
        """초안 요청: PromReader를 받았을 때만 글 꼴 규칙과 칸이 붙어요. 옛 추천이면 요청 글이 전과 같아요. 제목에는 안 가요."""
        import json
        from packages.draft import draft
        keys = ("who", "situation", "reasons", "order", "type", "layout", "shots")
        old = {"who": "근처 직장인", "situation": "점심시간이 짧은", "reasons": ["매일 새로 무친 반찬"], "order": ["반찬 소개"]}
        before = f"{draft.READER_RULE}\n<reader>\n{draft.as_data(json.dumps(old, ensure_ascii=False))}\n</reader>"
        self.assertEqual(draft.reader_part(old, draft.READER_RULE, keys), before)
        new = {**old, "type": {"code": "QGVJ", "name": "지어낸 이름"}, "layout": [{"part": "총평", "chars": 50, "photos": 0}],
               "shots": [{"scene": "한 상 전체", "count": 1}]}
        sent = draft.reader_part(new, draft.READER_RULE, keys)
        self.assertIn(draft.PROMREADER_RULE, sent)
        self.assertIn('"code": "QGVJ"', sent)
        self.assertNotIn("QGVJ", draft.reader_part(new, draft.TITLE_READER_RULE, ("who", "situation", "reasons")))


if __name__ == "__main__":
    unittest.main()
