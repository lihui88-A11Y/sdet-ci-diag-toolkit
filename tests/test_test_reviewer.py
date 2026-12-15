import subprocess
import sys
import unittest
from pathlib import Path

from test_reviewer.reviewer import review_path, review_source

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "test_reviewer" / "samples"


class TestReviewerTests(unittest.TestCase):
    def test_bad_sample_catches_all_substantive_defects(self):
        report = review_path(SAMPLES_DIR / "bad_ai_test.py")
        rule_ids = {f.rule_id for f in report.findings}
        self.assertGreater(report.high_count, 0)
        for expected in [
            "UNBOUNDED_LOOP",
            "MISSING_HTTP_TIMEOUT",
            "HARDCODED_SECRET_OR_IP",
            "SWALLOWED_EXCEPTION",
            "STATUS_CODE_ONLY",
            "MISSING_CLEANUP",
        ]:
            self.assertIn(expected, rule_ids)

    def test_good_sample_and_async_cleanup_test_pass_cleanly(self):
        good_report = review_path(SAMPLES_DIR / "good_test.py")
        self.assertEqual(good_report.findings, [])

        async_report = review_path(Path(__file__).resolve().parent / "test_async_fixture_cleanup.py")
        self.assertEqual(async_report.findings, [])

    def test_zero_assertions_and_bounded_while_distinction(self):
        src_zero = """
def test_empty():
    x = 1 + 1
"""
        self.assertEqual({f.rule_id for f in review_source(src_zero)}, {"ZERO_ASSERTIONS"})

        src_bounded_while = """
import time
def poll_with_deadline(fn):
    deadline = time.monotonic() + 5
    while True:
        if fn() or time.monotonic() >= deadline:
            break
"""
        self.assertEqual(review_source(src_bounded_while), [])

    def test_strict_cli_exit_codes(self):
        p_bad = subprocess.run(
            [sys.executable, "-m", "test_reviewer.reviewer", str(SAMPLES_DIR / "bad_ai_test.py"), "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_bad.returncode, 2)

        p_good = subprocess.run(
            [sys.executable, "-m", "test_reviewer.reviewer", str(SAMPLES_DIR / "good_test.py"), "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_good.returncode, 0)


if __name__ == "__main__":
    unittest.main()
