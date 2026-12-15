#!/usr/bin/env bash
set -euo pipefail

# Complete plan sample must pass structural check (exit 0)
python3 skills/review-test-plan/check_plan.py skills/review-test-plan/sample_plan.md >/dev/null

# Incomplete plan sample must fail structural check (exit 2)
set +e
python3 skills/review-test-plan/check_plan.py skills/review-test-plan/sample_incomplete_plan.md >/dev/null
status=$?
set -e
if [ "$status" -ne 2 ]; then
  echo "expected exit code 2 for sample_incomplete_plan.md, got $status" >&2
  exit 1
fi

echo "review-test-plan skill verified"
