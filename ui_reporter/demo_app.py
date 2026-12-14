"""Local synthetic async web service for testing bounded polling, UI state mismatch, and cleanup."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from uuid import uuid4

UI_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Synthetic Order Lab</title></head>
<body>
  <h1>Synthetic Order Lab</h1>
  <button id="create-btn" type="button">Create Order</button>
  <label><input id="stuck-toggle" type="checkbox"> Simulate stuck task</label>
  <div id="ui-status">idle</div>
  <script>
    document.getElementById('create-btn').addEventListener('click', async () => {
      const stuck = document.getElementById('stuck-toggle').checked;
      const resp = await fetch('/orders', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({stuck})
      });
      const data = await resp.json();
      document.getElementById('ui-status').textContent = 'Created:' + data.order_id;
    });
  </script>
</body></html>
"""


class OrderApp(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), OrderHandler)
        self.orders = {}
        self.tasks = {}


class OrderHandler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass

    def _send(self, code: int, body: dict | str, content_type: str = "application/json") -> None:
        raw = (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/ui"):
            return self._send(200, UI_HTML, "text/html")
        if path.startswith("/tasks/"):
            tid = path.removeprefix("/tasks/")
            task = self.server.tasks.get(tid)
            if not task:
                return self._send(404, {"error": "task not found"})
            task["polls"] += 1
            if task["state"] == "InProgress" and task["polls"] >= 2 and not task["stuck"]:
                order = self.server.orders[task["order_id"]]
                task["state"] = "Success"
                order["state"] = "Active" if task["op"] == "create" else "Deleted"
            return self._send(200, {"task_id": tid, "state": task["state"]})
        if path.startswith("/orders/"):
            oid = path.removeprefix("/orders/")
            order = self.server.orders.get(oid)
            return self._send(200 if order else 404, order or {"error": "order not found"})
        return self._send(404, {"error": "unknown endpoint"})

    def do_POST(self):
        if urlparse(self.path).path != "/orders":
            return self._send(404, {"error": "unknown endpoint"})
        length = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(length) or b"{}")
        oid = uuid4().hex
        tid = uuid4().hex
        self.server.orders[oid] = {"order_id": oid, "state": "Pending"}
        self.server.tasks[tid] = {"order_id": oid, "op": "create", "stuck": bool(req.get("stuck")), "polls": 0, "state": "InProgress"}
        return self._send(202, {"order_id": oid, "task_id": tid, "state": "Pending"})

    def do_DELETE(self):
        oid = urlparse(self.path).path.removeprefix("/orders/")
        order = self.server.orders.get(oid)
        if not order:
            return self._send(404, {"error": "order not found"})
        tid = uuid4().hex
        order["state"] = "Deleting"
        self.server.tasks[tid] = {"order_id": oid, "op": "delete", "stuck": False, "polls": 0, "state": "InProgress"}
        return self._send(202, {"order_id": oid, "task_id": tid})
