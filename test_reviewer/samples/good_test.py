"""Reliable async VM lifecycle test: config-driven, bounded polling, postconditions, guaranteed cleanup."""

import os
import unittest
import requests


def poll_until_done(session: requests.Session, base_url: str, task_id: str, max_polls: int = 10) -> str:
    for _ in range(max_polls):
        resp = session.get(f"{base_url}/api/tasks/{task_id}", timeout=5)
        resp.raise_for_status()
        state = resp.json().get("state", "Pending")
        if state in {"Success", "Failed"}:
            return state
    return "TimedOut"


class VmLifecycleTests(unittest.TestCase):
    def test_create_and_cleanup_vm_postconditions(self):
        base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:18080")
        username = os.environ.get("TEST_API_USER", "tester")
        password = os.environ.get("TEST_API_PASSWORD", "")

        session = requests.Session()
        created = session.post(
            f"{base_url}/api/vms",
            json={"name": "reliable-vm-test"},
            auth=(username, password),
            timeout=10,
        )
        self.assertEqual(created.status_code, 202)
        payload = created.json()
        vm_id = payload["vm_id"]

        try:
            task_state = poll_until_done(session, base_url, payload["task_id"], max_polls=10)
            self.assertEqual(task_state, "Success")

            vm_resp = session.get(f"{base_url}/api/vms/{vm_id}", timeout=5)
            self.assertEqual(vm_resp.status_code, 200)
            self.assertEqual(vm_resp.json()["state"], "Running")
        finally:
            del_resp = session.delete(f"{base_url}/api/vms/{vm_id}", timeout=10)
            self.assertIn(del_resp.status_code, (200, 202))
            if "task_id" in del_resp.json():
                self.assertEqual(poll_until_done(session, base_url, del_resp.json()["task_id"]), "Success")
            check_after = session.get(f"{base_url}/api/vms/{vm_id}", timeout=5)
            self.assertEqual(check_after.json()["state"], "Deleted")
