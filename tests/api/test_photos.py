"""사진 확인 서버 시험 (/api/photos, packages/checker/photo_rules.py). 실행: python -m unittest tests.api.test_photos

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 사진은 samples/photos/의 지어낸 것(코드로 그린 것)이에요.
- 상태가 바뀌는 규칙: AI만으로 "고칠 것"을 만들지 않고, 협찬 표시는 AI만으로 "잘 지킨 것"도 만들지 않아요.
- 받은 사진과 AI가 읽은 글자가 기록·파일에 남지 않는지. 기록은 사진 수, 오류 종류, 토큰 수, 걸린 시간뿐인지.
- 있던 주소(/api/check 등)의 크기 한도와 결과가 그대로인지.
"""
import base64
import contextlib
import io
import itertools
import json
import logging
import unittest
from pathlib import Path
from unittest import mock

from packages.extractor import client as ai_client
from packages.extractor import photos as ai_photos
from packages.checker import engine, photo_rules as photos
from tests.api.test_server import ROOT, ServerCase, captured, load, server

SECRET_TEXT = "아무도몰라야하는사진속글자"            # 기록에 새면 안 되는 표시 글자 (AI가 사진에서 읽은 척하는 글)
DISCLOSURE = "업체로부터 제품을 제공받아 작성했어요"
BANNED = ("살펴봤어요", "분석 결과", "판정", "추출", "인용", "조건", "원문", "정적", "검토", "원고", "보류", "판단")   # docs/plain-words.md
USAGE = {"input_tokens": 1234, "output_tokens": 56}


def image(name: str) -> str:
    return base64.b64encode((ROOT / "samples" / "photos" / name).read_bytes()).decode("ascii")


def picture(n, kind="photo", top=False, name="photo-plain.jpg"):
    return {"n": n, "kind": kind, "top": top, "image": image(name)}


def request(text="오늘은 시험카페에 다녀왔어요.\n\n라떼가 고소하고 자리가 넓었어요.", banner=False, title="시험카페 라떼 후기"):
    """확장에서 읽은 글 모양의 점검 요청. 글자 협찬 문구가 없으면 p1은 고칠 것, 맨 위 배너(주소로 알아봄)가 있으면 잘 지킨 것이에요."""
    return {"version": "0.4", "input_mode": "html", "counts_source": "parsed", "title": title, "draft_text": text,
            "photo_count": 3, "video_count": 0, "has_map": False, "links": [], "hashtags": [], "media": [],
            "banner_count": 1 if banner else 0, "banner_top": banner}


def cond(cid, kind, countable=True, **params):
    return {"id": cid, "type": kind, "label": f"항목 {cid}", "countable": countable, "params": params,
            "guide_quote": {"text": "가이드 문장", "start": 0, "end": 6}}


def doc(*conds):
    return {"version": "0.4", "conditions": list(conds)}


def p1_of(result):
    return next(p for p in result["principles"] if p["rule_id"] == "p1")


class PhotoCase(ServerCase):
    def setUp(self):
        super().setUp()
        self.answers, self.calls = {}, []

        def llm(req):
            self.calls.append(req)
            schema = req["output_config"]["format"]["schema"]
            stage = "find" if schema is ai_photos.FIND_SCHEMA else "read" if schema is ai_photos.READ_SCHEMA else "show"
            answer = self.answers[stage]
            if isinstance(answer, Exception):
                raise answer
            return answer, dict(USAGE)
        patcher = mock.patch.object(ai_photos, "call_llm", llm)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, stage, pictures, conditions=None, req=None, **kw):
        payload = {"version": "0.4", "stage": stage, "pictures": pictures}
        if stage != "find":
            payload.update(conditions=conditions or doc(), request=req or request())
        return self.post("/api/photos", payload, **kw)

    def read(self, pictures, items, conditions=None, req=None):
        self.answers["read"] = {"items": items}
        r = self.ask("read", pictures, conditions, req)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(server.shape_errors("photo-result", r.json()), [])
        return r.json()


class Find(PhotoCase):
    def test_find_returns_numbers_to_read_again_and_tips(self):
        pictures = [picture(1, "banner", True, "banner-clear.jpg"), picture(2), picture(3, "sticker", name="sticker-disclosure.jpg"),
                    picture(4, name="photo-face.jpg"), picture(5, name="photo-plate.jpg"), picture(6, name="photo-sign.jpg")]
        self.answers["find"] = {"text": [6, 3], "disclosure": [3], "face": [4, 99], "plate": [5]}
        r = self.ask("find", pictures)
        self.assertEqual(r.status_code, 200, r.text)
        got = r.json()
        self.assertEqual(server.shape_errors("photo-result", got), [])
        self.assertEqual(got["flagged"], [1, 3, 6])                       # 협찬 표시로 보이는 것, 주소로 알아본 배너, 글자가 든 것
        self.assertEqual((got["principles"], got["results"]), ([], []))   # 1차는 번호와 팁만. 결과를 바꾸지 않아요
        self.assertEqual([(t["kind"], t["tip_id"]) for t in got["tips"]], [("photo_face", "photo-face"), ("photo_plate", "photo-plate")])
        self.assertIn("4번째 그림에 얼굴이 보여요", got["tips"][0]["note"])
        self.assertIn("5번째 그림에 차 번호가 보여요", got["tips"][1]["note"])
        self.assertEqual(len(self.calls), 1)

    def test_at_most_eight_pictures_are_read_again(self):
        pictures = [picture(n) for n in range(1, 13)]
        self.answers["find"] = {"text": list(range(1, 13)), "disclosure": [12, 11], "face": [], "plate": []}
        got = self.ask("find", pictures).json()
        self.assertEqual(len(got["flagged"]), server.MAX_READ_PICTURES)
        self.assertTrue({11, 12} <= set(got["flagged"]))                 # 협찬 표시로 보이는 것이 먼저예요


class Disclosure(PhotoCase):
    def test_text_seen_in_a_top_picture_makes_it_look_yourself_not_kept(self):
        """글자 협찬 문구가 없어 고칠 것인데 맨 위 스티커에서 협찬 문구를 또렷하게 읽음 → 직접 볼 것까지 (잘 지킨 것은 아니에요)."""
        static = engine.check(doc(), request())
        self.assertEqual(p1_of(static)["status"], "missing")
        got = self.read([picture(1, "sticker", True, "sticker-disclosure.jpg")], [{"n": 1, "text": "협찬 제공받았어요", "legible": "clear"}])
        (p1,) = got["principles"]
        self.assertEqual((p1["rule_id"], p1["status"]), ("p1", "hold"))
        self.assertTrue(p1["note"].startswith("AI 참고: 1번째 그림에 협찬 표시가 보여요. 또렷하게 보이는지 직접 확인해 주세요"))
        self.assertEqual({k: p1[k] for k in ("label", "basis")}, {k: p1_of(static)[k] for k in ("label", "basis")})

    def test_spacing_in_the_read_text_does_not_matter(self):
        got = self.read([picture(2, "photo", True)], [{"n": 2, "text": "제 공 받 아 작성", "legible": "clear"}])
        self.assertEqual(p1_of(got)["status"], "hold")

    def test_faint_banner_turns_kept_into_look_yourself(self):
        """주소로 알아본 맨 위 배너로 잘 지킨 것인데, 그 배너 글자가 흐림 → 직접 볼 것."""
        req = request(banner=True)
        self.assertEqual((p1_of(engine.check(doc(), req))["status"], p1_of(engine.check(doc(), req))["draft_spans"]), ("kept", []))
        banner = [picture(1, "banner", True, "banner-faint.jpg")]
        for legible in ("faint", "unreadable"):
            p1 = p1_of(self.read(banner, [{"n": 1, "text": "", "legible": legible}], req=req))
            self.assertEqual(p1["status"], "hold", legible)
            self.assertTrue(p1["note"].startswith("AI 참고: 1번째 그림의 협찬 글자가 흐려 보여요. 직접 확인해 주세요"), p1["note"])
        clear = p1_of(self.read(banner, [{"n": 1, "text": DISCLOSURE, "legible": "clear"}], req=req))
        self.assertEqual(clear["status"], "kept")                         # 코드가 이미 잘 지킨 것으로 본 것이라 그대로예요
        self.assertTrue(clear["note"].startswith("AI 참고: 맨 위 배너(1번째 그림)의 글자가 또렷해 보여요"))

    def test_banner_without_a_clear_disclosure_turns_kept_into_look_yourself(self):
        """주소로 알아본 맨 위 배너라도, 읽은 글자에 분명한 협찬 표현이 없으면 직접 볼 것이에요 (글자 협찬 문구와 같은 목록).
        AI 확인을 끈 사람은 이 주소를 부르지 않아서, 지금처럼 주소와 자리로만 잘 지킨 것이에요."""
        req = request(banner=True)
        self.assertEqual(p1_of(engine.check(doc(), req))["status"], "kept")          # 코드만으로는 잘 지킨 것 (끈 사람이 보는 결과)
        banner = [picture(1, "banner", True, "banner-clear.jpg")]
        only = p1_of(self.read(banner, [{"n": 1, "text": "체험단 리뷰", "legible": "clear"}], req=req))
        self.assertEqual(only["status"], "hold")
        self.assertTrue(only["note"].startswith("AI 참고: 맨 위 배너(1번째 그림)에서 분명한 협찬 표현을 못 찾았어요. 직접 확인해 주세요. "
                                                "'체험단'만으로는 협찬인지 알기 어려워요"), only["note"])
        other = p1_of(self.read(banner, [{"n": 1, "text": "시험카페 가을 행사", "legible": "clear"}], req=req))
        self.assertEqual(other["status"], "hold")
        self.assertIn("읽은 글자에 '제공받아' 같은 협찬 표현이 없었어요", other["note"])
        blank = p1_of(self.read(banner, [{"n": 1, "text": "", "legible": "none"}], req=req))
        self.assertEqual(blank["status"], "hold")
        self.assertTrue(blank["note"].startswith("AI 참고: 맨 위 배너(1번째 그림)에서 글자를 읽지 못했어요. 직접 확인해 주세요"))
        # 분명한 표현이 함께 있으면('체험단으로 제품을 제공받아') 잘 지킨 것 그대로예요
        both = p1_of(self.read(banner, [{"n": 1, "text": "체험단으로 제품을 제공받아 썼어요", "legible": "clear"}], req=req))
        self.assertEqual(both["status"], "kept")
        # 맨 위가 아닌 배너, 배너가 아닌 맨 위 사진은 이 규칙으로 낮추지 않아요
        lower = self.read([picture(4, "banner", False, "banner-clear.jpg")], [{"n": 4, "text": "체험단", "legible": "clear"}], req=req)
        photo = self.read([picture(1, "photo", True)], [{"n": 1, "text": "체험단", "legible": "clear"}], req=req)
        self.assertEqual((lower["principles"], photo["principles"]), ([], []))

    def test_lower_picture_only_keeps_the_status_and_says_move_it_up(self):
        got = self.read([picture(7, name="photo-tall.jpg")], [{"n": 7, "text": "소정의 원고료를 지원받았어요", "legible": "clear"}])
        p1 = p1_of(got)
        self.assertEqual(p1["status"], "missing")
        self.assertTrue(p1["note"].startswith("AI 참고: 7번째 그림에 협찬 표시가 있어요. 글 맨 위로 옮겨 주세요"))

    def test_nothing_changes_without_a_clear_disclosure(self):
        """읽은 글자가 협찬 문구가 아니거나('체험단'만, 간판), 흐리거나, 글자가 없으면 아무것도 바꾸지 않아요."""
        top = [picture(1, "sticker", True)]
        for item in ({"n": 1, "text": "체험단", "legible": "clear"}, {"n": 1, "text": "시험카페", "legible": "clear"},
                     {"n": 1, "text": DISCLOSURE, "legible": "faint"}, {"n": 1, "text": "", "legible": "none"},
                     {"n": 1, "text": DISCLOSURE, "legible": "none"}):
            got = self.read(top, [item])
            self.assertEqual((got["principles"], got["results"]), ([], []), item)

    def test_text_disclosure_in_the_post_is_left_alone(self):
        """글자 협찬 문구로 잘 지킨 것은 사진으로 바꾸지 않아요 (배너가 흐려도요)."""
        req = request(text=f"{DISCLOSURE}.\n\n라떼가 고소했어요.", banner=True)
        self.assertTrue(p1_of(engine.check(doc(), req))["draft_spans"])
        got = self.read([picture(1, "banner", True, "banner-faint.jpg")], [{"n": 1, "text": "", "legible": "unreadable"}], req=req)
        self.assertEqual(got["principles"], [])

    def test_guide_disclosure_item_follows_the_same_rule_unless_the_guide_fixed_the_phrase(self):
        free, fixed = cond("d1", "disclosure", phrase=None, position="top"), cond("d2", "disclosure", phrase="시험 협찬 문구입니다", position="top")
        conditions = doc(free, fixed)
        static = {r["condition_id"]: r["status"] for r in engine.check(conditions, request())["results"]}
        self.assertEqual(static, {"d1": "missing", "d2": "missing"})
        got = self.read([picture(1, "sticker", True)], [{"n": 1, "text": DISCLOSURE, "legible": "clear"}], conditions=conditions)
        self.assertEqual([(r["condition_id"], r["status"]) for r in got["results"]], [("d1", "hold")])     # 문구를 정한 d2는 그대로
        self.assertTrue(got["results"][0]["note"].startswith("AI 참고: 1번째 그림에 협찬 표시가 보여요"))
        # 가이드가 정한 문구를 사진에서 읽은 것도 협찬 문구로 봐요 (p1)
        seen = self.read([picture(1, "sticker", True)], [{"n": 1, "text": "시험 협찬 문구입니다", "legible": "clear"}], conditions=conditions)
        self.assertEqual(p1_of(seen)["status"], "hold")

    def test_ai_alone_never_makes_missing_and_never_makes_disclosure_kept(self):
        """AI가 무엇을 답해도: 고칠 것이 새로 생기지 않고, 고칠 것·직접 볼 것이 잘 지킨 것이 되지 않아요."""
        texts = (DISCLOSURE, "체험단", "", SECRET_TEXT)
        for banner, top, kind, legible, text in itertools.product((False, True), (False, True), ("photo", "banner", "sticker"),
                                                                  ai_photos.LEGIBLE, texts):
            req = request(banner=banner)
            before = p1_of(engine.check(doc(), req))["status"]
            patch = photos.disclosure_patch(doc(), req, [{"n": 1, "kind": kind, "top": top}], [{"n": 1, "text": text, "legible": legible}])
            after = patch[0][0]["status"] if patch[0] else before
            self.assertNotEqual((before, after), ("kept", "missing"))
            if before != "kept":
                self.assertIn(after, ("hold", "missing"), (banner, top, kind, legible, text))
            if before == "kept":
                self.assertIn(after, ("kept", "hold"))

    def test_readings_for_numbers_that_were_not_sent_are_ignored(self):
        got = self.read([picture(1, "sticker", True)], [{"n": 5, "text": DISCLOSURE, "legible": "clear"}])
        self.assertEqual(got["principles"], [])


class Subjects(PhotoCase):
    CONDITIONS = doc(cond("c1", "photo_count", countable=False, min=2, subject="매장 외관"), cond("c2", "photo_count", min=3))

    def show(self, items, conditions=None):
        self.answers["show"] = {"items": items}
        r = self.ask("show", [picture(n) for n in (2, 3, 4)], conditions or self.CONDITIONS)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(server.shape_errors("photo-result", r.json()), [])
        return r.json()

    def test_code_counts_the_numbers_the_ai_picked(self):
        enough = self.show([{"id": "c1", "pictures": [2, 4]}])["results"]
        self.assertEqual([(r["condition_id"], r["status"]) for r in enough], [("c1", "hold")])     # 장수가 맞아도 직접 볼 것까지예요
        self.assertTrue(enough[0]["note"].startswith(
            "AI 참고: 가이드가 말한 사진으로 보이는 것이 2장 있어요 (2·4번째 그림). 맞는지 사진을 보고 직접 확인해 주세요. 가이드 2장 이상"))
        short = self.show([{"id": "c1", "pictures": [3, 9]}])["results"][0]          # 9번은 보낸 적 없는 번호라 버려요
        self.assertEqual(short["status"], "hold")                                    # 모자라도 고칠 것이 아니라 직접 볼 것
        self.assertIn("1장이에요 (3번째 그림). 가이드 2장 이상. 사진을 보고 직접 확인해 주세요", short["note"])
        none = self.show([{"id": "c1", "pictures": []}])["results"][0]
        self.assertEqual((none["status"], "0장이에요. 가이드 2장 이상" in none["note"]), ("hold", True))

    def test_judgment_about_photos_gets_picture_numbers_and_no_count(self):
        """사진을 봐야 아는 조건(about: photo): 늘 직접 볼 것, 그렇게 보이는 그림 번호만. 가이드에 없는 장수를 지어내지 않아요."""
        mood = cond("c3", "judgment", countable=False, question="사진이 밝고 따뜻한 분위기인가", about="photo")
        conditions = doc(cond("c1", "photo_count", countable=False, min=2, subject="매장 외관"), cond("c2", "photo_count", min=3), mood)
        got = {r["condition_id"]: r for r in self.show([{"id": "c1", "pictures": [2, 4]}, {"id": "c3", "pictures": [3, 4]}], conditions)["results"]}
        self.assertEqual(sorted(got), ["c1", "c3"])
        self.assertEqual((got["c3"]["status"], got["c3"]["note"]),
                         ("hold", "AI 참고: 가이드가 말한 사진으로 보이는 것이 있어요 (3·4번째 그림). 맞는지 사진을 보고 직접 확인해 주세요"))
        none = self.show([{"id": "c3", "pictures": []}], conditions)["results"][0]
        self.assertEqual((none["status"], none["note"]),
                         ("hold", "AI 참고: 가이드가 말한 사진으로 보이는 것을 못 찾았어요. 사진을 보고 직접 확인해 주세요"))
        for note in (got["c3"]["note"], none["note"]):
            self.assertNotIn("장 이상", note)
        # 코드로 센 결과에서는 "사진을 보고" 직접 확인하라고 알려요 (글 AI에도 묻지 않아요)
        static = engine.check(conditions, request())["results"][2]
        self.assertEqual((static["status"], static["note"]), ("hold", "사진을 봐야 알 수 있어요. 사진을 보고 직접 확인해 주세요"))

    def test_banner_item_follows_the_same_reading_as_the_principle(self):
        """체험단 배너 항목(params.banner)은 p1과 같은 배너를 보는 것이라, 사진 확인에서도 같이 바뀌어요 (2026-12-01)."""
        banner = cond("c1", "judgment", countable=False, question="본문 맨 위에 체험단 배너를 넣었는가", banner="top")
        pictures = [picture(1, "banner", top=True, name="banner-faint.jpg")]
        static = engine.check(doc(banner), request(banner=True))
        self.assertEqual((static["results"][0]["status"], p1_of(static)["status"]), ("kept", "kept"))
        faint = [{"n": 1, "text": "협찬", "legible": "faint"}]
        principles, results = photos.disclosure_patch(doc(banner), request(banner=True), pictures, faint)
        self.assertEqual(([p["status"] for p in principles], [(r["condition_id"], r["status"]) for r in results]), (["hold"], [("c1", "hold")]))
        self.assertEqual(results[0]["note"], principles[0]["note"])
        clear = [{"n": 1, "text": DISCLOSURE, "legible": "clear"}]
        principles, results = photos.disclosure_patch(doc(banner), request(banner=True), pictures, clear)
        self.assertEqual(([p["status"] for p in principles], [r["status"] for r in results]), (["kept"], ["kept"]))

    def test_ai_alone_never_makes_a_photo_item_kept_or_missing(self):
        """AI가 사진을 몇 장 고르든, 사진 내용 항목은 직접 볼 것이에요 (잘 지킨 것도, 고칠 것도 되지 않아요)."""
        asked = [cond("c1", "photo_count", countable=False, min=2, subject="매장 외관")]
        for found in ([], [1], [1, 2], [1, 2, 3, 4, 5]):
            (item,) = photos.subject_patch(asked, {"c1": found})
            self.assertEqual(item["status"], "hold", found)

    def test_unanswered_items_are_left_alone_and_no_subject_means_no_ai_call(self):
        self.assertEqual(self.show([{"id": "c2", "pictures": [2]}])["results"], [])
        calls = len(self.calls)
        got = self.show([], conditions=doc(cond("c2", "photo_count", min=3)))
        self.assertEqual((got["results"], len(self.calls)), ([], calls))


class Privacy(PhotoCase):
    def run_all(self):
        pictures = [picture(1, "banner", True, "banner-clear.jpg"), picture(2, name="photo-sign.jpg")]
        self.answers.update(find={"text": [1, 2], "disclosure": [1], "face": [2], "plate": []},
                            read={"items": [{"n": 1, "text": SECRET_TEXT + " 제공받아", "legible": "clear"}]},
                            show={"items": [{"id": "c1", "pictures": [2]}]})
        conditions = doc(cond("c1", "photo_count", countable=False, min=1, subject=SECRET_TEXT))
        codes = [self.ask("find", pictures).status_code, self.ask("read", pictures[:1], conditions).status_code,
                 self.ask("show", pictures[1:], conditions).status_code]
        self.answers["read"] = ai_client.AIError(ai_client.AI_TIMEOUT, SECRET_TEXT)
        codes.append(self.ask("read", pictures[:1], conditions).status_code)
        return codes, pictures

    def test_pictures_and_read_text_never_reach_logs_or_files(self):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage() + " " + str(record.args) + " " + str(record.exc_info))
        root = logging.getLogger()
        root.addHandler(handler)
        old_level = root.level
        root.setLevel(logging.DEBUG)
        self.addCleanup(lambda: (root.removeHandler(handler), root.setLevel(old_level)))
        files = lambda: {p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts}
        before, out, err = files(), io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            codes, pictures = self.run_all()
        self.assertEqual(codes, [200, 200, 200, 502])
        logged = "\n".join(records) + out.getvalue() + err.getvalue()
        for secret in (SECRET_TEXT, "제공받", pictures[0]["image"][:40], pictures[1]["image"][:40], "/9j/"):   # /9j/ = JPEG base64의 머리
            self.assertNotIn(secret, logged)
        self.assertEqual(files(), before)                                  # 저장소 폴더에 새 파일 없음 (사진을 파일로 쓰지 않아요)
        self.assertEqual([p for p in Path(self.tmp.name).rglob("*") if p.is_file()], [])

    def test_log_has_only_count_error_kind_tokens_and_time(self):
        with captured() as logs:
            self.run_all()
        events = [e for e in logs.events if e["event"].startswith("photos")]
        self.assertEqual([e["event"] for e in events], ["photos", "photos", "photos", "photos_error"])
        for e in events[:3]:
            self.assertEqual(set(e), {"event", "at", "stage", "pictures", "ai_ms", "input_tokens", "output_tokens"})
            self.assertEqual((e["input_tokens"], e["output_tokens"]), (1234, 56))
        self.assertEqual([(e["stage"], e["pictures"]) for e in events], [("find", 2), ("read", 1), ("show", 1), ("read", 1)])
        self.assertEqual(set(events[3]), {"event", "at", "stage", "pictures", "code", "ai_ms"})
        self.assertEqual(events[3]["code"], ai_client.AI_TIMEOUT)
        self.assertEqual([e["event"] for e in logs.events if not e["event"].startswith("photos")], [])   # 다른 기록(점검 등)은 남기지 않아요

    def test_failure_says_only_that_photos_were_not_checked(self):
        for error, status in ((ai_client.AIError(ai_client.AI_TIMEOUT, SECRET_TEXT), 502), (ai_client.AIError(ai_client.AI_NO_KEY, "키"), 503)):
            self.answers["find"] = error
            r = self.ask("find", [picture(1)])
            self.assertEqual((r.status_code, r.json()), (status, {"error": "사진은 확인하지 못했어요."}))

    def test_no_key_stops_before_any_call(self):
        """키가 없으면 AI를 부르지 않고 멈춰요 (진짜 호출 함수로 끝까지)."""
        with mock.patch.object(ai_photos, "call_llm", ai_client.call), mock.patch.dict("os.environ", clear=False) as env:
            for name in ai_client.KEY_ENVS:
                env.pop(name, None)
            r = self.ask("find", [picture(1)])
        self.assertEqual((r.status_code, r.json()["error"]), (503, "사진은 확인하지 못했어요."))

    def test_recorded_mode_has_no_photo_check(self):
        with mock.patch.dict("os.environ", {"PROMPATCH_AI_MODE": "recorded"}):
            r = self.ask("find", [picture(1)])
        self.assertEqual((r.status_code, self.calls), (503, []))

    def test_notes_follow_plain_words(self):
        notes = [t["note"] for t in photos.tips({"face": [1], "plate": [2]})]
        for banner, item in ((False, {"n": 1, "text": DISCLOSURE, "legible": "clear"}), (True, {"n": 1, "text": "", "legible": "faint"}),
                             (True, {"n": 1, "text": DISCLOSURE, "legible": "clear"}), (True, {"n": 1, "text": "체험단", "legible": "clear"}),
                             (True, {"n": 1, "text": "시험카페", "legible": "clear"}), (True, {"n": 1, "text": "", "legible": "none"})):
            notes += [p["note"] for p in photos.disclosure_patch(doc(), request(banner=banner), [{"n": 1, "kind": "banner", "top": True}], [item])[0]]
        notes += [p["note"] for p in photos.disclosure_patch(doc(), request(), [{"n": 3, "kind": "photo", "top": False}],
                                                             [{"n": 3, "text": DISCLOSURE, "legible": "clear"}])[0]]
        asked = [cond("c1", "photo_count", countable=False, min=2, subject="매장 외관")]
        notes += [r["note"] for found in ([1, 2], [1], []) for r in photos.subject_patch(asked, {"c1": found})]
        self.assertEqual(len(notes), 12)
        for note in notes:
            self.assertTrue(note.startswith("AI 참고: "), note)
            self.assertEqual([w for w in BANNED if w in note], [], note)
            self.assertNotIn("AI가", note)
            for sentence in note.split(". ")[:2]:                         # 카드에 보이는 앞 문장은 짧게
                self.assertLessEqual(len(sentence), 45, sentence)
        self.assertEqual(sum("번째 그림" in n for n in notes), 11)          # 0장일 때만 번호가 없어요


class Limits(PhotoCase):
    def test_bad_pictures_are_refused_before_ai(self):
        not_jpeg = base64.b64encode(b"GIF89a" + b"0" * 50).decode("ascii")
        cases = [
            ([{**picture(1), "image": not_jpeg}], 422),                                   # JPEG이 아님
            ([{**picture(1), "image": "@@@@"}], 422),                                     # base64가 아님 (형식에서 걸려요)
            ([picture(1), picture(1)], 422),                                              # 번호가 겹침
            ([{**picture(1), "image": base64.b64encode(b"\xff\xd8\xff" + b"0" * 60_001).decode("ascii")}], 413),   # 1차 한 장 한도
            ([{**picture(1), "extra": 1}], 422),                                          # 모르는 칸
        ]
        for pictures, status in cases:
            self.assertEqual(self.ask("find", pictures).status_code, status)
        self.assertEqual(self.ask("read", [picture(n) for n in range(1, 10)]).status_code, 422)      # 2차는 8장까지
        self.assertEqual(self.post("/api/photos", {"version": "0.4", "stage": "read", "pictures": [picture(1)]}).status_code, 422)   # 조건·요청 없음
        self.assertEqual(self.calls, [])

    def test_only_this_address_takes_a_large_body(self):
        big = "가" * 200_000                                             # UTF-8로 60만 바이트: 다른 주소의 한도(40만)를 넘어요
        self.assertEqual(self.post("/api/check", {"conditions": doc(), "request": request(), "pad": big}).status_code, 413)
        self.assertEqual(self.post("/api/judge", {"conditions": doc(), "request": request(), "pad": big}).status_code, 413)
        self.answers["find"] = {"text": [], "disclosure": [], "face": [], "plate": []}
        fits = [{**picture(n), "image": base64.b64encode(b"\xff\xd8\xff" + b"0" * 50_000).decode("ascii")} for n in range(1, 11)]
        self.assertGreater(len(json.dumps(fits)), server.MAX_BODY)
        self.assertEqual(self.ask("find", fits).status_code, 200)
        too_big = self.client.post("/api/photos", content=b"{" + b" " * server.MAX_PHOTO_BODY + b"}", headers={"content-type": "application/json"})
        self.assertEqual(too_big.status_code, 413)

    def test_size_limit_follows_the_address_even_with_a_path_in_front(self):
        """서버 앞단이 주소 앞에 경로를 붙여 넘겨도(/prod/api/photos) 사진 확인 주소의 크기 한도가 그대로예요."""
        from fastapi.testclient import TestClient
        self.answers["find"] = {"text": [], "disclosure": [], "face": [], "plate": []}
        fits = [{**picture(n), "image": base64.b64encode(b"\xff\xd8\xff" + b"0" * 50_000).decode("ascii")} for n in range(1, 11)]
        fronted = TestClient(server.app, raise_server_exceptions=False, root_path="/prod")
        r = fronted.post("/api/photos", json={"version": "0.4", "stage": "find", "pictures": fits})
        self.assertEqual(r.status_code, 200, r.text)
        big = "가" * 200_000
        self.assertEqual(fronted.post("/api/check", json={"conditions": doc(), "request": request(), "pad": big}).status_code, 413)

    def test_photo_calls_have_their_own_limit(self):
        self.answers["find"] = {"text": [], "disclosure": [], "face": [], "plate": []}
        with mock.patch.object(server, "EXTRACT_PER_IP", 1):
            codes = [self.ask("find", [picture(1)]).status_code for _ in range(4)]
        self.assertEqual((codes, len(self.calls)), ([200, 200, 200, 429], 3))        # 가이드 읽기 한도의 세 배

    def test_check_result_is_the_same_as_before(self):
        """사진 확인을 넣어도 /api/check는 엔진 결과 그대로예요 (AI 확인을 끈 사람은 달라지는 것이 없어요)."""
        conditions, req = load("packages/contracts", "conditions.example.json"), load("packages/contracts", "check-request.example.json")
        self.assertEqual(self.post("/api/check", {"conditions": conditions, "request": req}).json(), {**engine.check(conditions, req), "reader": True})
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
