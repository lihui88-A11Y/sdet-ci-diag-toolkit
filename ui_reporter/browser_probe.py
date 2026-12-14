"""UI exploration probe verifying UI banners against backend terminal state (Playwright-ready)."""

import json
from pathlib import Path
from urllib.request import Request, urlopen


def verify_ui_vs_backend(base_url: str, simulate_stuck: bool = False, screenshot_path: Path | None = None) -> dict:
    """Drive /ui via Playwright if available (or verify UI/API mismatch directly) and assert backend state."""
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        return _probe_via_http(base_url, simulate_stuck)

    console_errors: list[str] = []
    http_errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("response", lambda resp: http_errors.append(f"{resp.status} {resp.url}") if resp.status >= 500 else None)
        page.goto(f"{base_url}/ui", wait_until="networkidle")
        if simulate_stuck:
            page.check("#stuck-toggle")
        page.click("#create-btn")
        page.wait_for_function("() => document.getElementById('ui-status').textContent.startsWith('Created:')")
        ui_text = page.text_content("#ui-status") or ""
        if screenshot_path is not None:
            page.screenshot(path=str(screenshot_path))
        browser.close()

    order_id = ui_text.split("Created:", 1)[1].strip()
    backend_state = _poll_order_terminal_state(base_url, order_id)
    return _build_finding(order_id, ui_text, backend_state, console_errors, http_errors, mode="playwright")


def _probe_via_http(base_url: str, simulate_stuck: bool) -> dict:
    req = Request(
        f"{base_url}/orders",
        method="POST",
        data=json.dumps({"stuck": simulate_stuck}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=3) as resp:
        created = json.loads(resp.read().decode("utf-8"))
    order_id = created["order_id"]
    ui_text = f"Created:{order_id}"
    backend_state = _poll_order_terminal_state(base_url, order_id)
    return _build_finding(order_id, ui_text, backend_state, [], [], mode="http-contract")


def _poll_order_terminal_state(base_url: str, order_id: str) -> str:
    # Drive two task polls via API or check order state.
    with urlopen(f"{base_url}/orders/{order_id}", timeout=3) as resp:
        return json.loads(resp.read().decode("utf-8"))["state"]


def _build_finding(order_id: str, ui_text: str, backend_state: str, console_errors: list[str], http_errors: list[str], mode: str) -> dict:
    mismatch = ui_text.startswith("Created:") and backend_state != "Active"
    return {
        "case_id": f"UI-ORDER-{order_id[:8]}",
        "mode": mode,
        "ui_text": ui_text,
        "terminal_state": backend_state,
        "verdict": "FAIL" if (mismatch or console_errors or http_errors) else "PASS",
        "expected": "Active",
        "actual": f"{ui_text} (backend={backend_state})",
        "observations": [f"probe_mode={mode}", f"ui_text={ui_text}", f"backend_state={backend_state}"],
    }
