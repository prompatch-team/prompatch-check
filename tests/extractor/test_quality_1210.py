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

    def test_banned_words_from_the_guide_line_show_in_the_name(self):
        guide = "안내\n- '최고', '1등' 같은 말은 쓰지 말아 주세요\n- 최상, 완벽, 기적 등의 표현은 금지예요\n"
        doc, _ = build(guide, said("banned_terms", "'최고', '1등' 같은 말은 쓰지 말아 주세요", terms=[]),
                       said("banned_terms", "최상, 완벽, 기적 등의 표현은 금지예요", terms=[]))
        self.assertEqual([label for label, _ in notes(doc)],
                         ["자동으로 확인하기 어려운 부분 (쓰면 안 되는 말: 최고, 1등)", "자동으로 확인하기 어려운 부분 (쓰면 안 되는 말: 최상, 완벽, 기적)"])
        self.assertEqual({note for _, note in notes(doc)}, {"가이드가 막은 말을 쓰지 않았는지 직접 봐 주세요"})

    def test_a_caution_without_words_or_about_photos_has_its_own_name(self):
        guide = "안내\n- 과장 표현은 쓰지 말아 주세요\n- 사진에 다른 손님 얼굴이 나오지 않게 해 주세요\n"
        doc, _ = build(guide, said("banned_terms", "과장 표현은 쓰지 말아 주세요", terms=[]),
                       said("banned_terms", "사진에 다른 손님 얼굴이 나오지 않게 해 주세요", terms=[]))
        got = notes(doc)
        self.assertEqual([label for label, _ in got], ["자동으로 확인하기 어려운 부분 (쓰면 안 되는 내용)", "자동으로 확인하기 어려운 부분 (사진 주의)"])
        self.assertEqual([note for _, note in got], ['가이드의 "- 과장 표현은 쓰지 말아 …" 줄을 내 글과 직접 맞춰 봐 주세요',
                                                      '가이드의 "- 사진에 다른 손님 얼굴이…" 줄을 내 글과 직접 맞춰 봐 주세요'])

    def test_a_notice_without_a_guide_line_says_what_was_not_checked(self):
        guide = "안내\n- 사진은 넉넉히 넣어 주세요\n"
        doc, _ = build(guide, said("video_count", "동영상을 1개 이상 넣어 주세요.", min=1),
                       said("judgment", "직원분 친절함을 꼭 적어 주세요", question="친절함을 적었는가"),
                       said("<b>엉뚱한 종류</b>", "아무 데도 없는 문장"))
        got = notes(doc)
        self.assertEqual([label for label, _ in got], ["자동으로 확인하기 어려운 부분 (동영상)", "자동으로 확인하기 어려운 부분 (글 내용)",
                                                        "자동으로 확인하기 어려운 부분"])
        self.assertEqual([note for _, note in got], ["가이드의 동영상을 넣었는지 직접 봐 주세요",
                                                      "가이드에서 글 내용을 정한 줄을 직접 다시 봐 주세요",
                                                      "코드가 확인하지 못한 가이드 항목이 있어요. 가이드를 다시 봐 주세요"])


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
