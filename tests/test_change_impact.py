"""Tests for diff-to-regression mapping and false-green risk warnings."""

import json
import unittest
from pathlib import Path

from change_impact.mapper import analyze_diff

SAMPLES = Path(__file__).resolve().parent.parent / "change_impact" / "samples"


class ChangeImpactTests(unittest.TestCase):
    def setUp(self):
        self.feature_map = json.loads((SAMPLES / "feature_map.json").read_text(encoding="utf-8"))

    def test_docs_only_diff_triggers_no_suites_or_migration(self):
        res = analyze_diff((SAMPLES / "docs_only.diff").read_text(encoding="utf-8"), self.feature_map)
        self.assertEqual(res["changed_files"], ["README.md"])
        self.assertEqual(res["recommended_suites"], [])
        self.assertFalse(res["requires_db_migration"])
        self.assertEqual(res["false_green_warnings"], [])

    def test_flags_deleted_assertion_and_added_skip(self):
        res = analyze_diff((SAMPLES / "weakened_assertion.diff").read_text(encoding="utf-8"), self.feature_map)
        risks = {w["risk"] for w in res["false_green_warnings"]}
        self.assertIn("assertion_removed", risks)
        self.assertIn("test_skipped", risks)

    def test_maps_api_and_migration_changes(self):
        res = analyze_diff((SAMPLES / "api_and_schema.diff").read_text(encoding="utf-8"), self.feature_map)
        self.assertTrue(res["requires_db_migration"])
        self.assertEqual(
            res["recommended_suites"],
            ["tests/api/test_orders.py", "tests/db/test_schema_sync.py"],
        )
