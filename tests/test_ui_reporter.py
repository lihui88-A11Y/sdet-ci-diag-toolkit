"""Tests for HTML defect report generation and Partial/Unknown safeguards."""

import unittest

from ui_reporter.report_html import determine_verdict, render_html_report


class UiReporterTests(unittest.TestCase):
    def test_missing_terminal_state_cannot_render_pass(self):
        self.assertEqual(
            determine_verdict({"case_id": "UI-1", "verdict": "PASS", "observations": ["clicked submit"]}),
            "PARTIAL",
        )
        self.assertEqual(determine_verdict({"case_id": "UI-2"}), "UNKNOWN")

    def test_escapes_html_and_renders_complete_finding(self):
        report = render_html_report(
            [
                {
                    "case_id": "UI-3<script>",
                    "verdict": "FAIL",
                    "expected": "Active",
                    "actual": "Pending",
                    "terminal_state": "Pending",
                    "observations": ["HTTP 202 returned", "order stayed Pending"],
                }
            ]
        )
        self.assertNotIn("<script>", report)
        self.assertIn("&lt;script&gt;", report)
        self.assertIn("FAIL", report)
        self.assertIn("Pending", report)
