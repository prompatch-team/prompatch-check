"""확장 zip 내려주기(/extension.zip) 시험. 실행: python -m unittest tests.api.test_extension_zip

웹 화면의 "확장 프로그램 받기"가 받는 파일이에요. AI를 부르지 않아요.
- 손으로 만든 것(apps/extension/make.py)과 같은 내용인지, 서버 주소가 환경 변수(없으면 요청이 들어온 주소)대로 들어가는지
- 주소마다 한 번만 만드는지, 저장소 폴더에 파일을 쓰지 않는지
- https가 아닌 바깥 주소는 거절하는지, 지어낸 주소로 받은 zip이 다른 사람의 zip을 바꾸지 못하는지
"""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests.api.test_server import ROOT, ServerCase, TestClient, captured, server
from apps.extension import make

NAVER = "https://blog.naver.com/*"


def inside(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {name: z.read(name) for name in z.namelist()}


class ExtensionZip(ServerCase):
    def setUp(self):
        super().setUp()
        for target, value in ((server, ("_zips", {})), (server, ("EXT_READY", True))):
            patcher = mock.patch.object(target, *value)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = mock.patch.dict("os.environ", {server.PUBLIC_URL_ENV: ""})
        env.start()
        self.addCleanup(env.stop)

    def get(self, base="http://127.0.0.1:8000", **kw):
        return TestClient(server.app, base_url=base, raise_server_exceptions=False).get("/extension.zip", **kw)

    def manifest(self, data: bytes) -> dict:
        return json.loads(inside(data)[f"{make.NAME}/manifest.json"])

    def test_address_comes_from_the_env_and_is_the_same_as_make_py(self):
        with mock.patch.dict("os.environ", {server.PUBLIC_URL_ENV: "https://check.example.com/prod/"}):
            r = self.get()
        self.assertEqual((r.status_code, r.headers["content-type"]), (200, "application/zip"))
        self.assertEqual(r.headers["content-disposition"], 'attachment; filename="prompatch-extension.zip"')
        self.assertEqual((r.headers["cache-control"], r.headers["x-content-type-options"]), ("no-store", "nosniff"))
        files = inside(r.content)
        manifest = self.manifest(r.content)
        self.assertEqual(manifest["host_permissions"], [NAVER, "https://check.example.com/*"])
        self.assertEqual(manifest["permissions"], ["activeTab", "sidePanel", "scripting", "storage"])
        self.assertNotIn("<all_urls>", json.dumps(manifest))
        self.assertIn('const PROMPATCH_SERVER = "https://check.example.com/prod";', files[f"{make.NAME}/config.js"].decode("utf-8"))
        self.assertNotIn(b"127.0.0.1", b"".join(files[n] for n in files if n.endswith(("manifest.json", "config.js"))))
        # 손으로 만든 것과 파일도 내용도 같아요 (서버가 따로 고치지 않아요)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            by_hand = inside(make.build("https://check.example.com/prod", Path(tmp)).read_bytes())
        self.assertEqual(files, by_hand)
        for name in files:                                    # 시험 파일, 비밀 값, 만드는 스크립트는 들어가지 않아요
            self.assertFalse(name.endswith((".py", ".env", "selftest.js", "mock-data.js", ".md")), name)

    def test_without_the_env_it_uses_the_address_the_request_came_to(self):
        local = self.get("http://127.0.0.1:8000")
        self.assertEqual(self.manifest(local.content)["host_permissions"], [NAVER, "http://127.0.0.1:8000/*"])
        live = self.get("https://check.example.org")
        self.assertEqual(self.manifest(live.content)["host_permissions"], [NAVER, "https://check.example.org/*"])
        self.assertIn(b'"https://check.example.org"', inside(live.content)[f"{make.NAME}/config.js"])

    def test_plain_http_from_outside_is_refused(self):
        """https가 아닌 바깥 주소로는 만들지 않아요 (확장이 글을 암호화되지 않은 연결로 보내게 돼요). 주소 글자는 기록하지 않아요."""
        with captured() as logs, mock.patch.object(make, "build", wraps=make.build) as build:
            r = self.get("http://check.example.org")
        self.assertEqual((r.status_code, r.json()), (503, {"error": "확장 프로그램을 준비하지 못했어요. 잠시 뒤에 다시 해 주세요."}))
        self.assertEqual(build.call_count, 0)
        self.assertEqual([(e["event"], e.get("code")) for e in logs.events], [("extension_error", "BAD_ADDRESS")])
        self.assertNotIn("example.org", "\n".join(logs.output))
        with mock.patch.dict("os.environ", {server.PUBLIC_URL_ENV: "check.example.com"}):      # 환경 변수가 주소 모양이 아닐 때도
            self.assertEqual(self.get().status_code, 503)

    def test_built_once_per_address_and_never_in_the_repo(self):
        files = lambda: {p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts}
        before = files()
        with mock.patch.object(make, "build", wraps=make.build) as build:
            first, second, third = self.get(), self.get(), self.get()
            self.assertEqual(build.call_count, 1)                                 # 받을 때마다 새로 만들지 않아요
            self.assertEqual((first.content, second.content), (second.content, third.content))
            self.get("https://check.example.org")
            self.assertEqual(build.call_count, 2)                                 # 다른 주소는 따로 만들어요
            self.assertEqual(Path(build.call_args_list[0].args[1]).exists(), False)   # 만든 임시 폴더는 지웠어요
        self.assertEqual(files(), before)                                         # 저장소 폴더에 새 파일 없음 (apps/extension/dist도 만들지 않아요)

    def test_a_made_up_address_cannot_change_what_others_get(self):
        """요청의 주소는 보내는 쪽이 바꿀 수 있어요. 주소별로 따로 기억해서, 지어낸 주소로 받은 zip은 그 요청에만 가요. 기억하는 수에도 위가 있어요."""
        real = self.get("https://check.example.org").content
        for n in range(6):
            fake = self.get(f"https://made-up-{n}.example.net")
            self.assertEqual(self.manifest(fake.content)["host_permissions"][1], f"https://made-up-{n}.example.net/*")
        self.assertEqual(len(server._zips), server.MAX_ZIPS)
        again = self.get("https://check.example.org").content
        self.assertEqual(self.manifest(again)["host_permissions"], self.manifest(real)["host_permissions"])
        # 환경 변수가 있으면 요청의 주소는 보지 않아요
        with mock.patch.dict("os.environ", {server.PUBLIC_URL_ENV: "https://check.example.com"}):
            fixed = self.get("https://made-up.example.net")
        self.assertEqual(self.manifest(fixed.content)["host_permissions"], [NAVER, "https://check.example.com/*"])

    def test_missing_folder_limit_and_log(self):
        with mock.patch.object(server, "EXT_READY", False):
            self.assertEqual(self.get().status_code, 404)                          # 확장 폴더가 없는 서버
        with captured() as logs:
            self.assertEqual(self.get().status_code, 200)
        (event,) = logs.events
        self.assertEqual((event["event"], set(event)), ("extension", {"event", "at", "size"}))     # 크기만 남겨요
        with mock.patch.dict(server.limiters, {"download": server.Limiter(2, 100)}):
            self.assertEqual([self.get().status_code for _ in range(3)], [200, 200, 429])
        self.assertEqual(self.client.get("/extension.zip/").status_code, 404)      # 다른 주소로는 내려주지 않아요
        self.assertEqual(self.client.post("/extension.zip", json={}).status_code, 405)


if __name__ == "__main__":
    unittest.main()
