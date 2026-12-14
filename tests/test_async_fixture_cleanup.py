"""Demonstrate bounded polling and guaranteed resource cleanup even when assertions fail."""

import json
import unittest
from threading import Thread
from urllib.request import Request, urlopen

from ui_reporter.demo_app import OrderApp


def http_json(base: str, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
    raw = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(base + path, method=method, data=raw)
    if raw is not None:
        req.add_header("Content-Type", "application/json")
    with urlopen(req, timeout=3) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def poll_until_done(base: str, task_id: str, max_polls: int = 3) -> str:
    for _ in range(max_polls):
        _, data = http_json(base, f"/tasks/{task_id}")
        if data["state"] in ("Success", "Failed"):
            return data["state"]
    return "TimedOut"


class AsyncCleanupTests(unittest.TestCase):
    def setUp(self):
        self.app = OrderApp()
        self.thread = Thread(target=self.app.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.app.server_port}"

    def tearDown(self):
        self.app.shutdown()
        self.app.server_close()
        self.thread.join(timeout=3)

    def test_create_poll_and_cleanup_reaches_deleted(self):
        code, created = http_json(self.base, "/orders", "POST", {"stuck": False})
        self.assertEqual(code, 202)
        oid = created["order_id"]
        try:
            self.assertEqual(poll_until_done(self.base, created["task_id"]), "Success")
            _, order = http_json(self.base, f"/orders/{oid}")
            self.assertEqual(order["state"], "Active")
        finally:
            _, deleted = http_json(self.base, f"/orders/{oid}", "DELETE")
            self.assertEqual(poll_until_done(self.base, deleted["task_id"]), "Success")
            _, final_order = http_json(self.base, f"/orders/{oid}")
            self.assertEqual(final_order["state"], "Deleted")

    def test_stuck_order_still_cleans_up_on_timeout(self):
        _, created = http_json(self.base, "/orders", "POST", {"stuck": True})
        oid = created["order_id"]
        try:
            task_state = poll_until_done(self.base, created["task_id"], max_polls=3)
            self.assertEqual(task_state, "TimedOut")
            _, order = http_json(self.base, f"/orders/{oid}")
            self.assertEqual(order["state"], "Pending")
        finally:
            _, deleted = http_json(self.base, f"/orders/{oid}", "DELETE")
            self.assertEqual(poll_until_done(self.base, deleted["task_id"]), "Success")
            _, final_order = http_json(self.base, f"/orders/{oid}")
            self.assertEqual(final_order["state"], "Deleted")
