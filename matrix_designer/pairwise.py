"""Pairwise combinatorial test matrix generator with business constraint pruning."""

import argparse
import itertools
import json
from pathlib import Path


def is_valid_combo(combo: dict, forbidden_rules: list[dict]) -> bool:
    """Return False when a combination matches any forbidden constraint dictionary."""
    return not any(all(combo.get(k) == v for k, v in rule.items()) for rule in forbidden_rules)


def generate_pairwise_matrix(parameters: dict[str, list[str]], forbidden_rules: list[dict] | None = None) -> dict:
    """Generate a deterministic 2-wise test matrix covering all valid parameter pairs."""
    forbidden = forbidden_rules or []
    keys = list(parameters.keys())
    all_combos = [dict(zip(keys, vals)) for vals in itertools.product(*(parameters[k] for k in keys))]
    valid_combos = [c for c in all_combos if is_valid_combo(c, forbidden)]

    required_pairs = set()
    for i, k1 in enumerate(keys):
        for k2 in keys[i + 1 :]:
            for combo in valid_combos:
                required_pairs.add((k1, combo[k1], k2, combo[k2]))

    selected = []
    covered_pairs = set()
    remaining = list(valid_combos)
    while covered_pairs != required_pairs and remaining:
        best = max(
            remaining,
            key=lambda c: sum(
                1
                for i, k1 in enumerate(keys)
                for k2 in keys[i + 1 :]
                if (k1, c[k1], k2, c[k2]) not in covered_pairs
            ),
        )
        selected.append(best)
        remaining.remove(best)
        for i, k1 in enumerate(keys):
            for k2 in keys[i + 1 :]:
                covered_pairs.add((k1, best[k1], k2, best[k2]))

    return {
        "full_cartesian_count": len(all_combos),
        "valid_cartesian_count": len(valid_combos),
        "pruned_invalid_count": len(all_combos) - len(valid_combos),
        "pairwise_count": len(selected),
        "pair_coverage": round(len(covered_pairs) / len(required_pairs), 4) if required_pairs else 1.0,
        "cases": selected,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    args = parser.parse_args(argv)
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    result = generate_pairwise_matrix(spec["parameters"], spec.get("forbidden", []))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
