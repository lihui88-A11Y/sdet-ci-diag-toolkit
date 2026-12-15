"""AST-based test quality reviewer catching AI-generated test defects.

Unlike superficial style checkers, this module parses Python AST to detect
substantive reliability issues:
  1. UNBOUNDED_LOOP       - while True / while 1 polling without counter or deadline
  2. MISSING_HTTP_TIMEOUT - HTTP calls missing timeout=
  3. HARDCODED_SECRET_OR_IP - RFC 1918 private IPs or hardcoded password/token literals
  4. SWALLOWED_EXCEPTION  - broad except Exception/bare except hiding failures
  5. ZERO_ASSERTIONS      - test_* function with no assertions at all
  6. STATUS_CODE_ONLY     - test_* only asserts HTTP status_code without state checks
  7. MISSING_CLEANUP      - test_* creates resources without try/finally or addCleanup

CLI exit codes:
  0 = pass (or warnings only when --strict is not triggered)
  2 = high-severity findings found under --strict
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

RFC1918_RE = re.compile(
    r"\b(?:10\.(?:\d{1,3}\.){2}\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b"
)
SECRET_KEY_RE = re.compile(r"^(?:password|passwd|pwd|secret|api_key|apikey|access_token|auth_token|private_key)$", re.I)

HTTP_VERBS = {"get", "post", "put", "delete", "patch", "head", "options", "request"}
BOUND_HINT_RE = re.compile(r"(?:max_|limit|retry|retries|attempt|count|deadline|timeout|elapsed|remaining)", re.I)
STATUS_HINT_RE = re.compile(r"^(?:status_code|code|http_code|http_status|status)$", re.I)
CREATE_CALL_RE = re.compile(r"^(?:create_|provision_|allocate_|deploy_|launch_)", re.I)
CLEANUP_CALL_RE = re.compile(r"(?:delete|cleanup|clean_up|destroy|release|teardown|addCleanup)", re.I)


@dataclass
class Finding:
    rule_id: str
    severity: str  # "high" | "medium"
    line: int
    function: str
    message: str
    suggestion: str


@dataclass
class ReviewReport:
    target: str
    files_scanned: int
    findings: list[Finding]

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "high")

    @property
    def medium_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "medium")

    def to_dict(self) -> dict[str, object]:
        return {
            "target": self.target,
            "files_scanned": self.files_scanned,
            "summary": {
                "total": len(self.findings),
                "high": self.high_count,
                "medium": self.medium_count,
                "verdict": "FAIL" if self.high_count > 0 else ("WARN" if self.medium_count > 0 else "PASS"),
            },
            "findings": [asdict(f) for f in self.findings],
        }


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _find_session_vars(tree: ast.AST) -> set[str]:
    names = {"requests", "httpx"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            dotted = _dotted_name(node.value.func)
            if dotted.endswith(("Session", "Client", "AsyncClient")):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        names.add(target.id)
    return names


def _is_truthy_while_test(test: ast.AST) -> bool:
    if isinstance(test, ast.Constant):
        return test.value in (True, 1)
    return False


def _while_has_bound(node: ast.While) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and BOUND_HINT_RE.search(sub.id):
            return True
        if isinstance(sub, ast.Attribute) and BOUND_HINT_RE.search(sub.attr):
            return True
        if isinstance(sub, ast.Call) and _call_name(sub) in {"monotonic", "time", "perf_counter"}:
            return True
    return False


def _is_logging_or_print(stmt: ast.stmt) -> bool:
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        dotted = _dotted_name(stmt.value.func).lower()
        return dotted == "print" or any(x in dotted for x in ("log.", "logger.", "logging."))
    return False


def _except_swallows_failure(handler: ast.ExceptHandler) -> bool:
    is_broad = handler.type is None
    if not is_broad and isinstance(handler.type, ast.Name):
        is_broad = handler.type.id in {"Exception", "BaseException"}
    elif not is_broad and isinstance(handler.type, ast.Tuple):
        is_broad = any(
            isinstance(elt, ast.Name) and elt.id in {"Exception", "BaseException"}
            for elt in handler.type.elts
        )
    if not is_broad:
        return False

    meaningful = []
    for stmt in handler.body:
        if isinstance(stmt, (ast.Pass, ast.Continue)):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is ...:
            continue
        if _is_logging_or_print(stmt):
            continue
        meaningful.append(stmt)
    return len(meaningful) == 0


def _node_is_assertion(node: ast.AST) -> bool:
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.Call):
        dotted = _dotted_name(node.func)
        name = _call_name(node)
        if name.startswith(("assert", "verify_")) or dotted in {"pytest.raises", "pytest.fail", "self.fail"}:
            return True
    return False


def _expr_references_status_only(node: ast.AST) -> bool:
    """Return True if an assertion checks status_code / HTTP code without business state."""
    names: list[str] = []
    attrs: list[str] = []
    keys: list[str] = []
    has_status_symbol = False

    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            names.append(sub.id)
            if STATUS_HINT_RE.match(sub.id):
                has_status_symbol = True
        elif isinstance(sub, ast.Attribute):
            attrs.append(sub.attr)
            if STATUS_HINT_RE.match(sub.attr):
                has_status_symbol = True
        elif isinstance(sub, ast.Subscript) and isinstance(sub.slice, ast.Constant) and isinstance(sub.slice.value, str):
            keys.append(sub.slice.value)
            if STATUS_HINT_RE.match(sub.slice.value):
                has_status_symbol = True

    if not has_status_symbol:
        return False

    non_status_attrs = [a for a in attrs if not STATUS_HINT_RE.match(a) and not a.startswith("assert")]
    non_status_keys = [k for k in keys if not STATUS_HINT_RE.match(k)]
    return not non_status_attrs and not non_status_keys


def _test_creates_resource(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            dotted = _dotted_name(node.func)
            name = _call_name(node)
            if CREATE_CALL_RE.match(name):
                return True
            if dotted.endswith(".post") or name == "post":
                return True
            if any(isinstance(a, ast.Constant) and a.value == "POST" for a in node.args):
                return True
            if any(kw.arg == "method" and isinstance(kw.value, ast.Constant) and kw.value.value == "POST" for kw in node.keywords):
                return True
    return False


def _test_has_guaranteed_cleanup(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    class_has_teardown: bool = False,
) -> bool:
    if class_has_teardown:
        return True
    for node in ast.walk(fn):
        if isinstance(node, ast.Try) and node.finalbody:
            return True
        if isinstance(node, ast.Call) and _call_name(node) == "addCleanup":
            return True
        if isinstance(node, ast.With) and any(
            isinstance(item.context_expr, ast.Call) and CLEANUP_CALL_RE.search(_call_name(item.context_expr))
            for item in node.items
        ):
            return True
    return False


class _TestReviewerVisitor(ast.NodeVisitor):
    def __init__(self, filename: str, session_vars: set[str]):
        self.filename = filename
        self.session_vars = session_vars
        self.findings: list[Finding] = []
        self._func_stack: list[str] = []
        self._class_has_teardown_stack: list[bool] = [False]

    @property
    def current_func(self) -> str:
        return self._func_stack[-1] if self._func_stack else "<module>"

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        has_td = any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and item.name in {"tearDown", "tearDownClass", "asyncTearDown"}
            for item in node.body
        )
        self._class_has_teardown_stack.append(has_td)
        self.generic_visit(node)
        self._class_has_teardown_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self._func_stack.append(node.name)
        self.generic_visit(node)

        if node.name.startswith("test_"):
            assertions: list[ast.AST] = []
            for sub in ast.walk(node):
                if _node_is_assertion(sub):
                    assertions.append(sub)

            if not assertions:
                self.findings.append(
                    Finding(
                        rule_id="ZERO_ASSERTIONS",
                        severity="high",
                        line=node.lineno,
                        function=node.name,
                        message="Test function contains no assertions.",
                        suggestion="Add explicit assertions verifying business state and postconditions.",
                    )
                )
            elif all(_expr_references_status_only(a) for a in assertions):
                self.findings.append(
                    Finding(
                        rule_id="STATUS_CODE_ONLY",
                        severity="medium",
                        line=node.lineno,
                        function=node.name,
                        message="Assertions only verify HTTP status code; async/business state is unchecked.",
                        suggestion="Poll to terminal state and assert actual resource state or response payload fields.",
                    )
                )

            if _test_creates_resource(node) and not _test_has_guaranteed_cleanup(
                node, class_has_teardown=self._class_has_teardown_stack[-1]
            ):
                self.findings.append(
                    Finding(
                        rule_id="MISSING_CLEANUP",
                        severity="medium",
                        line=node.lineno,
                        function=node.name,
                        message="Test creates resources without try/finally, addCleanup, or tearDown protection.",
                        suggestion="Wrap resource creation/assertions in try...finally and verify cleanup completes.",
                    )
                )

        self._func_stack.pop()

    def visit_While(self, node: ast.While) -> None:
        if _is_truthy_while_test(node.test) and not _while_has_bound(node):
            self.findings.append(
                Finding(
                    rule_id="UNBOUNDED_LOOP",
                    severity="high",
                    line=node.lineno,
                    function=self.current_func,
                    message="Unbounded `while True` loop without retry counter or deadline guard.",
                    suggestion="Use `for _ in range(max_polls)` or track `time.monotonic() < deadline`.",
                )
            )
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if _except_swallows_failure(node):
            self.findings.append(
                Finding(
                    rule_id="SWALLOWED_EXCEPTION",
                    severity="high",
                    line=node.lineno,
                    function=self.current_func,
                    message="Broad except block silently swallows exceptions without re-raising or recording failure.",
                    suggestion="Catch specific exceptions or re-raise/fail explicitly so errors do not masquerade as pass.",
                )
            )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        dotted = _dotted_name(node.func)
        parts = dotted.split(".")

        # Check HTTP timeout on requests / Session / httpx / urlopen
        is_http_call = False
        has_timeout = any(kw.arg == "timeout" for kw in node.keywords)
        if dotted in {"urlopen", "urllib.request.urlopen"}:
            is_http_call = True
            if len(node.args) >= 3:
                has_timeout = True
        elif len(parts) == 2 and parts[1] in HTTP_VERBS:
            obj = parts[0]
            if obj in self.session_vars or "session" in obj.lower() or "http_client" in obj.lower():
                is_http_call = True

        if is_http_call and not has_timeout:
            self.findings.append(
                Finding(
                    rule_id="MISSING_HTTP_TIMEOUT",
                    severity="high",
                    line=node.lineno,
                    function=self.current_func,
                    message=f"HTTP call `{dotted}(...)` omits `timeout=` and may hang CI indefinitely.",
                    suggestion="Pass an explicit `timeout=` parameter (e.g., `timeout=10`).",
                )
            )

        # Check secret kwargs such as auth=("user", "pass") or password="..."
        for kw in node.keywords:
            if kw.arg and SECRET_KEY_RE.match(kw.arg) and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str) and kw.value.value:
                self.findings.append(
                    Finding(
                        rule_id="HARDCODED_SECRET_OR_IP",
                        severity="high",
                        line=node.lineno,
                        function=self.current_func,
                        message=f"Hardcoded secret literal passed to `{kw.arg}=`.",
                        suggestion="Read credentials from environment variables or a secure secret provider.",
                    )
                )
            if kw.arg == "auth" and isinstance(kw.value, ast.Tuple) and len(kw.value.elts) >= 2:
                second = kw.value.elts[1]
                if isinstance(second, ast.Constant) and isinstance(second.value, str) and second.value:
                    self.findings.append(
                        Finding(
                            rule_id="HARDCODED_SECRET_OR_IP",
                            severity="high",
                            line=node.lineno,
                            function=self.current_func,
                            message="Hardcoded credential tuple passed to `auth=`.",
                            suggestion="Read test credentials from environment variables (e.g., `os.environ`).",
                        )
                    )

        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value:
            for target in node.targets:
                if isinstance(target, ast.Name) and SECRET_KEY_RE.match(target.id):
                    self.findings.append(
                        Finding(
                            rule_id="HARDCODED_SECRET_OR_IP",
                            severity="high",
                            line=node.lineno,
                            function=self.current_func,
                            message=f"Hardcoded credential assigned to `{target.id}`.",
                            suggestion="Read credentials from environment variables instead of source literals.",
                        )
                    )
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and RFC1918_RE.search(node.value):
            ip = RFC1918_RE.search(node.value).group(0)
            self.findings.append(
                Finding(
                    rule_id="HARDCODED_SECRET_OR_IP",
                    severity="high",
                    line=node.lineno,
                    function=self.current_func,
                    message=f"Hardcoded private environment IP `{ip}` found in source.",
                    suggestion="Parameterize environment addresses via env vars or test config fixtures.",
                )
            )


def review_source(source: str, filename: str = "<string>") -> list[Finding]:
    """Parse Python source and return sorted AST quality findings."""
    tree = ast.parse(source, filename=filename)
    session_vars = _find_session_vars(tree)
    visitor = _TestReviewerVisitor(filename=filename, session_vars=session_vars)
    visitor.visit(tree)

    # Deduplicate same rule on the exact same line and sort deterministically
    seen: set[tuple[str, int, str]] = set()
    unique: list[Finding] = []
    for f in sorted(visitor.findings, key=lambda x: (x.line, x.rule_id)):
        key = (f.rule_id, f.line, f.message)
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


def review_path(target: str | Path) -> ReviewReport:
    """Scan a Python file or directory of Python files."""
    path = Path(target)
    if path.is_file():
        files = [path]
    elif path.is_dir():
        files = sorted(p for p in path.rglob("*.py") if "__pycache__" not in p.parts)
    else:
        raise FileNotFoundError(f"Path not found: {target}")

    all_findings: list[Finding] = []
    for py_file in files:
        source = py_file.read_text(encoding="utf-8")
        findings = review_source(source, filename=str(py_file))
        for f in findings:
            if len(files) > 1:
                f.function = f"{py_file.name}:{f.function}"
        all_findings.extend(findings)

    return ReviewReport(target=str(path), files_scanned=len(files), findings=all_findings)


def format_report(report: ReviewReport, fmt: str = "table") -> str:
    if fmt == "json":
        return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)

    lines: list[str] = []
    verdict = report.to_dict()["summary"]["verdict"]
    if fmt == "markdown":
        lines.append(f"### Test Code Review: `{report.target}` ({verdict})")
        lines.append(f"- Files scanned: {report.files_scanned} | High: {report.high_count} | Medium: {report.medium_count}")
        if report.findings:
            lines.append("")
            lines.append("| Severity | Line | Function | Rule | Message |")
            lines.append("| --- | --- | --- | --- | --- |")
            for f in report.findings:
                lines.append(f"| {f.severity} | {f.line} | `{f.function}` | `{f.rule_id}` | {f.message} |")
        return "\n".join(lines)

    lines.append(
        f"Target: {report.target} | Files: {report.files_scanned} | "
        f"High: {report.high_count} | Medium: {report.medium_count} | Verdict: {verdict}"
    )
    if not report.findings:
        lines.append("No issues detected.")
        return "\n".join(lines)

    lines.append("-" * 88)
    for f in report.findings:
        lines.append(f"[{f.severity.upper():6}] line {f.line:<4} {f.function:<32} {f.rule_id}")
        lines.append(f"         {f.message}")
        lines.append(f"         Fix: {f.suggestion}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AST-based Python test quality reviewer")
    parser.add_argument("path", help="Python test file or directory to inspect")
    parser.add_argument("--format", choices=["table", "json", "markdown"], default="table", help="Output format")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 when any high-severity defect is found")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = review_path(args.path)
    print(format_report(report, fmt=args.format))
    if args.strict and report.high_count > 0:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
