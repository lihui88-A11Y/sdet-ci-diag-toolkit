"""Analyze git diffs for targeted regression suites and test-weakening risks."""

import argparse
import json
import re
from pathlib import Path

ASSERTION_DROP_RE = re.compile(r"^-\s*(?:assert\b|self\.assert\w+\(|expect\()")
SKIP_ADD_RE = re.compile(r"^\+\s*@?(?:pytest\.mark\.skip|unittest\.skip|skipIf)\b")
BROAD_PASS_RE = re.compile(r"^\+\s*except\s+Exception\b.*:\s*$")


def analyze_diff(diff_text: str, feature_map: dict) -> dict:
    """Map changed files to targeted regression suites and flag test-weakening edits."""
    changed_files = []
    warnings = []
    current_file = None

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:].strip()
            if current_file not in changed_files:
                changed_files.append(current_file)
            continue
        if raw_line.startswith("--- ") or raw_line.startswith("+++ ") or raw_line.startswith("@@"):
            continue
        if ASSERTION_DROP_RE.match(raw_line):
            warnings.append({"file": current_file, "risk": "assertion_removed", "line": raw_line})
        elif SKIP_ADD_RE.match(raw_line):
            warnings.append({"file": current_file, "risk": "test_skipped", "line": raw_line})
        elif BROAD_PASS_RE.match(raw_line):
            warnings.append({"file": current_file, "risk": "broad_exception_handler", "line": raw_line})

    suites = set()
    requires_db_migration = False
    for path in changed_files:
        for rule in feature_map.get("rules", []):
            if any(path.startswith(prefix) for prefix in rule.get("prefixes", [])):
                suites.update(rule.get("suites", []))
                if rule.get("db_migration"):
                    requires_db_migration = True

    return {
        "changed_files": changed_files,
        "recommended_suites": sorted(suites),
        "requires_db_migration": requires_db_migration,
        "false_green_warnings": warnings,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diff", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    args = parser.parse_args(argv)
    feature_map = json.loads(args.map.read_text(encoding="utf-8"))
    result = analyze_diff(args.diff.read_text(encoding="utf-8"), feature_map)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
