"""CI first-failure log diagnoser that prevents post-step errors from masking root failures."""

import argparse
import json
import re
from pathlib import Path

PATTERNS = [
    ("product_assertion", re.compile(r"\b(AssertionError|FAILED\s+tests/|Expected\s+.+\s+got\s+.+|HTTP\s+500)\b")),
    ("test_script", re.compile(r"\b(SyntaxError|IndentationError|ModuleNotFoundError|NameError|TypeError:\s+missing)\b")),
    ("environment_infra", re.compile(r"\b(ConnectionRefusedError|ReadTimeout|timed out connecting|No space left on device|503 Service Unavailable|OOMKilled)\b", re.I)),
    ("ci_packaging", re.compile(r"\b(artifact upload failed|junit upload error|docker push failed|exit code 1)\b", re.I)),
]


def diagnose_log(log_text: str) -> dict:
    """Return the earliest actionable failure signal, category, and cited lines."""
    lines = log_text.splitlines()
    hits = []
    for idx, line in enumerate(lines, start=1):
        for category, regex in PATTERNS:
            if regex.search(line):
                hits.append({"line": idx, "category": category, "text": line.strip()})
                break

    if not hits:
        has_success = any("0 failed" in line.lower() or "build succeeded" in line.lower() for line in lines)
        return {
            "status": "passed" if has_success else "unknown",
            "category": "none" if has_success else "unknown",
            "first_failure": None,
            "secondary_signals": [],
            "confidence": "high" if has_success else "low",
        }

    # Prefer earliest real test/env/script failure over later ci_packaging cleanup/upload errors.
    non_packaging = [h for h in hits if h["category"] != "ci_packaging"]
    primary = non_packaging[0] if non_packaging else hits[0]
    secondary = [h for h in hits if h is not primary]

    return {
        "status": "failed",
        "category": primary["category"],
        "first_failure": primary,
        "secondary_signals": secondary[:5],
        "confidence": "high" if non_packaging else "medium",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_file", type=Path)
    args = parser.parse_args(argv)
    result = diagnose_log(args.log_file.read_text(encoding="utf-8"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
