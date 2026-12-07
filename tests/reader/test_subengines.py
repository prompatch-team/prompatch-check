"""서브 엔진 재는 명령(python -m packages.reader.subengines) 테스트. 실행: python -m unittest tests.reader.test_subengines

AI API를 부르지 않아요. 지어낸 가이드(samples/reader/)와 그 가이드의 저장한 AI 답만 써요.
"""
import contextlib
import io
import unittest
from unittest import mock

from packages.extractor import client
from packages.reader.subengines import SUBENGINES
from packages.reader.subengines import __main__ as measure


class Measure(unittest.TestCase):
    def test_one_subengine_prints_its_part_and_a_summary_line_without_calling_the_ai(self):
        out = io.StringIO()
        with mock.patch.object(client, "call", side_effect=AssertionError("AI를 부르면 안 돼요")), contextlib.redirect_stdout(out):
            code = measure.main(["icp"])
        lines = out.getvalue().splitlines()
        self.assertEqual(code, 0)
        self.assertTrue(lines[-1].startswith("icp(읽을 사람): 사례 5개 · 검사에 걸려 빠진 값 "), lines[-1])
        self.assertIn("── 01-visit-food", lines)
        self.assertEqual(list(SUBENGINES), ["icp", "usp", "path", "click", "order"])
        with self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
            measure.main(["nobody"])                      # 모르는 이름은 0이 아닌 값으로 끝나요
        self.assertNotEqual(stop.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
