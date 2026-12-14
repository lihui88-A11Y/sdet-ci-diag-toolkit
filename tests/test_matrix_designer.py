"""Tests for pairwise matrix generation and invalid-combination pruning."""

import json
import unittest
from pathlib import Path

from matrix_designer.pairwise import generate_pairwise_matrix, is_valid_combo

SAMPLES = Path(__file__).resolve().parent.parent / "matrix_designer" / "samples"


class MatrixDesignerTests(unittest.TestCase):
    def test_prunes_forbidden_combinations_and_achieves_full_pair_coverage(self):
        spec = json.loads((SAMPLES / "vm_passthrough_constraints.json").read_text(encoding="utf-8"))
        res = generate_pairwise_matrix(spec["parameters"], spec["forbidden"])
        self.assertGreater(res["pruned_invalid_count"], 0)
        self.assertLess(res["pairwise_count"], res["valid_cartesian_count"])
        self.assertEqual(res["pair_coverage"], 1.0)
        for case in res["cases"]:
            self.assertTrue(is_valid_combo(case, spec["forbidden"]))
