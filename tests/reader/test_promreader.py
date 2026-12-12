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
            for must in ("지도", "링크", "총평", "대표 사진"):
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
        self.assertEqual(out["size"], {"chars": 1320, "photos": 12, "chars_from": "guide", "photos_from": "guide"})      # 가이드보다 10% 넘게 (2026-12-10, 초안과 같은 목표)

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


class TextbookAndGuidePhotos(unittest.TestCase):
    """2026-12-08: 무료강의를 함께 주는 교재가 "강의"에 걸려 수업 틀(교실, 과제와 피드백)로 나왔어요. 지어낸 교재 가이드로 봐요."""

    def setUp(self):
        from tests import textbook_case as tb
        from packages.reader import reader
        self.tb = tb
        self.locked = reader.locks(tb.CONDITIONS, tb.GUIDE)

    def run_case(self, product, guide=None, meet="ship"):
        return pr.decide(self.tb.CONDITIONS, guide if guide is not None else self.tb.GUIDE, product, [], self.locked, meet, "혼자 공부하기 쉬움", "", NO_AI)

    def test_existing_examples_keep_their_industry(self):
        """업종 사전을 바꿔도 지금 있는 지어낸 예시들은 전과 같은 업종이에요 (방문·배송 둘 다. 2026-12-08 카티 결정)."""
        import json
        want = json.loads((ROOT / "tests/reader/industry_kinds.json").read_text(encoding="utf-8"))
        for path, kind in want.items():
            text = (ROOT / path).read_text(encoding="utf-8")
            req = json.loads(text) if path.endswith(".json") else {"guide_text": text}
            req = req.get("request", req)
            for meet in ("visit", "ship"):
                got = pr.industry(req.get("guide_text") or "", req.get("product_name") or "", req.get("keywords") or [], meet)["kind"]
                self.assertEqual(got, kind, (path, meet))
        self.assertEqual(want["samples/unseen/u10.md"], "교육·강의")          # 교습소 체험 수업: 교재 낱말이 하나 있어도 그대로예요

    def test_textbook_by_product_name_even_when_lecture_words_are_more(self):
        g = self.tb.GUIDE
        count = lambda kind: len(re.findall(pr.INDUSTRY[kind][0], g))
        self.assertGreater(count("교육·강의"), count("교재·도서"))                # 가이드 글만 보면 강의 쪽이 많아요
        self.assertEqual(self.run_case(self.tb.PRODUCT)["industry"]["kind"], "교재·도서")   # 제품 이름의 "워크북" 덕분이에요
        self.assertEqual(self.run_case("하루십분 영어 회화", g.replace("워크북", ""))["industry"]["kind"], "교육·강의")   # 제품 이름에 교재 낱말이 없고 강의 낱말이 더 많으면 그대로
        even = "교재 교재 교재 교재 교재와 무료강의 강의"
        self.assertEqual(self.run_case("하루십분 영어 회화", even)["industry"]["kind"], "교재·도서")     # 배송이고 교재 낱말이 더 많아요
        self.assertEqual(self.run_case("하루십분 영어 회화", even, meet="visit")["industry"]["kind"], "교재·도서")   # 방문이어도 더 많이 걸린 쪽이에요
        self.assertEqual(pr.industry("교재 제공 무료 수업 강의 수강", "", [], "ship")["kind"], "교육·강의")   # 강의 낱말이 더 많으면 배송이어도 그대로

    def test_guide_photo_conditions_come_first_and_the_ban_is_a_note(self):
        out = self.run_case(self.tb.PRODUCT)
        scenes = [s["scene"] for s in out["shots"]]
        self.assertEqual([s["from"] for s in out["shots"][1:4]], ["guide"] * 3)        # 대표 사진 바로 다음이 가이드 사진이에요
        self.assertEqual(scenes[1:4], ["교재 표지와 내부 페이지 사진", "무료강의를 틀어 두고 문제를 푸는 장면", "무료강의 재생 화면을 찍은 사진"])   # 가이드 문장 그대로
        self.assertFalse([s for s in scenes if re.search("교실|수업 장면|피드백|유료 강의", s)], scenes)
        self.assertIn("가이드: 유료 강의 화면은 넣지 마세요.", out["notes"])              # 넣지 말라는 조건은 찍을 사진이 아니라 주의예요
        with_count = {"conditions": [{"type": "photo_count", "params": {"min": 2, "subject": "펼친 내부 페이지"}}]}
        got = pr.decide(with_count, "", self.tb.PRODUCT, [], {}, "ship", "", "", NO_AI)
        self.assertEqual((got["shots"][1]["scene"], got["shots"][1]["count"], got["shots"][1]["from"]), ("펼친 내부 페이지", 2, "guide"))


class HotpotCase(unittest.TestCase):
    """2026-12-10: 단체 회식 훠궈 가게 가이드가 화장품 틀(손등 위 제형, 용기와 뚜껑)로 나왔어요. 가이드는 모두 지어낸 것이에요.
    음식점 낱말(훠궈·회식)이 사전에 없어서 가이드까지 내려갔고, 가이드의 "아이스크림" 안 "크림" 하나로 화장품이 됐어요."""

    def test_restaurant_words_pick_restaurant(self):
        for product in ("붉은솥 훠궈", "붉은솥 마라탕", "붉은솥 샤브샤브", "붉은솥 버섯전골"):
            self.assertEqual(pr.industry("", product, [], "visit")["kind"], "음식점", product)
        self.assertEqual(pr.industry("", "붉은솥", ["역삼 회식 장소"], "visit")["kind"], "음식점")
        self.assertEqual(pr.industry("- 스무 명 단체석이 있어요.", "붉은솥", [], "visit")["kind"], "음식점")

    def test_short_beauty_words_inside_other_words_are_not_beauty(self):
        for text in ("소스바와 아이스크림은 셀프예요", "생크림 듬뿍", "토너먼트 경기", "스킨십"):
            self.assertEqual(pr.industry(text, "붉은솥", [], "visit")["kind"], "기타", text)
        # "립"은 그대로예요: "드립니다" 안의 립에 걸려 화장품이 된 지어낸 예시가 있어서, 고치면 그 예시들의 업종이 바뀌어요 (카티 확인 뒤)
        for text in ("수분크림", "립밤", "촉촉한 토너", "스킨 토너"):         # 화장품 낱말은 그대로예요
            self.assertEqual(pr.industry("", text, [], "ship")["kind"], "화장품·뷰티", text)

    def test_caution_lines_do_not_pick_the_industry(self):
        head = "붉은솥 체험단 안내 (지어낸 가이드)\n- 스무 명까지 앉는 넓은 자리가 있어요.\n"
        for line in ("- 손에 핸드크림이나 립밤 바른 장면은 넣지 마세요.\n", "- 립스틱 바른 입술이 사진에 나오지 않게 해 주세요.\n"):
            self.assertEqual(pr.industry(head + line, "붉은솥", [], "visit")["kind"], "기타", line)
        # 한 문단으로 붙여 넣은 가이드: 주의 문장만 빼고 나머지 문장은 세요
        self.assertEqual(pr.industry("훠궈 맛집 붉은솥이에요. 주차 금지 구역이 있어요.", "", [], "visit")["kind"], "음식점")

    def test_hotpot_guide_gets_restaurant_shots(self):
        guide = ("붉은솥 훠궈 체험단 안내 (지어낸 가이드)\n- 단체 회식 자리로 좋은 훠궈 가게예요.\n- 소스바와 아이스크림은 셀프예요.\n"
                 "- 옆 테이블 손님 얼굴이 사진에 나오지 않게 해 주세요.\n")
        out = pr.decide(conds(1000, 10), guide, "붉은솥 훠궈", ["역삼 훠궈", "단체 회식"], {}, "visit", "", "", NO_AI)
        self.assertEqual(out["industry"]["kind"], "음식점")
        self.assertFalse([s for s in out["shots"] if re.search("제형|용기|덜어 쓰는", s["scene"])], out["shots"])

    def test_photo_cautions_are_notes_not_shots(self):
        said = ["옆 테이블 손님 얼굴이 사진에 나오지 않게 해 주세요.", "다른 테이블이 찍히지 않도록 해 주세요.", "빠지지 않게 전체 메뉴를 한 장에 담아 주세요."]
        c = {"conditions": [{"type": "judgment", "countable": False, "params": {"about": "photo"}, "guide_quote": {"text": t}} for t in said]}
        out = pr.decide(c, "\n".join(said), "붉은솥 훠궈", [], {}, "visit", "", "", NO_AI)
        scenes = [s["scene"] for s in out["shots"]]
        self.assertNotIn(said[0], scenes)
        self.assertNotIn(said[1], scenes)
        self.assertIn(said[2], scenes)                     # "빠지지 않게"는 넣으라는 말이라 찍을 사진이에요
        self.assertIn(f"가이드: {said[0]}", out["notes"])
        self.assertIn(f"가이드: {said[1]}", out["notes"])

    def test_polite_endings_are_not_lip_products(self):
        """"부탁드립니다"의 "립"을 화장품으로 셌어요 (2026-12-10). 립 제품은 립밤·립스틱·립글로스·립틴트로만 봐요."""
        guide = ("붉은솥 훠궈 체험단 안내 (지어낸 가이드)\n- 오시기 하루 전에 전화 부탁드립니다.\n- 국물 사진을 크게 부탁드립니다.\n"
                 "- 글은 일주일 안에 부탁드립니다.\n- 지도 첨부도 부탁드립니다.\n")
        self.assertEqual(pr.industry(guide, "붉은솥", [], "visit")["kind"], "음식점")
        for product in ("달빛 립밤", "달빛 립스틱", "달빛 립글로스", "달빛 립틴트"):
            self.assertEqual(pr.industry("", product, [], "ship")["kind"], "화장품·뷰티", product)


class NoNegativeContent(unittest.TestCase):
    """2026-12-12 카티 결정: "아쉬운 점" 블록은 가이드가 적어 달라고 했을 때만 둬요 (전에는 막았을 때만 뺐어요). 가이드는 지어낸 것이에요."""

    def test_no_downside_block_when_the_guide_bans_negative_content_and_its_share_goes_to_the_details(self):
        parts = lambda out: [b["part"] for b in out["layout"]]
        self.assertNotIn("아쉬운 점", parts(decide(conds(1000, 8), guide="반찬 이야기를 자세히 써 주세요.")))
        keep = decide(conds(1000, 8), guide="아쉬운 점도 적어 주세요.")
        drop = decide(conds(1000, 8), guide="광고 글이라 부정적인 이야기는 빼 주세요.")
        self.assertIn("아쉬운 점", parts(keep))
        self.assertNotIn("아쉬운 점", parts(drop))
        self.assertGreaterEqual(sum(b["chars"] for b in drop["layout"]), drop["size"]["chars"])        # 아쉬운 점 몫이 사라지지 않아요
        detail = lambda out: [b["chars"] for b in out["layout"] if b["part"] in dict(pr.INDUSTRY["음식점"][2])]
        self.assertTrue(all(a > b for a, b in zip(detail(drop)[1:], detail(keep)[1:])), (detail(drop), detail(keep)))   # 첫 블록에만 몰지 않아요
        # 가이드 항목(조건)만 있어도 봐요
        c = conds(1000, 8, extra=[("judgment", {"question": "부정적 이야기를 넣었는가"})])
        c["conditions"][-1]["label"] = "부정적 이야기 금지"
        self.assertNotIn("아쉬운 점", parts(decide(c)))
        self.assertIn("아쉬운 점", parts(decide(conds(1000, 8), guide="단점도 숨기지 말고 솔직하게 써 주세요.")))


class MeetFromGuide(unittest.TestCase):
    """2026-12-11 N2: 배달 캠페인인데 독자 AI가 만남 방식을 visit으로 내면 들어가는 길·자리·가게 앞 사진이 나왔어요 (3회차 ship, 4회차 visit).
    가이드에 배달·배송 표시만 분명하면 ship, 방문 표시만 분명하면 visit으로 코드가 바로잡아요. 둘 다 있거나 없으면 AI 답 그대로예요. 지어낸 가이드예요."""

    def meet(self, guide, ai):
        return pr.industry(guide, "이슬결 도시락", [], ai)["meet"]

    def test_only_delivery_means_ship(self):
        for guide in ("- 도시락은 택배로 보내 드려요.\n- 배송 기간은 이틀이에요.", "- 배달 앱으로 주문해 드려요.\n- 배달 온 날 드시고 써 주세요.",
                      "- 포장 수령 후 집에서 드시고 써 주세요.\n- 택배 상자도 찍어 주세요."):
            self.assertEqual(self.meet(guide, "visit"), "ship", guide)
        layout = pr.decide(conds(), "- 도시락은 택배로 보내 드려요.\n- 배송 기간은 이틀이에요.", "이슬결 도시락", [], {}, "visit", "", "", NO_AI)["layout"]
        self.assertNotIn("들어가는 길", [x["part"] for x in layout])

    def test_only_visit_means_visit(self):
        self.assertEqual(self.meet("- 매장 방문 후 써 주세요.\n- 예약 후 방문해 주세요. 사진 5장 이상", "ship"), "visit")

    def test_one_sign_alone_keeps_the_ai_answer(self):
        """2026-12-11: 표시가 한 번뿐이면 바로잡지 않아요 (코디네이터 0원 확인에서 방문 시술 가이드가 ship이 됐어요)."""
        for guide in ("- 도시락은 택배로 보내 드려요.\n- 사진 5장 이상", "- 매장 방문 후 써 주세요."):
            for ai in ("visit", "ship"):
                self.assertEqual(self.meet(guide, ai), ai, (guide, ai))

    def test_campaign_type_common_line_is_not_a_ship_sign(self):
        """방문 시술 가이드에 일정 안내 하나와 플랫폼 공통 줄("배송형은 받은 상자 사진을 꼭 넣어 주세요")이 있으면 AI 답 그대로예요."""
        care = "- 이슬결 관리실에서 등 관리를 받아요.\n- 방문 후 닷새 안에 리뷰를 올려 주세요\n- 배송형은 받은 상자 사진을 꼭 넣어 주세요"
        for guide in (care, care.replace("배송 체험은", "배송형은"), care.replace("배송 체험은", "배송 캠페인은")):
            for ai in ("visit", "ship"):
                self.assertEqual(pr.industry(guide, "", [], ai)["meet"], ai, (guide, ai))

    def test_both_none_or_denied_keep_the_ai_answer(self):
        both = "- 공방에 방문해 만들고, 작품은 택배로 보내 드려요."
        for guide in (both, "- 사진 5장 이상, 본문 1,000자 이상"):
            for ai in ("visit", "ship"):
                self.assertEqual(self.meet(guide, ai), ai, (guide, ai))
        self.assertEqual(self.meet("- 배달은 안 돼요. 사진 5장 이상", "ship"), "ship")      # 안 된다는 말은 표시로 세지 않아요
        self.assertEqual(self.meet("- 배송형 아님. 사진 5장 이상", "visit"), "visit")
        self.assertEqual(self.meet("- 방문 없이 받아서 써 주세요.", "visit"), "visit")       # '방문 없이'도 방문 표시가 아니에요 (배송 말도 없어서 AI 답 그대로)
        self.assertEqual(self.meet("- 도시락은 택배로 보내 드려요.", "online"), "online")      # 온라인은 그대로예요

    def test_platform_schedule_lines_are_not_visit_signs(self):
        """2026-12-11: 배달 가이드에 플랫폼 공통 안내("방문 후 7일 이내 포스팅", "방문 전 예약 확인")가 섞여 '둘 다'로 AI 답에 머물렀어요."""
        delivery = ("- 도시락은 택배로 보내 드려요.\n- 배송 기간은 이틀이에요.\n- 배송 받으신 날 드시고 써 주세요.\n"
                    "- 방문 후 7일 이내 포스팅해 주세요.\n- 방문 전 예약 확인 부탁드려요.\n- 방문 체험 후 리뷰를 등록해 주세요.")
        self.assertEqual(self.meet(delivery, "visit"), "ship")
        # 진짜 방문 표시가 하나 있어도 배달·배송 표시가 두 배 이상이면 받아서 쓰는 글이에요 (우리 기준)
        self.assertEqual(self.meet(delivery + "\n- 매장 방문 수령도 돼요.", "visit"), "ship")

    def test_one_parcel_line_does_not_turn_a_visit_guide_into_ship(self):
        visit = "- 매장 방문 후 드시고 써 주세요.\n- 예약 후 방문해 주세요.\n- 사은품은 택배로 보내 드려요.\n- 방문 후 3일 이내 작성해 주세요."
        for ai in ("visit", "ship"):
            self.assertEqual(self.meet(visit, ai), ai)                  # 둘 다 있고 배달 표시가 두 배가 안 돼요: AI 답 그대로
        care = "- 시술은 매장 방문으로 받아요.\n- 방문 전 예약 문의 주세요.\n- 홈케어 키트는 택배로 보내 드려요."
        for ai in ("visit", "ship"):
            self.assertEqual(self.meet(care, ai), ai)                   # 방문 시술: 공통 안내를 빼도 방문 하나·택배 하나라 AI 답
        only_visit = "- 매장 방문 후 드시고 써 주세요.\n- 예약 후 방문해 주세요.\n- 방문 후 3일 이내 작성해 주세요."
        self.assertEqual(self.meet(only_visit, "ship"), "visit")   # 방문만 (일정 안내 말고 둘)

