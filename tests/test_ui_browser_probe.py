"""Tests for UI probe detecting false-success banner when backend remains Pending."""

import unittest
from threading import Thread
from urllib.request import urlopen

from ui_reporter.browser_probe import verify_ui_vs_backend
from ui_reporter.demo_app import OrderApp
from ui_reporter.report_html import render_html_report


class UiBrowserProbeTests(unittest.TestCase):
    def setUp(self):
        self.app = OrderApp()
        self.thread = Thread(target=self.app.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.app.server_port}"

    def tearDown(self):
        self.app.shutdown()
        self.app.server_close()
        self.thread.join(timeout=3)

    def test_ui_page_renders_and_probe_flags_pending_mismatch(self):
        with urlopen(f"{self.base}/ui", timeout=3) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn(b"Create Order", resp.read())

        finding = verify_ui_vs_backend(self.base, simulate_stuck=True)
        self.assertEqual(finding["verdict"], "FAIL")
        self.assertEqual(finding["terminal_state"], "Pending")
        html_doc = render_html_report([finding])
        self.assertIn("FAIL", html_doc)
        self.assertIn("Pending", html_doc)
