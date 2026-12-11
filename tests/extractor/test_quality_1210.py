"""품질 점검 1회차(2026-12-10)에서 점검·가이드 읽기로 온 것. AI를 부르지 않아요. 가이드·가게·상품 이름은 모두 지어낸 것이에요."""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from packages.checker import engine
from packages.extractor import extract as ex

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "packages/contracts" / "conditions.schema.json").read_text(encoding="utf-8"))


def said(kind: str, quote: str, label: str = "조건", **fields) -> dict:
    return {"type": kind, "label": label, "quote": quote, **fields}


def build(guide: str, *conds) -> tuple[dict, list]:
    doc, dropped = ex.build(guide, {"campaign_type": "체험", "conditions": list(conds)})
    assert [e.message for e in Draft202012Validator(SCHEMA).iter_errors(doc)] == []
    return doc, dropped


def notes(doc: dict) -> list[tuple[str, str]]:
    """안내 항목의 (이름, 점검이 보여 줄 설명)."""
    request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": None, "draft_text": "글", "photo_count": 0,
               "video_count": 0, "has_map": False, "links": [], "hashtags": [], "media": []}
    out = engine.check(doc, request)["results"]
    by_id = {r["condition_id"]: r for r in out}
    return [(c["label"], by_id[c["id"]]["note"]) for c in doc["conditions"] if c["params"].get("unverified")]


class NoticeNames(unittest.TestCase):
    """C1·C2: "자동으로 확인하기 어려운 부분" 안내가 무엇을 볼지 말해요."""

    def test_banned_words_from_the_guide_line_are_checked_in_the_post(self):
        """막은 낱말을 코드가 가이드 줄에서 찾으면 셀 수 있는 "쓰면 안 되는 말" 항목이에요 (2026-12-11 카티 결정):
        글에 있으면 고칠 것(자리도), 없으면 지킴. "자동으로 찾지 못했어요"는 낱말을 모를 때만이에요."""
        guide = "안내\n- '최고', '1등' 같은 말은 쓰지 말아 주세요\n- 최상, 완벽, 기적 등의 표현은 금지예요\n"
        doc, _ = build(guide, said("banned_terms", "'최고', '1등' 같은 말은 쓰지 말아 주세요", terms=[]),
                       said("banned_terms", "최상, 완벽, 기적 등의 표현은 금지예요", terms=[]))
        self.assertEqual(notes(doc), [])
        bans = [c for c in doc["conditions"] if c["type"] == "banned_terms"]
        self.assertEqual([(c["label"], c["params"]["terms"], c["countable"]) for c in bans],
                         [("쓰면 안 되는 말: 최고, 1등", ["최고", "1등"], True), ("쓰면 안 되는 말: 최상, 완벽, 기적", ["최상", "완벽", "기적"], True)])
        request = lambda text: {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "지어낸 후기", "draft_text": text, "photo_count": 0,
                                "video_count": 0, "has_map": False, "links": [], "hashtags": [], "media": []}
        text = "국물이 진했어요. 이 동네 최고 맛집이에요."
        got = {r["condition_id"]: r for r in engine.check(doc, request(text))["results"]}
        first, second = (got[c["id"]] for c in bans)
        self.assertEqual(first["status"], "missing")
        self.assertEqual([text[s["start"]:s["end"]] for s in first["draft_spans"]], ["최고"])
        self.assertEqual(second["status"], "kept")
        self.assertNotIn("자동으로 찾지 못했어요", first["note"] + second["note"])

    def test_a_caution_without_words_or_about_photos_has_its_own_name(self):
        guide = "안내\n- 과장 표현은 쓰지 말아 주세요\n- 사진에 다른 손님 얼굴이 나오지 않게 해 주세요\n"
        doc, _ = build(guide, said("banned_terms", "과장 표현은 쓰지 말아 주세요", terms=[]),
                       said("banned_terms", "사진에 다른 손님 얼굴이 나오지 않게 해 주세요", terms=[]))
        self.assertEqual(notes(doc), [("자동으로 확인하기 어려운 부분 (사진 주의)", "가이드가 사진에서 피하라고 한 것이 없는지 확인해 주세요")])
        # 낱말이 없는 줄은 안내가 아니라 글 내용 항목이에요 (2026-12-11)
        self.assertEqual([(c["label"], c["guide_quote"]["text"]) for c in doc["conditions"] if not c["params"].get("unverified")],
                         [("쓰면 안 되는 내용", "- 과장 표현은 쓰지 말아 주세요")])
        # 기기에 남은 옛 안내(낱말 없는 줄)도 무엇을 볼지 말해요
        old = {"version": "0.4", "conditions": [{"id": "c1", "type": "judgment", "label": "자동으로 확인하기 어려운 부분 (쓰면 안 되는 내용)",
                                                  "countable": False, "params": {"question": ex.NOTICE_QUESTION, "unverified": True},
                                                  "guide_quote": {"text": "- 과장 표현은 쓰지 말아 주세요", "start": 0, "end": 18}}]}
        self.assertEqual(notes(old), [("자동으로 확인하기 어려운 부분 (쓰면 안 되는 내용)", "가이드가 쓰지 말라고 한 내용이 글에 없는지 확인해 주세요")])

    def test_a_notice_without_a_guide_line_says_what_was_not_checked(self):
        guide = "안내\n- 사진은 넉넉히 넣어 주세요\n"
        doc, _ = build(guide, said("video_count", "동영상을 1개 이상 넣어 주세요.", min=1),
                       said("judgment", "직원분 친절함을 꼭 적어 주세요", question="친절함을 적었는가"),
                       said("<b>엉뚱한 종류</b>", "아무 데도 없는 문장"))
        got = notes(doc)
        self.assertEqual([label for label, _ in got], ["자동으로 확인하기 어려운 부분 (동영상)", "자동으로 확인하기 어려운 부분 (글 내용)",
                                                        "자동으로 확인하기 어려운 부분"])
        self.assertEqual([note for _, note in got], ["가이드가 정한 동영상을 넣었는지 확인해 주세요",
                                                      "가이드에서 글 내용을 정한 부분을 다시 읽고 확인해 주세요",
                                                      "자동으로 확인하지 못한 가이드 항목이 있어요. 가이드를 다시 읽고 확인해 주세요"])


class NoConsLine(unittest.TestCase):
    """#7: 가이드의 부정 금지 줄("부정적인 표현은 자제" 꼴)을 AI가 놓쳐도 코드가 조건으로 남겨요. 초안의 bans_cons가 이 조건에 달려 있어요."""

    def test_a_missed_no_cons_line_becomes_a_condition(self):
        from packages.draft import draft
        for line in ("- 부정적인 표현은 자제해 주세요", "- 단점이나 아쉬운 점은 빼 주세요"):
            doc, _ = build(f"달빛역 이슬결 카페 체험단\n{line}\n- 사진 10장 이상\n")
            got = [c for c in doc["conditions"] if c["guide_quote"]["text"] == line]
            self.assertEqual([(c["type"], c["countable"], c["label"]) for c in got], [("judgment", False, "부정적인 내용 쓰지 않기")], line)
            self.assertTrue(draft.bans_cons(doc), line)

    def test_asks_to_be_honest_and_lines_already_taken_stay_as_they_are(self):
        doc, _ = build("안내\n- 아쉬운 점도 숨기지 말고 솔직하게 써 주세요\n")
        self.assertEqual(doc["conditions"], [])
        line = "- 부정적인 표현은 자제해 주세요"
        doc, _ = build(f"안내\n{line}\n", said("judgment", line, "부정 표현 금지", question="부정적인 내용이 없는가"))
        self.assertEqual([c["label"] for c in doc["conditions"]], ["부정 표현 금지"])          # AI가 이미 낸 줄에는 더하지 않아요


def checked(doc: dict, text: str = "글", title=None) -> list[tuple[str, str, str]]:
    """조건마다 (이름, 판정, 설명)."""
    request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": title, "draft_text": text, "photo_count": 0,
               "video_count": 0, "has_map": False, "links": [], "hashtags": [], "media": []}
    return [(r["label"], r["status"], r["note"]) for r in engine.check(doc, request)["results"]]


class WordlessBan(unittest.TestCase):
    """12/11: 막은 낱말이 없는 금지 줄은 "쓰면 안 되는 말" 안내가 아니라 글 내용 항목이에요 (판단 보류). 지어낸 가이드 줄이에요."""

    def test_a_negative_content_line_becomes_a_content_item(self):
        from packages.draft import draft
        line = "- 리뷰에 부정적인 이야기는 피해 주시면 좋겠어요"
        doc, _ = build(f"안내\n{line}\n- 사진 10장 이상\n", said("banned_terms", line, "금지어", terms=[]))
        got = [c for c in doc["conditions"] if c["guide_quote"]["text"] == line]
        self.assertEqual([(c["type"], c["countable"], c["label"], c["params"].get("unverified")) for c in got],
                         [("judgment", False, ex.NO_CONS_LABEL, None)])
        self.assertEqual(notes(doc), [])                                                    # "자동으로 확인하기 어려운 부분" 안내는 없어요
        self.assertEqual(checked(doc), [(ex.NO_CONS_LABEL, "hold", "부정적인 내용이 글에 없는지 확인해 주세요")])
        # 초안: 가이드 글 없이 항목만으로도 부정 금지를 알아보고, 메모의 아쉬운 점은 빼고 한 줄로 알려요 (12/10 규칙)
        self.assertTrue(draft.bans_cons(doc))
        (n,) = draft.memo_cons_notes({"blocks": []}, doc, "의자가 딱딱해서 아쉬웠음")
        self.assertTrue(n["note"].endswith("줄은 뺐어요. 가이드가 부정적인 내용을 막았어요"), n)

    def test_other_wordless_ban_lines_ask_to_check_the_content(self):
        line = "- 과장된 표현은 넣지 말아 주세요"
        doc, _ = build(f"안내\n{line}\n", said("banned_terms", line, "금지어", terms=[]))
        self.assertEqual([(c["type"], c["countable"], c["label"]) for c in doc["conditions"]], [("judgment", False, "쓰면 안 되는 내용")])
        self.assertEqual(checked(doc), [("쓰면 안 되는 내용", "hold", "가이드가 쓰지 말라고 한 내용이 글에 없는지 확인해 주세요")])
        # 글 AI는 이름과 물음만 받아요: 무엇을 막았는지 물음에 가이드 줄이 들어 있어요
        from packages.extractor import judge
        (c,) = judge.qualitative(doc)
        self.assertIn("과장된 표현은 넣지 말아 주세요", judge.question(c))

    def test_a_near_miss_quote(self):
        """인용이 닮기만 했으면: 부정적인 내용 줄은 글 내용 항목 하나, 다른 줄은 전처럼 안내예요."""
        line = "- 리뷰에 부정적인 이야기는 피해 주시면 좋겠어요"
        doc, _ = build(f"안내\n{line}\n", said("banned_terms", "리뷰에 부정적인 이야기는 피해 주세요", "금지어", terms=[]))
        self.assertEqual([(c["label"], c["guide_quote"]["text"]) for c in doc["conditions"]], [(ex.NO_CONS_LABEL, line)])
        line = "- 과장된 표현은 넣지 말아 주세요"
        doc, _ = build(f"안내\n{line}\n", said("banned_terms", "과장된 표현은 넣지 마세요", "금지어", terms=[]))
        self.assertEqual(notes(doc), [("자동으로 확인하기 어려운 부분 (쓰면 안 되는 내용)", "가이드가 쓰지 말라고 한 내용이 글에 없는지 확인해 주세요")])

    def test_a_line_with_long_words_is_still_checked(self):
        """낱말이 길어 이름에 다 못 붙여도 코드가 찾은 낱말로 글을 직접 봐요 (2026-12-11 카티 결정. 전에는 안내로 남겼어요)."""
        words = ["첫째로아주긴지어낸금지낱말", "둘째로아주긴지어낸금지낱말", "셋째로아주긴지어낸금지낱말", "넷째로아주긴지어낸금지낱말"]
        line = "- " + ", ".join(f"'{w}'" for w in words) + " 같은 말은 쓰지 마세요"
        doc, _ = build(f"안내\n{line}\n", said("banned_terms", line, "금지어", terms=[]))
        (c,) = doc["conditions"]
        self.assertEqual((c["type"], c["countable"], c["params"]["terms"]), ("banned_terms", True, words))
        self.assertLessEqual(len(c["label"]), ex.MAX_LABEL)

    def test_known_words_not_in_the_text_stay_kept(self):
        line = "- '최고'라는 말은 쓰지 마세요"
        doc, _ = build(f"안내\n{line}\n", said("banned_terms", line, "쓰면 안 되는 말", terms=["최고"]))
        self.assertEqual(checked(doc, "라떼가 고소했어요.", "이슬결 카페 후기"), [("쓰면 안 되는 말", "kept", "쓰면 안 되는 말이 없어요")])


class DisclosureSlot(unittest.TestCase):
    """#3: 협찬 문구에 이름 자리("[매장명]", "○○")를 그대로 두면 지킴이 아니에요. 채운 이름은 아무 이름이나 맞아요."""
    PHRASE = "본 포스팅은 [매장명]으로부터 음료를 제공받아 작성되었습니다."

    def status(self, first_line):
        doc = {"version": "0.4", "conditions": [{"id": "c1", "type": "disclosure", "label": "협찬 문구", "countable": True,
                                                  "params": {"phrase": self.PHRASE, "position": "top"},
                                                  "guide_quote": {"text": self.PHRASE, "start": 0, "end": len(self.PHRASE)}}]}
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "이슬결 카페 후기",
                   "draft_text": first_line + "\n\n라떼를 마셨어요.", "photo_count": 0, "video_count": 0, "has_map": False,
                   "links": [], "hashtags": [], "media": []}
        return engine.check(doc, request)["results"][0]["status"]

    def note(self, first_line):
        doc = {"version": "0.4", "conditions": [{"id": "c1", "type": "disclosure", "label": "협찬 문구", "countable": True,
                                                  "params": {"phrase": self.PHRASE, "position": "top"},
                                                  "guide_quote": {"text": self.PHRASE, "start": 0, "end": len(self.PHRASE)}}]}
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "이슬결 카페 후기",
                   "draft_text": first_line + "\n\n라떼를 마셨어요.", "photo_count": 0, "video_count": 0, "has_map": False,
                   "links": [], "hashtags": [], "media": []}
        return engine.check(doc, request)["results"][0]["note"]

    def test_left_slots_are_not_kept_and_real_names_are(self):
        self.assertEqual(self.status(self.PHRASE), "hold")
        self.assertEqual(self.status("본 포스팅은 이슬결 카페로부터 음료를 제공받아 작성되었습니다."), "kept")

    def test_blank_in_the_name_slot_is_the_same_hold(self):
        """2026-12-10: 초안은 이름을 모르면 이름 자리를 ○○로 채워요. "[매장명]"을 남긴 것과 같은 직접 확인이에요."""
        for blank in ("○○", "OO"):
            line = f"본 포스팅은 {blank}으로부터 음료를 제공받아 작성되었습니다."
            self.assertEqual((self.status(line), self.note(line)), ("hold", self.note(self.PHRASE)), blank)
        self.assertEqual(self.status("본 포스팅은 ○○로부터 음료를 제공받아 작성되었습니다."), "hold")       # 받침 없는 조사도 같아요

    def test_blank_elsewhere_or_no_phrase_stays_missing(self):
        self.assertEqual(self.status("본 포스팅은 이슬결 카페로부터 ○○를 제공받아 작성되었습니다."), "missing")
        self.assertEqual(self.status("라떼가 맛있었어요."), "missing")


# 강조사항 칸 형식 꼴 (2026-12-10 코디네이터가 가려서 알려 준 칸 모양). 값은 모두 지어낸 것이에요
NOTE_GUIDE = """[달빛동] 이슬결 카페
블로그 | 방문형 | 맛집
이슬결 카페 체험단

체험단 일정
- 모집 12.01 ~ 12.05
- 체험&리뷰 12.06 ~ 12.20

📌 방문 전에 꼭 읽어 주세요
STEP1. 예약하기
STEP2. 방문하기

주최자: 이슬결 카페

제공서비스/물품
음료 2잔과 디저트 1개

방문 주소
달빛동 1길 2

방문 및 예약 안내
전화로 예약해 주세요

키워드 정보
달빛역카페
이슬결카페
달빛동디저트

체험단 미션 (블로그)
- 키워드
- 15장 이상
- 1,000자
- 지도 첨부
- 동영상 or GIF
- 공정위 표기

★시그니처 라떼 필수 주문★
1.가게 정보 소개
가게 분위기를 적어 주세요

공정위 문구(배너)
📍공정위문구 이용 가이드 : https://example.invalid/banner
"""


class ReviewnoteForm(unittest.TestCase):
    """#9·#10: 이 플랫폼의 고정 칸(키워드 정보, 체험단 미션)을 코드가 읽어요. AI가 놓쳐도 키워드·글자 수·사진·지도가 나와요."""

    def test_the_form_is_known_by_its_fields(self):
        self.assertEqual(ex.detect_form(NOTE_GUIDE), "reviewnote")
        press = NOTE_GUIDE.replace("블로그 | 방문형 | 맛집", "블로그 | 기자단 | 맛집").split("체험단 미션 (블로그)")[0] + "체험단 미션 (블로그)\n자세한 원고는 당첨 뒤에 보내 드려요\n"
        self.assertEqual(ex.detect_form(press), "reviewnote")
        for name in ("guide-03.md", "guide-sample-2.md", "guide-08.md", "guide-sample.md"):           # 다른 형식은 그대로예요
            guide = (ROOT / "samples" / name).read_text(encoding="utf-8")
            self.assertEqual(ex.detect_form(guide), {"guide-03.md": "reviewplace", "guide-sample-2.md": "reviewplace"}.get(name), name)

    def test_keywords_and_missions_become_conditions(self):
        doc, _ = build(NOTE_GUIDE)
        got = {c["type"]: c["params"] for c in doc["conditions"] if c.get("source") == "rule"}
        self.assertEqual(got["keyword_count"], {"keywords": ["달빛역카페", "이슬결카페", "달빛동디저트"], "min": 1, "pick": "any", "scope": "body"})
        self.assertEqual(got["length"]["min"], 1000)
        self.assertEqual(got["map"], {"position": None})
        self.assertEqual(got["disclosure"], {"phrase": None, "position": None})
        photos = sorted((c["params"] for c in doc["conditions"] if c["type"] == "photo_count"), key=lambda p: p["min"])
        self.assertEqual(photos, [{"min": 1, "gif": True, "include_video": True}, {"min": 15}])
        self.assertFalse([c for c in doc["conditions"] if "라떼" in c["guide_quote"]["text"] and c["type"] == "required_phrase"])

    def test_a_press_guide_has_no_missions_to_read(self):
        press = NOTE_GUIDE.split("체험단 미션 (블로그)")[0] + "체험단 미션 (블로그)\n자세한 원고는 당첨 뒤에 보내 드려요\n"
        doc, _ = build(press)
        self.assertEqual([c["type"] for c in doc["conditions"] if c.get("source") == "rule" and c["type"] != "keyword_count"], [])


class JudgeSkipsExamples(unittest.TestCase):
    """#32: AI 판단이 초안의 [예시] 문장을 근거로 대면 그 판단을 믿지 않고 직접 확인으로 둬요."""

    def test_example_sentence_is_not_evidence(self):
        from packages.extractor import judge
        doc = {"version": "0.4", "conditions": [{"id": "q1", "type": "judgment", "label": "부정적인 내용 쓰지 않기", "countable": False,
                                                  "params": {"question": "단점을 쓰지 않았는가"},
                                                  "guide_quote": {"text": "단점은 쓰지 말아 주세요", "start": 0, "end": 12}}]}
        text = "라떼가 부드러웠어요.\n\n[예시] 미리 알았으면 좋았을 점도 보였어요."
        llm = lambda request: ({"results": [{"id": "q1", "status": "missing", "reason": "아쉬운 점이 있어요", "quote": "미리 알았으면 좋았을 점도 보였어요"}]}, None)
        got = judge.judge(doc, text, llm=llm, mode="full")[0][0]
        self.assertEqual(got["status"], "hold")
        self.assertIn(judge.EXAMPLE_REASON, got["note"])
        own = lambda request: ({"results": [{"id": "q1", "status": "missing", "reason": "아쉬운 점이 있어요", "quote": "라떼가 부드러웠어요"}]}, None)
        self.assertEqual(judge.judge(doc, text, llm=own, mode="full")[0][0]["status"], "missing")


class InstructionLines(unittest.TestCase):
    """#11: 방문 때 할 일·예약 때 할 말·미션 이름 줄을 AI가 꼭 넣을 문구로 내도 글에 넣을 문구로 두지 않아요. 문장은 모두 지어낸 것이에요."""

    def phrase(self, line, phrase):
        guide = f"달빛역 이슬결 카페 체험단\n{line}\n사진은 10장 이상 올려 주세요\n"
        doc, _ = build(guide, {"type": "required_phrase", "label": "문구", "phrase": phrase, "quote": line})
        return [(c["type"], c["params"]) for c in doc["conditions"] if c["guide_quote"]["text"] == line]

    def test_visit_and_booking_lines_are_outside_the_post(self):
        for line, phrase in (("☆달빛 파르페는 꼭 주문해 주세요☆", "달빛 파르페는 꼭 주문해 주세요"),
                             ("예약 전화 때 이슬결 체험단이라고 알려 주세요", "이슬결 체험단"),
                             ("입실 오후 3시 · 퇴실 오전 11시", "입실 오후 3시")):
            self.assertEqual(self.phrase(line, phrase), [("outside_draft", {"what": "방문 때 할 일"})], line)

    def test_mission_names_are_dropped(self):
        for line, phrase in (("- 키워드", "키워드"), ("- 지도 첨부", "지도 첨부"), ("- 공정위 표기", "공정위 표기")):
            self.assertEqual([t for t, _ in self.phrase(line, phrase) if t == "required_phrase"], [], line)

    def test_lines_asking_for_the_post_stay(self):
        line = "본문에 '달빛 파르페 주문 완료' 문구를 넣어 주세요"
        self.assertEqual(self.phrase(line, "달빛 파르페 주문 완료"), [("required_phrase", {"phrase": "달빛 파르페 주문 완료", "scope": "body"})])


class DisclosureFragment(unittest.TestCase):
    """#13: 가이드가 "…임을 알려 주세요"처럼 내용을 설명한 말은 글자 그대로 넣을 협찬 문구가 아니에요."""

    def disclosure(self, line, phrase):
        doc, _ = build(f"이슬결 체험단\n{line}\n", {"type": "disclosure", "label": "협찬 문구", "phrase": phrase, "position": "top", "quote": line})
        return [c["params"] for c in doc["conditions"] if c["type"] == "disclosure"]

    def test_described_content_is_not_a_fixed_phrase(self):
        self.assertEqual(self.disclosure("첫 줄에 이슬결 체험단에서 지원받은 상품임을 알려 주세요", "이슬결 체험단에서 지원받은 상품"),
                         [{"phrase": None, "position": "top"}])

    def test_a_whole_sentence_stays(self):
        line = "첫 줄에 '이슬결 체험단에서 상품을 지원받아 작성했어요'라고 적어 주세요"
        self.assertEqual(self.disclosure(line, "이슬결 체험단에서 상품을 지원받아 작성했어요"),
                         [{"phrase": "이슬결 체험단에서 상품을 지원받아 작성했어요", "position": "top"}])


class TitleNeedsName(unittest.TestCase):
    """#22: 제목에 상품명·가게 이름을 꼭 넣으라는 줄은 제목 항목이 돼요. 이름은 점검 요청에 없어서 점검은 직접 확인으로 둬요."""

    def title(self, line, *conds):
        doc, _ = build(f"달빛역 이슬결 카페 체험단\n{line}\n", *conds)
        return [c["params"]["keywords"] for c in doc["conditions"] if c["type"] == "title_keyword"]

    def test_name_in_title_lines(self):
        self.assertEqual(self.title("제목에 상품명은 빠지지 않게 넣어 주세요"), [["상품명"]])
        self.assertEqual(self.title("가게 이름을 제목 앞쪽에 꼭 적어 주세요"), [["가게명"]])

    def test_no_rule_when_banned_or_already_read(self):
        self.assertEqual(self.title("제목에 상품명은 넣지 말아 주세요"), [])
        line = "제목에 '달빛역카페'를 넣고 상품명도 꼭 넣어 주세요"
        ai = {"type": "title_keyword", "label": "제목 키워드", "keywords": ["달빛역카페"], "quote": line}
        self.assertEqual(self.title(line, ai), [["달빛역카페"], ["상품명"]])           # AI가 키워드만 읽었으면 이름 항목을 더해요
        both = {**ai, "keywords": ["달빛역카페", "상품명"]}
        self.assertEqual(self.title(line, both), [["달빛역카페", "상품명"]])             # 이미 읽었으면 더하지 않아요

    def test_check_asks_to_confirm_the_name(self):
        doc, _ = build("이슬결 카페 체험단\n제목에 상품명은 빠지지 않게 넣어 주세요\n")
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "달빛역 카페 후기", "draft_text": "글",
                   "photo_count": 0, "video_count": 0, "has_map": False, "links": [], "hashtags": [], "media": []}
        got = [r for r in engine.check(doc, request)["results"] if r["label"].startswith("제목")]
        self.assertEqual([r["status"] for r in got], ["hold"])


if __name__ == "__main__":
    unittest.main()


class ContactAsk(unittest.TestCase):
    """연락처를 소개해 달라는 가이드 줄 (2026-12-11 카티 결정): AI가 놓쳤거나, 같은 줄의 지도 항목 때문에 버려져도 코드가 글 내용 항목으로 남겨요.
    가이드 줄은 모두 지어낸 말이에요."""

    def test_a_contact_line_becomes_a_held_content_item(self):
        line = "- 마지막 문단에 찾아오는 길 지도를 붙이고 가게 연락처도 꼭 넣어 주세요"
        guide = f"달무리 공방 체험 안내\n{line}\n- 사진 12장 이상\n"
        for conds in ((said("map", line, "지도 넣기"),), (said("map", line, "지도 넣기"), said("judgment", line, "지도와 연락처", question="연락처를 넣었는가"))):
            doc, _ = build(guide, *conds)
            got = [c for c in doc["conditions"] if c["label"] == ex.CONTACT_LABEL]
            self.assertEqual([(c["type"], c["countable"], c["guide_quote"]["text"]) for c in got], [("judgment", False, line)])
            self.assertIn((ex.CONTACT_LABEL, "hold"), [(l, s) for l, s, _ in checked(doc)])

    def test_lines_that_do_not_ask_for_it_are_left_alone(self):
        for line in ("- 예약은 체험권에 적힌 연락처로 해 주세요", "- 가게 연락처는 글에 적지 말아 주세요"):
            doc, _ = build(f"달무리 공방 체험 안내\n{line}\n- 사진 12장 이상\n")
            self.assertEqual([c for c in doc["conditions"] if c["label"] == ex.CONTACT_LABEL], [])
        # AI가 이미 연락처 항목을 냈으면 하나만이에요
        line = "- 가게 연락처 기재 부탁드려요"
        doc, _ = build(f"안내\n{line}\n", said("judgment", line, "가게 연락처 넣기", question="연락처를 적었는가"))
        self.assertEqual(sum("연락처" in c["label"] for c in doc["conditions"]), 1)


class WriteAboutLines(unittest.TestCase):
    """"○○를 본문에 적어 주세요"처럼 적을 내용을 말하는 줄은 그대로 넣을 문구가 아니라 적을 내용이에요 (2026-12-11 카티 결정). 가이드 줄은 지어낸 말이에요."""

    def test_unquoted_things_to_write_about_become_content_items(self):
        line = "- 주차 가능 여부와 브레이크 타임을 본문에 꼭 적어 주세요"
        doc, _ = build(f"달무리 공방 안내\n{line}\n", said("required_phrase", line, "주차 문구", phrase="주차 가능 여부"),
                       said("required_phrase", line, "브레이크 문구", phrase="브레이크 타임"))
        got = [(c["type"], c["countable"], c["label"]) for c in doc["conditions"] if c["guide_quote"]["text"] == line]
        self.assertEqual(sorted(got), [("judgment", False, "본문에 적을 내용: 브레이크 타임"), ("judgment", False, "본문에 적을 내용: 주차 가능 여부")])

    def test_quoted_phrases_and_disclosure_words_stay_phrases(self):
        for line, phrase in (("- '달무리 공방에서 빚은 그릇이에요' 문구를 본문에 적어 주세요", "달무리 공방에서 빚은 그릇이에요"),
                             ("- 제공받아 작성했다는 내용을 글에 적어 주세요", "제공받아 작성했다"),
                             ("- 상호는 달무리공방으로 표기해서 본문에 적어 주세요", "달무리공방")):
            doc, _ = build(f"안내\n{line}\n", said("required_phrase", line, "문구", phrase=phrase))
            self.assertEqual([c for c in doc["conditions"] if c["type"] == "judgment"], [], line)      # 문구(또는 협찬 표시)로 남아요
