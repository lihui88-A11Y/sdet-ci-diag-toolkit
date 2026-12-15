import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

from perf_analyzer.analyzer import analyze_run, load_and_analyze, percentile

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "perf_analyzer" / "samples"


class PerfAnalyzerTests(unittest.TestCase):
    def test_percentile_linear_interpolation(self):
        self.assertAlmostEqual(percentile([10, 20, 30, 40], 50), 25.0)
        self.assertAlmostEqual(percentile([10, 20, 30, 40], 90), 37.0)

    def test_synthetic_10g_blocks_lossless_claim(self):
        result = load_and_analyze(SAMPLES_DIR / "synthetic_10g_runs.json")
        self.assertEqual(result["status"], "COMPLETED_WITH_LIMITATIONS")
        self.assertTrue(result["environment_restored"])
        self.assertEqual(len(result["error_counter_events"]), 1)
        self.assertEqual(result["frequency_warning_trials"]["virtual"], 2)
        self.assertEqual(len(result["tail_regressions"]), 1)
        self.assertIn("DO_NOT_CLAIM_LOSSLESS_PASSTHROUGH", result["claim_guards"])
        self.assertIn("DO_NOT_CLAIM_PASS_WITHOUT_ACCEPTANCE_THRESHOLD", result["claim_guards"])

    def test_clean_pass_runs_reaches_pass(self):
        result = load_and_analyze(SAMPLES_DIR / "clean_pass_runs.json")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["claim_guards"], [])
        self.assertEqual(result["threshold_failures"], [])

    def test_incomplete_when_restore_fails_or_link_down(self):
        data = json.loads((SAMPLES_DIR / "clean_pass_runs.json").read_text(encoding="utf-8"))
        bad_restore = copy.deepcopy(data)
        bad_restore["hardware_restore"]["nodes"]["node-b"]["observed_rate_gbps"] = 10
        r1 = analyze_run(bad_restore)
        self.assertEqual(r1["status"], "INCOMPLETE")
        self.assertFalse(r1["environment_restored"])

        bad_link = copy.deepcopy(data)
        bad_link["trials"][0]["link_active"] = False
        r2 = analyze_run(bad_link)
        self.assertEqual(r2["status"], "INCOMPLETE")
        self.assertTrue(any(v.get("reason") == "link_inactive" for v in r2["violations"]))

    def test_cli_strict_pass_exit_codes(self):
        p_lim = subprocess.run(
            [sys.executable, "-m", "perf_analyzer.analyzer", "--input", str(SAMPLES_DIR / "synthetic_10g_runs.json"), "--strict-pass"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_lim.returncode, 2)

        p_pass = subprocess.run(
            [sys.executable, "-m", "perf_analyzer.analyzer", "--input", str(SAMPLES_DIR / "clean_pass_runs.json"), "--strict-pass"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p_pass.returncode, 0)


if __name__ == "__main__":
    unittest.main()
