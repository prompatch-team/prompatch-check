"""가이드가 제목을 정했나 (2026-12-10): 초안·독자 엔진·점검이 같은 가이드에서 늘 같은 답을 내요.
판단은 packages/checker/engine.py의 title_lock 한 곳이에요. 가이드·가게 이름은 모두 지어낸 것이에요."""
import unittest

from packages.checker import engine
from packages.draft import draft
from packages.reader import reader

GIVEN = "달빛역 이슬결 카페 후기"


def cond(cid, kind, quote, **params):
    return {"id": cid, "type": kind, "label": f"항목 {cid}", "countable": True, "params": params,
            "guide_quote": {"text": quote, "start": 0, "end": len(quote)}}


KEYWORD = cond("k", "title_keyword", "제목 키워드: 달빛역 카페", keywords=["달빛역 카페"], pick="any")
BODY = cond("b", "keyword_count", "본문 키워드: 달빛역 카페 1회 이상", keywords=["달빛역 카페"], min=1, pick="any", scope="body")


def doc(*items):
    return {"version": "0.4", "conditions": [*(items or [KEYWORD]), BODY]}


def reader_says(conditions, guide):
    return reader.locks(conditions, guide)["title"] is not None


def draft_says(conditions, guide):
    """초안 요청에 메인 키워드 지시가 빠지면 잠근 거예요 (가이드가 정한 제목은 코드가 키워드를 더하지 않아요)."""
    asked = draft.build_request(conditions, None, guide_text=guide)["messages"][0]["content"]
    return draft.MAIN_KEYWORD_RULE not in asked


def checker_says(conditions, guide):
    """점검의 제목 낱말 반복(p3의 제목 자리)을 알리지 않으면 잠근 거예요."""
    request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "달빛역 카페 달빛역 카페 후기",
               "draft_text": "달빛역 카페에 다녀왔어요.", "photo_count": 0, "video_count": 0, "has_map": False,
               "links": [], "hashtags": [], "media": [], "guide_text": guide}
    p3 = next(p for p in engine.check(conditions, request)["principles"] if p["rule_id"] == "p3")
    return not any(s.get("field") == "title" for s in p3.get("draft_spans") or [])


class SameAnswer(unittest.TestCase):
    def answers(self, conditions, guide):
        return {"reader": reader_says(conditions, guide), "draft": draft_says(conditions, guide), "checker": checker_says(conditions, guide)}

    def test_locked_guides_lock_everywhere(self):
        cases = {
            "가이드 글에만 정한 제목": (doc(), f"작성 안내\n제목: {GIVEN}\n"),
            "항목 문장에만 정한 제목 (가이드 글 없음)": (doc(cond("t", "title_keyword", f"제목: {GIVEN}", keywords=["달빛역 카페"], pick="any")), ""),
            "그대로 쓰라는 제목 항목": (doc(cond("t", "title_keyword", "아래 제목을 그대로 써 주세요", keywords=[GIVEN], pick="any")), ""),
            "제목은 아래 그대로": (doc(cond("t", "title_keyword", "제목은 아래 그대로 써 주세요", keywords=[GIVEN], pick="any")), ""),
            "제목 형식": (doc(), "- 제목 형식: [동네] 이슬결 카페 + 자유 문구\n"),
        }
        for name, (conditions, guide) in cases.items():
            self.assertEqual(self.answers(conditions, guide), {"reader": True, "draft": True, "checker": True}, name)

    def test_word_kinds_length_rules_and_keyword_asks_lock_nowhere(self):
        for line in ("제목: 가게 이름 + 지역 키워드 중 택 2", "제목: 브랜드 이름, 키워드 하나 골라서", "제목에 키워드를 넣어 주세요",
                     "제목: 키워드 포함해서 자유롭게", "제목 키워드: 달빛역 카페", "제목: 30자 이내", "제목: 25~35자"):
            self.assertEqual(self.answers(doc(), line + "\n"), {"reader": False, "draft": False, "checker": False}, line)

    def test_phrases_the_title_must_carry_do_not_lock(self):
        """꼭 넣을 문구·표기는 제목에 그 말이 들어가야 한다는 뜻일 뿐이에요 (2026-12-10 코디네이터 판단): 어느 범위여도 잠그지 않아요.
        제목 조언(추천 틀)도 다시 나와요. 정한 말끼리 나눈 낱말은 지금처럼 제목 반복으로 세지 않아요."""
        for kind, scope in (("required_phrase", "title"), ("required_phrase", "title_and_body"), ("required_phrase", "title_body_tags"),
                            ("exact_phrase", "title")):
            params = {"phrase": "이슬결 첫 방문"} if kind == "required_phrase" else {"allowed": "이슬결 카페", "banned": ["이슬결카페"]}
            conditions = doc(KEYWORD, cond("r", kind, "제목에 그 말을 넣어 주세요", scope=scope, **params))
            self.assertEqual(self.answers(conditions, ""), {"reader": False, "draft": False, "checker": False}, (kind, scope))
            self.assertEqual(engine.title_lock(conditions), {"locked": False, "title": None})
        named = doc(cond("k", "title_keyword", "제목 키워드: 카페 후기", keywords=["카페 후기"], pick="any"),
                    cond("r", "required_phrase", "제목에 '이슬결 카페'를 넣어 주세요", phrase="이슬결 카페", scope="title"))
        request = {"version": "0.4", "input_mode": "text", "counts_source": "user", "title": "이슬결 카페 후기",
                   "draft_text": "이슬결 카페에 다녀왔어요.", "photo_count": 0, "video_count": 0, "has_map": False,
                   "links": [], "hashtags": [], "media": []}
        out = engine.check(named, request)
        self.assertTrue(any(t["kind"] == "title_pick" for t in out["tips"]))
        p3 = next(p for p in out["principles"] if p["rule_id"] == "p3")
        self.assertFalse(any(s.get("field") == "title" for s in p3.get("draft_spans") or []))

    def test_the_draft_check_agrees_without_the_guide_text(self):
        """가이드 글이 오지 않아도(옛 캠페인, 확장) 초안과 초안 점검이 같은 답이에요: 둘 다 항목 문장으로 봐요."""
        conditions = doc(cond("t", "title_keyword", f"제목: {GIVEN}", keywords=["달빛역 카페"], pick="any"))
        made = {"title": "달빛역 카페 달빛역 카페 후기", "blocks": [{"kind": "text", "text": "달빛역 카페에 다녀왔어요.",
                                                         "parts": [{"text": "달빛역 카페에 다녀왔어요.", "from": ["example"], "example": False}]}]}
        p3 = next(p for p in engine.check(conditions, draft.to_request(made, conditions=conditions))["principles"] if p["rule_id"] == "p3")
        self.assertTrue(draft.title_fixed_by_guide(conditions))
        self.assertFalse(any(s.get("field") == "title" for s in p3.get("draft_spans") or []))

    def test_the_word_for_word_title_comes_back(self):
        given = doc(cond("t", "title_keyword", "아래 제목을 그대로 써 주세요", keywords=[GIVEN], pick="any"))
        self.assertEqual(engine.title_lock(given), {"locked": True, "title": GIVEN})
        # 가이드 글의 "제목:" 줄은 잠그기만 하고 제목 글자는 주지 않아요 ("제목: 30자 이내" 같은 줄이 제목이 되지 않게)
        self.assertEqual(engine.title_lock(doc(), f"제목: {GIVEN}"), {"locked": True, "title": None})
        self.assertEqual(engine.title_lock(doc()), {"locked": False, "title": None})


if __name__ == "__main__":
    unittest.main()
