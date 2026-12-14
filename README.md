# SDET CI & Diagnostic Toolkit

[![CI](https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/lihui88-A11Y/sdet-ci-diag-toolkit/actions/workflows/ci.yml)

Practical SDET engineering utilities focused on test reliability, CI triage, diff-based regression scoping, and strict postcondition verification.

## Capabilities

| Module | Problem solved | Key anti-pattern caught |
| --- | --- | --- |
| `ci_diag/` | Locate the first actionable root failure in multi-stage CI logs | Post-test JUnit/artifact upload errors masking earlier product assertions |
| `change_impact/` | Map `git diff` paths to targeted regression suites | Docs-only diffs triggering DB migrations; deleted assertions or added `@skip` causing false greens |
| `ui_reporter/` + `tests/test_async_fixture_cleanup.py` | Bounded async polling, guaranteed `finally` cleanup, and XSS-safe HTML defect reports | HTTP 202 treated as complete; resource leaks on test failure; missing terminal state marked PASS |

## Quickstart

Requires Python 3.10+ with zero third-party dependencies.

```bash
python3 -m unittest discover -s tests -v
python3 -m ci_diag.parser ci_diag/samples/masked_upload_failure.log
python3 -m change_impact.mapper --diff change_impact/samples/weakened_assertion.diff --map change_impact/samples/feature_map.json
```

## Layout

```text
.github/workflows/ci.yml
ci_diag/          # First-failure CI log parser & synthetic log samples
change_impact/    # Diff-to-suite mapper & false-green detector
ui_reporter/      # Local async web app & Partial/Unknown-safe HTML defect reporter
tests/            # Unit, async fixture cleanup, and HTML reporter checks
```
