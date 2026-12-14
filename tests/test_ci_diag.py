"""Tests for CI first-failure diagnosis and masking prevention."""

import unittest
from pathlib import Path

from ci_diag.parser import diagnose_log

SAMPLES = Path(__file__).resolve().parent.parent / "ci_diag" / "samples"


class CiDiagTests(unittest.TestCase):
    def test_upload_failure_does_not_mask_earlier_test_assertion(self):
        result = diagnose_log((SAMPLES / "masked_upload_failure.log").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["category"], "product_assertion")
        self.assertEqual(result["first_failure"]["line"], 3)
        self.assertIn("Expected Active got Pending", result["first_failure"]["text"])
        self.assertTrue(any(s["category"] == "ci_packaging" for s in result["secondary_signals"]))

    def test_classifies_infra_and_script_failures_and_unknown(self):
        env_res = diagnose_log((SAMPLES / "env_timeout.log").read_text(encoding="utf-8"))
        self.assertEqual(env_res["category"], "environment_infra")

        script_res = diagnose_log((SAMPLES / "script_syntax_error.log").read_text(encoding="utf-8"))
        self.assertEqual(script_res["category"], "test_script")

        unknown_res = diagnose_log((SAMPLES / "insufficient_unknown.log").read_text(encoding="utf-8"))
        self.assertEqual(unknown_res["status"], "unknown")
        self.assertIsNone(unknown_res["first_failure"])

        green_res = diagnose_log((SAMPLES / "green_build.log").read_text(encoding="utf-8"))
        self.assertEqual(green_res["status"], "passed")
