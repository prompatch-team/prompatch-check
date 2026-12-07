"""API 명세(docs/api/openapi.yaml)가 서버 코드와 같은지. 실행: python -m unittest tests.api.test_openapi

- 경로와 메서드: 명세에 적은 것과 서버(apps/api/server.py)에 있는 것이 서로 빠짐없이 같아요.
- 형식: 명세가 가리키는 스키마 파일이 packages/contracts/에 실제로 있어요.
YAML 패키지 없이 줄 모양만 읽어요 (경로는 두 칸, 메서드는 네 칸 들여쓰기).
"""
import re
import unittest
from pathlib import Path

from tests.api.test_server import needs_server, server

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "docs" / "api" / "openapi.yaml"


def in_spec() -> set[tuple[str, str]]:
    found, path = set(), None
    for line in SPEC.read_text(encoding="utf-8").split("components:")[0].splitlines():
        if m := re.fullmatch(r"  (/\S*):", line):
            path = m[1]
        elif m := re.fullmatch(r"    (get|post|put|patch|delete):", line):
            found.add((path, m[1].upper()))
    return found


@needs_server
class Spec(unittest.TestCase):
    def test_paths_and_methods_match_the_server(self):
        # 명세에는 경로 변수의 종류를 적는 자리가 없어서 /{name:path}는 /{name}으로 적어요
        in_code = {(re.sub(r":path\}", "}", r.path), m) for r in server.app.routes for m in getattr(r, "methods", ()) if m in ("GET", "POST", "PUT", "PATCH", "DELETE")}
        self.assertGreater(len(in_code), 10)
        self.assertEqual(in_spec(), in_code)

    def test_schema_files_exist(self):
        refs = set(re.findall(r'\$ref: "(\.\./[^"#]+)"', SPEC.read_text(encoding="utf-8")))
        self.assertGreater(len(refs), 10)
        for ref in refs:
            self.assertTrue((SPEC.parent / ref).resolve().is_relative_to(ROOT / "packages" / "contracts"), ref)
            self.assertTrue((SPEC.parent / ref).is_file(), ref)


if __name__ == "__main__":
    unittest.main()
