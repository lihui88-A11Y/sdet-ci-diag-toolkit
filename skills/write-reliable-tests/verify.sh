#!/usr/bin/env bash
set -euo pipefail

# Verify reference async test passes AST quality review strictly
python3 -m test_reviewer.reviewer tests/test_async_fixture_cleanup.py --strict >/dev/null

# Execute reference async cleanup test against live local mock server
python3 -m unittest tests.test_async_fixture_cleanup -v

echo "write-reliable-tests skill verified"
