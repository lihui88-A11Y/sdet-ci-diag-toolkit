#!/usr/bin/env bash
set -euo pipefail

# Bad sample must be rejected with exit code 2 under --strict
set +e
python3 -m test_reviewer.reviewer test_reviewer/samples/bad_ai_test.py --strict >/dev/null
status=$?
set -e
if [ "$status" -ne 2 ]; then
  echo "expected exit code 2 on bad_ai_test.py --strict, got $status" >&2
  exit 1
fi

# Good sample must pass with exit code 0 under --strict
python3 -m test_reviewer.reviewer test_reviewer/samples/good_test.py --strict >/dev/null

echo "review-automation-cases skill verified"
