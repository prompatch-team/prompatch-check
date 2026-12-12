"""시험 기간 이용 열쇠와 단계별 확인 시험(apps/api/testers.py, /api/key, /api/reader-step, /api/reader의 redo) 테스트.
실행: python -m unittest tests.api.test_reader_steps

AI API를 부르지 않아요. AI 자리에 가짜 응답을 넣어요. 가이드와 가게 이름은 지어낸 것이에요.
열쇠는 시험마다 임시 폴더에 새로 만들고 지워요.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from packages.reader import reader as ai_reader
from tests.reader.test_reader import answer, conds
from apps.api import testers
from tests.api.test_server import ServerCase, load, needs_server, server

ROOT = Path(__file__).resolve().parents[2]
DOC = conds("시장 백반 맛집")
REQUEST = load("packages/contracts", "reader-request.example.json")
SECRET_WORD = "솔바람골목비밀메모"              # 기록에 새면 안 되는 표시 글자
OPEN = {"/api/feedback", "/api/event", "/api/timing"}       # 열쇠 없이 받는 주소 (점검·AI 요청이 아니에요)


def made_keys(folder: str, admins: int, people: int) -> dict:
    """임시 폴더에 열쇠를 만들고 {"관리자 a1": 열쇠, "참가 1": 열쇠, ...}를 돌려줘요."""
    listing = Path(folder) / "list.txt"
    testers.make(Path(folder) / "keys.json", admins, people, listing)
    return dict(line.split("\t") for line in listing.read_text(encoding="utf-8").splitlines())


class Keys(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "keys.json"
        env = mock.patch.dict("os.environ", {testers.KEYS_ENV: str(self.path), testers.SWITCH_ENV: "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_make_appends_and_the_file_has_no_keys(self):
        first = made_keys(self.tmp.name, 2, 2)
        self.assertEqual(list(first), ["관리자 a1", "관리자 a2", "참가 1", "참가 2"])
        for key in first.values():
            self.assertRegex(key, r"^(?=.*\d)(?=.*[A-Za-z])[A-Za-z0-9]{8}$")
        salt = json.loads(self.path.read_text(encoding="utf-8"))["salt"]
        both = made_keys(self.tmp.name, 0, 1)                    # 다시 만들어도 소금과 앞 열쇠는 그대로, 번호는 이어서
        self.assertEqual(list(both)[-1], "참가 3")
        saved = self.path.read_text(encoding="utf-8")
        self.assertEqual(json.loads(saved)["salt"], salt)
        for key in both.values():
            self.assertNotIn(key, saved)                            # 확인 파일에는 열쇠 자체가 없어요
        self.assertEqual(testers.who(both["관리자 a1"]), {"role": "admin", "n": 1})
        self.assertEqual(testers.who(both["참가 3"]), {"role": "tester", "n": 3})

    def test_wrong_shapes_and_turned_off_keys_do_not_open(self):
        keys = made_keys(self.tmp.name, 1, 2)
        self.assertIsNone(testers.who("abc"))
        self.assertIsNone(testers.who("ABCDEFG0"))                 # 헷갈리는 글자 0은 열쇠에 안 써요
        self.assertIsNone(testers.who(None))
        self.assertIsNone(testers.who("Zz9Zz9Zz"))
        self.assertTrue(testers.turn_off(self.path, "2"))
        self.assertIsNone(testers.who(keys["참가 2"]))
        self.assertTrue(testers.turn_off(self.path, "a1"))
        self.assertIsNone(testers.who(keys["관리자 a1"]))
        self.assertEqual(testers.who(keys["참가 1"]), {"role": "tester", "n": 1})
        self.assertFalse(testers.turn_off(self.path, "9"))
        self.assertEqual(list(made_keys(self.tmp.name, 0, 1))[-1], "참가 3")     # 끈 번호는 다시 쓰지 않아요

    def test_no_file_means_no_key_opens(self):
        self.assertIsNone(testers.who("Zz9Zz9Zz"))

    def test_list_must_live_outside_the_repo(self):
        with mock.patch("sys.stdout"):
            self.assertEqual(testers.main(["make", "1", "1", str(ROOT / "keys-list.txt")]), 1)
        self.assertFalse((ROOT / "keys-list.txt").exists())
        self.assertFalse(self.path.exists())

    def test_table_counts_tester_numbers_only(self):
        rows = [{"p": 1, "stage": None, "action": "join", "reason": None}, {"p": 1, "stage": "who", "action": "like", "reason": None},
                {"p": 3, "stage": "path", "action": "like", "reason": None},          # 12/11 앞의 검색어 좋아요
                {"p": 2, "stage": "who", "action": "regen", "reason": "plain"}, {"p": 2, "stage": "click", "action": "regen", "reason": "other"},
                # 12/11 앞의 기록(첫 화면에 '말이 어색해요')과 새 까닭(제목이 아쉬워요)이 섞여도 표가 깨지지 않아요
                {"p": 2, "stage": "click", "action": "regen", "reason": "awkward"}, {"p": 3, "stage": "click", "action": "regen", "reason": "title"},
                {"p": "a1", "stage": "who", "action": "like", "reason": None}, {"p": True, "stage": "who", "action": "like", "reason": None}]
        out = testers.table([json.dumps({"at": "2026-12-05T00:00:00Z", **r}) for r in rows])
        self.assertIn("참가 동의 1명", out)
        self.assertIn("| 단계 | 참가자 | 좋아요 | 다시 만들기 | fit | guide | plain | awkward | title | preview | other |", out)
        self.assertIn("| who | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |", out)
        self.assertIn("| click | 2 | 0 | 3 | 0 | 0 | 0 | 1 | 1 | 0 | 1 |", out)
        self.assertNotIn("| path |", out)                                       # 검색어 단계는 표에서 빼요 (2026-12-11)
        self.assertIn("지난 기록: path 좋아요 1개 (참가자 1명, 지금은 받지 않는 단계)", out)

    def test_reasons_per_stage(self):
        """2026-12-11 감자님: 까닭이 많아 산만했어요. 단계마다 3~4개이고 마지막은 '딱 맞는 까닭이 없어요'(other)예요. 글칸은 없어요."""
        stages = ai_reader.STAGE_REASONS
        self.assertEqual(list(stages), list(testers.STAGES))
        for stage, said in stages.items():
            self.assertTrue(3 <= len(said) <= 4, stage)
            self.assertEqual(list(said.items())[-1], ("other", "딱 맞는 까닭이 없어요"), stage)
            self.assertTrue(all(len(t) <= 40 and t.endswith("요") for t in said.values()), stage)
            self.assertLessEqual(set(said), set(testers.REASONS), stage)        # 표에 칸이 있어요
        self.assertEqual(list(stages["click"]), ["title", "preview", "guide", "other"])
        self.assertEqual(set(ai_reader.REASON_SAID), set(testers.REASONS))      # 서버가 받는 코드마다 AI에 줄 말이 있어요

    def test_old_secret_and_link_are_gone(self):
        for path in (".env.example", "apps/api/server.py", "apps/api/testers.py", "apps/web-legacy/app.js", "apps/web-legacy/api.js", "apps/web-legacy/privacy.html"):
            source = (ROOT / path).read_text(encoding="utf-8")
            for old in ("PROMPATCH_TESTER_SECRET", "#tester=", "participant"):
                self.assertNotIn(old, source, (path, old))
        self.assertIn(testers.KEYS_ENV + "=\n", (ROOT / ".env.example").read_text(encoding="utf-8") + "\n")


@needs_server
class KeyGate(ServerCase):
    def setUp(self):
        super().setUp()
        self.keys = made_keys(self.tmp.name, 1, 2)
        env = mock.patch.dict("os.environ", {testers.KEYS_ENV: str(Path(self.tmp.name) / "keys.json"), testers.SWITCH_ENV: "1"})
        env.start()
        self.addCleanup(env.stop)
        self.body = {"conditions": load("packages/contracts", "conditions.example.json"), "request": load("packages/contracts", "check-request.example.json")}

    def as_key(self, name, path="/api/check", payload=None):
        return self.post(path, self.body if payload is None else payload, headers={"X-PromPatch-Key": self.keys[name]} if name else {})

    def test_every_check_and_ai_route_needs_a_key(self):
        posts = sorted(r.path for r in server.app.routes if r.path.startswith("/api/") and "POST" in getattr(r, "methods", ()))
        self.assertIn("/api/photos", posts)
        for path in posts:
            r = self.post(path, {}, headers={"X-PromPatch-Key": "Zz9Zz9Zz"})
            if path in OPEN:
                self.assertNotEqual(r.status_code, 403, path)
            else:
                self.assertEqual((r.status_code, r.json().get("key")), (403, True), path)
                self.assertIn("시험 기간", r.json()["error"])
        self.assertEqual(self.as_key(None).json()["error"], self.as_key(None, payload={}).json()["error"])

    def test_good_key_opens_and_turned_off_key_is_refused_the_same_way(self):
        self.assertEqual(self.as_key("참가 1").status_code, 200)
        self.assertEqual(self.as_key("참가 1", "/api/key", {}).json(), {"need": True, "role": "tester"})
        self.assertEqual(self.as_key("관리자 a1", "/api/key", {}).json(), {"need": True, "role": "admin"})
        testers.turn_off(Path(self.tmp.name) / "keys.json", "1")
        r = self.as_key("참가 1")
        self.assertEqual((r.status_code, r.json()["error"]), (403, server.KEY_NEEDED))

    def test_switch_is_off_unless_it_is_1(self):
        for value, on in ((None, False), ("", False), ("0", False), ("yes", False), ("1", True), (" 1 ", True)):
            env = {k: v for k, v in __import__("os").environ.items() if k != testers.SWITCH_ENV}
            if value is not None:
                env[testers.SWITCH_ENV] = value
            with mock.patch.dict("os.environ", env, clear=True):
                self.assertEqual(testers.keys_on(), on, value)

    def test_startup_tells_loudly_when_on_without_a_good_file(self):
        import os, subprocess, sys
        root = Path(__file__).resolve().parents[2]
        missing = Path(self.tmp.name) / "none.json"
        broken = Path(self.tmp.name) / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        good = Path(self.tmp.name) / "keys.json"
        for switch, path, loud in (("1", missing, "확인 파일이 없어요"), ("1", broken, "읽지 못했어요"), ("1", good, None), ("", missing, None)):
            env = {**os.environ, testers.SWITCH_ENV: switch, testers.KEYS_ENV: str(path), "PYTHONIOENCODING": "utf-8"}
            with mock.patch.dict("os.environ", env):
                self.assertEqual(loud is None, testers.startup_problem() is None, (switch, path.name))
            # 서버를 불러오기만 해도(배포에서 켤 때처럼) 오류 칸이 찍혀요
            done = subprocess.run([sys.executable, "-c", "import apps.api.server"], cwd=root, env=env, capture_output=True, timeout=120)
            err = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
            self.assertEqual(done.returncode, 0, err)
            if loud:
                self.assertIn("[PromPatch 오류]", err)
                self.assertIn(loud, err)
            else:
                self.assertNotIn("[PromPatch 오류]", err)

    def test_switch_off_opens_everything_without_a_key(self):
        with mock.patch.dict("os.environ", {testers.SWITCH_ENV: "0"}):
            self.assertEqual(self.as_key(None).status_code, 200)
            self.assertEqual(self.as_key(None, "/api/key", {}).json(), {"need": False})

    def test_admin_skips_limits_tester_does_not(self):
        with mock.patch.dict(server.limiters, {"check": server.Limiter(1, 100)}):
            self.assertEqual([self.as_key("관리자 a1").status_code for _ in range(3)], [200, 200, 200])
            self.assertEqual([self.as_key("참가 1").status_code for _ in range(2)], [200, 429])

    def test_unknown_keys_are_limited_before_the_slow_check(self):
        with mock.patch.object(testers, "digest", wraps=testers.digest) as slow:
            for _ in range(25):
                self.post("/api/check", self.body, headers={"X-PromPatch-Key": "Zz9Zz9Zz"})
            self.assertEqual(slow.call_count, 20)
            self.assertEqual(self.post("/api/check", self.body, headers={"X-PromPatch-Key": "Zz9Zz9Zz"}).status_code, 429)


@needs_server
class StepsApi(ServerCase):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.steps = Path(self.tmp.name) / "data" / "reader-steps.jsonl"

        def fake(request):
            self.calls.append(request)
            more = {"reasons": [{"text": "창가에서 보이는 호수", "quote": "창가에서 호수가 보임", "replaces": 0}], "readers": []}      # 다시 보기의 답은 보탤 것만이에요 (2026-12-12)
            return more if "<now>" in request["messages"][0]["content"] else answer(title="시장 백반 맛집 반찬 여섯 가지"), {"input_tokens": 2000, "output_tokens": 500}

        for target, value in ((ai_reader, ("call_llm", fake)), (server, ("reader_on", lambda: True)), (testers, ("STEPS_FILE", self.steps)),
                              (server, ("_redos", {})), (server, ("_liked", set())), (server, ("DRAFT_PER_IP", 100))):   # 한도는 초안과 같은 값이라 시험에서만 넉넉히
            patcher = mock.patch.object(target, *value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.keys = made_keys(self.tmp.name, 1, 7)
        env = mock.patch.dict("os.environ", {testers.KEYS_ENV: str(Path(self.tmp.name) / "keys.json"), testers.SWITCH_ENV: "1"})
        env.start()
        self.addCleanup(env.stop)
        self.key = self.keys["참가 7"]
        self.old = self.post("/api/reader", {"conditions": DOC, "request": REQUEST}, headers=self.head()).json()

    def head(self, key=None):
        return {"X-PromPatch-Key": key or self.key}

    def again(self, stage="click", reason="other", key=None, keep=None, card="card0001"):
        redo = {"stage": stage, "reason": reason, "card": card, "keep": keep or self.old}
        return self.post("/api/reader", {"conditions": DOC, "request": {**REQUEST, "version": "0.3", "guide_text": REQUEST["guide_text"] + SECRET_WORD,
                                                                         "redo": redo}}, headers=self.head(key))

    def step(self, payload, key=None):
        return self.post("/api/reader-step", payload, headers=self.head(key))

    def rows(self):
        return [json.loads(x) for x in self.steps.read_text(encoding="utf-8").splitlines()] if self.steps.exists() else []

    def test_join_and_like_keep_numbers_only(self):
        self.assertEqual(self.step({"action": "join"}).status_code, 200)
        self.assertEqual(self.step({"action": "like", "stage": "who"}).status_code, 200)
        self.assertEqual(self.step({"action": "like", "stage": "path"}).status_code, 422)          # 검색어는 좋아요도 받지 않아요 (2026-12-11)
        self.assertEqual([(r["p"], r["stage"], r["action"], r["reason"]) for r in self.rows()], [(7, None, "join", None), (7, "who", "like", None)])
        self.assertEqual(set(self.rows()[0]), {"at", "p", "stage", "action", "reason"})        # 열쇠·IP 칸이 없어요
        for bad in ({"action": "like"}, {"action": "like", "stage": "who", "text": "글"}, {"action": "join", "stage": "who"},
                    {"action": "regen", "stage": "who"}, {"participant": "7", "action": "join"}):
            self.assertEqual(self.step(bad).status_code, 422, bad)
        self.assertEqual(self.step({"action": "join"}, key="Zz9Zz9Zz").status_code, 403)
        self.assertEqual(len(self.rows()), 2)
        text = self.steps.read_text(encoding="utf-8")
        for leak in (self.key, "testclient", "127.0.0.1"):
            self.assertNotIn(leak, text)

    def test_admin_steps_and_redos_are_not_recorded_or_capped(self):
        admin = self.keys["관리자 a1"]
        self.assertEqual(self.step({"action": "join"}, key=admin).json(), {"saved": False})
        for _ in range(ai_reader.REDO_MAX + 1):
            self.assertEqual(self.again(key=admin).status_code, 200)
        self.assertEqual(self.rows(), [])

    def own(self, key=None, **more):
        part = {"memo": f"{SECRET_WORD} 창가에서 호수가 보임", "keep": self.old, **more}
        return self.post("/api/reader", {"conditions": DOC, "request": {**REQUEST, "version": "0.4", "again": {k: v for k, v in part.items() if v is not None}}},
                         headers=self.head(key))

    def test_again_with_the_bloggers_facts(self):
        """메모 반영해서 다시 보기 (2026-12-12): 메모에서 나온 이유만 더하고, 다시 만들기 횟수와 시험 기록에 들어가지 않고, 적은 글은 기록에 글자 수만 남아요."""
        self.calls.clear()
        with mock.patch.object(server, "log_event") as log:
            r = self.own()
        self.assertEqual(r.status_code, 200, r.text)
        got = r.json()
        self.assertEqual((got["reasons"][0]["source"], got["reasons"][1:], got["readers"]), ("memo", self.old["reasons"], self.old["readers"]))      # 나머지는 그대로
        self.assertEqual({k: got[k] for k in ("click", "promreader", "read_to_end")}, {k: self.old[k] for k in ("click", "promreader", "read_to_end")})
        self.assertIn(SECRET_WORD, self.calls[0]["messages"][0]["content"])
        self.assertNotIn(SECRET_WORD, str(log.call_args_list))
        self.assertEqual(log.call_args_list[-1].kwargs["memo_chars"], len(f"{SECRET_WORD} 창가에서 호수가 보임"))
        self.assertEqual((self.rows(), server._redos), ([], {}))
        self.assertEqual(self.again("click", "title", keep=got).status_code, 200)                      # 다시 본 추천으로 카드 한 단계를 또 다시 만들 수 있어요
        with mock.patch.object(server, "allow", lambda *a, **k: False):
            self.assertEqual(self.own().status_code, 429)                                              # 요청 한도는 첫 추천과 같이 써요

    def test_again_is_refused_when_it_should_be(self):
        self.calls.clear()
        self.assertEqual(self.own(memo="내돈내산이에요").status_code, 422)                              # 쓸 수 있는 말이 없으면 AI를 부르지 않아요
        self.assertEqual(self.own(memo=None).status_code, 422)
        self.assertEqual(self.own(keep={**self.old, "version": "0.4"}).status_code, 422)
        self.assertEqual(self.calls, [])
        banned = {"conditions": DOC, "request": {**REQUEST, "version": "0.4", "guide_text": REQUEST["guide_text"] + "\n- 생성형 AI 이용 불가",
                                                 "again": {"said": "들기름 묵은지", "keep": self.old}}}
        self.calls.clear()
        self.assertEqual((self.post("/api/reader", banned, headers=self.head()).status_code, self.calls), (422, []))       # 금지 캠페인은 지금 규칙 그대로
        banned["request"]["ban_ack"] = True
        self.assertEqual(self.post("/api/reader", banned, headers=self.head()).status_code, 200)

    def test_again_ignores_likes_and_clears_them(self):
        """다시 보기는 좋아요를 눌렀어도 보태요 (2026-12-12 카티 결정). 새 결과라서 그 둘의 좋아요만 지워요. 옛 화면이 보내는 stages는 보지 않아요."""
        for stage in ("why", "click"):
            self.step({"action": "like", "stage": stage, "card": "card0001"})
        self.assertEqual(self.again("why").status_code, 409)
        got = self.own(card="card0001", stages=["who"])
        self.assertEqual((got.status_code, got.json()["reasons"][0]["source"]), (200, "memo"))
        self.assertEqual(self.again("why", keep=got.json()).status_code, 200)
        self.assertEqual(self.again("click", keep=got.json()).status_code, 409)

    def test_redo_changes_one_stage_and_logs_a_number_row(self):
        r = self.again("click", "title")
        self.assertEqual(r.status_code, 200, r.text)
        got = r.json()
        self.assertEqual(got["click"]["title"]["text"], "시장 백반 맛집 반찬 여섯 가지")
        self.assertEqual(got["readers"], self.old["readers"])
        self.assertIn("<keep>", self.calls[-1]["messages"][0]["content"])
        rows = self.rows()
        self.assertEqual([(x["p"], x["stage"], x["action"], x["reason"]) for x in rows], [(7, "click", "regen", "title")])
        text = self.steps.read_text(encoding="utf-8")
        for leak in (SECRET_WORD, "card0001", "반찬", self.key):
            self.assertNotIn(leak, text)                                     # 글·카드 값·열쇠는 남기지 않아요

    def test_old_reason_on_another_stage_is_kept(self):
        """배포 직전에 열어 둔 옛 화면은 첫 화면에도 '너무 뻔해요'(plain)를 보내요. 422로 막지 않고 받아서 그대로 기록해요 (2026-12-11)."""
        for stage, reason in (("click", "plain"), ("who", "title")):
            r = self.again(stage, reason)
            self.assertEqual(r.status_code, 200, (stage, reason, r.text))
        self.assertIn("블로거가 고른 까닭: 제목이 아쉬워요", self.calls[-1]["messages"][0]["content"])
        self.assertEqual([(x["p"], x["stage"], x["action"], x["reason"]) for x in self.rows()], [(7, "click", "regen", "plain"), (7, "who", "regen", "title")])

    def test_redo_refuses_bad_keys_old_cards_and_the_path_stage(self):
        n = len(self.calls)
        self.assertEqual(self.again(key="Zz9Zz9Zz").status_code, 403)
        self.assertEqual(self.again(stage="path").status_code, 422)
        old = json.loads(json.dumps(self.old))
        old["version"] = "0.1"
        self.assertEqual(self.again(keep=old).status_code, 422)
        self.assertEqual(self.again(keep={"version": "0.2"}).status_code, 422)
        # 모르는 까닭 코드는 받지 않아요. 단계에 안 맞아도 표에 있는 코드는 받아요 (test_old_reason_on_another_stage_is_kept)
        for reason in ("nope", "", "기타"):
            self.assertEqual(self.again("click", reason).status_code, 422, reason)
        self.assertEqual(len(self.calls), n)                                  # 거절한 요청은 AI를 부르지 않아요
        with mock.patch.dict("os.environ", {testers.SWITCH_ENV: "0"}):
            self.assertEqual(self.again().status_code, 403)                   # 시험 기간이 끝나면 다시 만들기도 없어요

    def test_liked_stage_is_not_redone(self):
        """좋아요를 누른 단계는 다시 만들지 않아요 (2026-12-11 카티 결정). 좋아요에 카드 값이 같이 와요. 다른 단계와 다른 카드는 따로예요."""
        self.assertEqual(self.step({"action": "like", "stage": "click", "card": "card0001"}).status_code, 200)
        n = len(self.calls)
        r = self.again(stage="click", card="card0001")
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("좋아요를 누른 단계", r.json()["error"])
        self.assertEqual(len(self.calls), n)                                  # AI를 부르지 않아요
        self.assertEqual(self.again(stage="order", card="card0001").status_code, 200)
        self.assertEqual(self.again(stage="click", card="card0002").status_code, 200)
        self.assertEqual(self.step({"action": "like", "stage": "who"}).status_code, 200)      # 카드 값 없는 옛 화면의 좋아요도 받아요
        for bad in ({"action": "like", "stage": "who", "card": "카드"}, {"action": "like", "stage": "who", "card": 7}, {"action": "join", "card": "card0001"}):
            self.assertEqual(self.step(bad).status_code, 422, bad)
        self.assertNotIn("card0001", self.steps.read_text(encoding="utf-8"))   # 카드 값은 기록하지 않아요

    def test_five_per_stage_per_card(self):
        for _ in range(ai_reader.REDO_MAX):
            self.assertEqual(self.again().status_code, 200)
        r = self.again()
        self.assertEqual(r.status_code, 429)
        self.assertIn("5번까지", r.json()["error"])
        self.assertEqual(self.again(stage="order").status_code, 200)          # 다른 단계는 따로 세요
        self.assertEqual(self.again(card="card0002").status_code, 200)        # 새 카드도 따로 세요


if __name__ == "__main__":
    unittest.main()
