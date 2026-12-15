"""Paired performance benchmark analyzer with honest conclusion boundaries.

Designed from real physical-vs-VM passthrough benchmark lessons:
  - Means alone hide P99 tail latency regressions and run-to-run jitter (CV%).
  - Hardware/link error counter increments and CPU frequency drift must be reported.
  - Missing acceptance thresholds, unverified restoration, or tail anomalies block
    "PASS" / "lossless" claims via explicit claim_guards and COMPLETED_WITH_LIMITATIONS.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path


def percentile(xs: list[float], p: float) -> float:
    """Compute linear-interpolated percentile p in [0, 100]."""
    if not xs:
        raise ValueError("Cannot compute percentile of empty list")
    ordered = sorted(float(v) for v in xs)
    idx = (len(ordered) - 1) * (p / 100.0)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo)


def _check_hardware_restore(restore_info: dict | None) -> tuple[bool, list[str]]:
    if not restore_info or not isinstance(restore_info, dict):
        return False, ["hardware_restore section missing"]
    issues: list[str] = []
    if not restore_info.get("restored", False):
        issues.append("hardware_restore.restored is false")

    nodes = restore_info.get("nodes")
    if isinstance(nodes, dict) and nodes:
        for node, info in sorted(nodes.items()):
            observed = info.get("observed_rate_gbps")
            expected = info.get("expected_rate_gbps")
            if observed != expected:
                issues.append(f"{node} link rate mismatch (observed={observed}, expected={expected})")
    elif "observed_rate_gbps" in restore_info or "expected_rate_gbps" in restore_info:
        if restore_info.get("observed_rate_gbps") != restore_info.get("expected_rate_gbps"):
            issues.append(
                f"link rate mismatch (observed={restore_info.get('observed_rate_gbps')}, "
                f"expected={restore_info.get('expected_rate_gbps')})"
            )
    return len(issues) == 0, issues


def analyze_run(data: dict) -> dict:
    """Analyze paired physical vs virtual trials and enforce conclusion boundaries."""
    trials: list[dict] = list(data.get("trials", []))
    cv_warn_threshold = float(data.get("cv_warn_threshold_percent", 5.0))
    tail_warn_threshold = float(data.get("tail_warn_threshold_percent", 15.0))
    expected_repeats = data.get("expected_repeats")
    acceptance_threshold = data.get("acceptance_threshold")
    known_notes = [str(n) for n in data.get("known_environment_notes", []) if str(n).strip()]

    violations: list[dict] = []
    error_counter_events: list[dict] = []
    frequency_warning_trials: dict[str, int] = {"physical": 0, "virtual": 0}
    valid_trials: list[dict] = []

    for idx, t in enumerate(trials):
        mode = str(t.get("mode", "unknown"))
        metric = str(t.get("metric", "unknown"))
        size = t.get("payload_size")
        rc = int(t.get("returncode", 0))
        link_active = bool(t.get("link_active", True))

        if rc != 0:
            violations.append({"trial_index": idx, "mode": mode, "metric": metric, "size": size, "reason": f"nonzero_returncode:{rc}"})
        if not link_active:
            violations.append({"trial_index": idx, "mode": mode, "metric": metric, "size": size, "reason": "link_inactive"})

        counters_before = t.get("counters_before") or {}
        counters_after = t.get("counters_after") or {}
        for key in sorted(set(counters_before) & set(counters_after)):
            delta = float(counters_after[key]) - float(counters_before[key])
            if delta > 0:
                error_counter_events.append(
                    {
                        "trial_index": idx,
                        "mode": mode,
                        "metric": metric,
                        "size": size,
                        "round": t.get("round"),
                        "counter": key,
                        "delta": delta,
                    }
                )

        if t.get("cpu_frequency_warning"):
            frequency_warning_trials[mode] = frequency_warning_trials.get(mode, 0) + 1

        if mode in {"physical", "virtual"}:
            valid_trials.append(t)

    # Group by (metric, payload_size)
    group_keys = sorted(
        {(str(t["metric"]), int(t["payload_size"]), str(t.get("unit", "")), bool(t.get("higher_is_better", True))) for t in valid_trials},
        key=lambda k: (k[0], k[1]),
    )

    summaries: list[dict] = []
    high_cv_groups: list[dict] = []
    tail_regressions: list[dict] = []
    threshold_failures: list[str] = []

    for metric, size, unit, higher_is_better in group_keys:
        entry: dict[str, object] = {
            "metric": metric,
            "payload_size": size,
            "unit": unit,
            "higher_is_better": higher_is_better,
        }
        for mode in ("physical", "virtual"):
            group = [t for t in valid_trials if t["metric"] == metric and int(t["payload_size"]) == size and t["mode"] == mode]
            if expected_repeats is not None and len(group) != int(expected_repeats):
                violations.append(
                    {
                        "mode": mode,
                        "metric": metric,
                        "size": size,
                        "reason": f"repeat_count:{len(group)}!=expected:{expected_repeats}",
                    }
                )
            if not group:
                continue

            vals = [float(t["value"]) for t in group]
            mean = statistics.mean(vals)
            cv_percent = (statistics.stdev(vals) / mean * 100.0) if (len(vals) > 1 and mean != 0) else 0.0
            mode_summary: dict[str, object] = {
                "n": len(vals),
                "mean": round(mean, 4),
                "min": round(min(vals), 4),
                "max": round(max(vals), 4),
                "cv_percent": round(cv_percent, 3),
            }
            all_samples = [float(s) for t in group for s in (t.get("samples") or [])]
            if all_samples:
                mode_summary["sample_count"] = len(all_samples)
                for p in (50, 95, 99):
                    mode_summary[f"p{p}"] = round(percentile(all_samples, p), 4)

            if cv_percent > cv_warn_threshold:
                high_cv_groups.append(
                    {"metric": metric, "payload_size": size, "mode": mode, "cv_percent": round(cv_percent, 3)}
                )

            entry[mode] = mode_summary

        if "physical" in entry and "virtual" in entry:
            phys = entry["physical"]
            virt = entry["virtual"]
            if phys["n"] != virt["n"] and expected_repeats is None:
                violations.append(
                    {"metric": metric, "size": size, "reason": f"unequal_pair_counts:{phys['n']}vs{virt['n']}"}
                )
            ratio = (virt["mean"] / phys["mean"] * 100.0) if phys["mean"] else None
            if ratio is not None:
                entry["vm_to_physical_percent"] = round(ratio, 3)
                entry["delta_percent"] = round(ratio - 100.0, 3)

            if not higher_is_better and "p99" in phys and "p99" in virt and phys["p99"] > 0:
                p99_delta = (virt["p99"] / phys["p99"] - 1.0) * 100.0
                entry["p99_delta_percent"] = round(p99_delta, 3)
                if p99_delta > tail_warn_threshold:
                    tail_regressions.append(
                        {
                            "metric": metric,
                            "payload_size": size,
                            "physical_p99": phys["p99"],
                            "virtual_p99": virt["p99"],
                            "p99_delta_percent": round(p99_delta, 3),
                        }
                    )

            if isinstance(acceptance_threshold, dict):
                if higher_is_better and "min_throughput_ratio_percent" in acceptance_threshold and ratio is not None:
                    min_req = float(acceptance_threshold["min_throughput_ratio_percent"])
                    if ratio < min_req:
                        threshold_failures.append(
                            f"{metric} size={size}: vm/physical={ratio:.2f}% < min {min_req:.2f}%"
                        )
                if not higher_is_better and "max_latency_p99_delta_percent" in acceptance_threshold and "p99_delta_percent" in entry:
                    max_delta = float(acceptance_threshold["max_latency_p99_delta_percent"])
                    if float(entry["p99_delta_percent"]) > max_delta:
                        threshold_failures.append(
                            f"{metric} size={size}: p99_delta={entry['p99_delta_percent']}% > max {max_delta:.2f}%"
                        )
                if not higher_is_better and "max_latency_mean_delta_percent" in acceptance_threshold and "delta_percent" in entry:
                    max_mean_delta = float(acceptance_threshold["max_latency_mean_delta_percent"])
                    if float(entry["delta_percent"]) > max_mean_delta:
                        threshold_failures.append(
                            f"{metric} size={size}: mean_delta={entry['delta_percent']}% > max {max_mean_delta:.2f}%"
                        )
        else:
            violations.append({"metric": metric, "size": size, "reason": "missing_paired_mode"})

        summaries.append(entry)

    if not summaries:
        violations.append({"reason": "no_trials_found"})

    restored_ok, restore_issues = _check_hardware_restore(data.get("hardware_restore"))

    limitations: list[str] = list(known_notes)
    claim_guards: list[str] = []

    if violations or not restored_ok:
        status = "INCOMPLETE"
        claim_guards.append("DO_NOT_CLAIM_VALID_RUN_WHILE_INCOMPLETE")
        if restore_issues:
            limitations.extend(restore_issues)
    else:
        if acceptance_threshold is None:
            limitations.append("No formal acceptance_threshold provided")
            claim_guards.append("DO_NOT_CLAIM_PASS_WITHOUT_ACCEPTANCE_THRESHOLD")
        elif threshold_failures:
            limitations.extend(threshold_failures)
            claim_guards.append("DO_NOT_CLAIM_PASS_WHEN_THRESHOLD_FAILED")

        if error_counter_events:
            limitations.append(f"{len(error_counter_events)} hardware/link error counter increment(s) observed")
            claim_guards.append("DO_NOT_CLAIM_CLEAN_RUN_WITH_COUNTER_ERRORS")
            claim_guards.append("DO_NOT_CLAIM_LOSSLESS_PASSTHROUGH")

        if sum(frequency_warning_trials.values()) > 0:
            limitations.append("CPU frequency drift warning(s) detected during benchmark trials")
            claim_guards.append("DO_NOT_CLAIM_LOSSLESS_PASSTHROUGH")

        if high_cv_groups:
            limitations.append(f"{len(high_cv_groups)} metric group(s) exceeded CV threshold ({cv_warn_threshold}%)")
            claim_guards.append("DO_NOT_CLAIM_STABLE_RESULT_WITH_HIGH_CV")

        if tail_regressions:
            limitations.append(
                f"{len(tail_regressions)} latency group(s) showed P99 tail regression > {tail_warn_threshold}%"
            )
            claim_guards.append("DO_NOT_CLAIM_LOSSLESS_PASSTHROUGH")

        if known_notes and "DO_NOT_CLAIM_LOSSLESS_PASSTHROUGH" not in claim_guards:
            claim_guards.append("DO_NOT_CLAIM_UNQUALIFIED_EQUIVALENCE")

        if (
            acceptance_threshold is not None
            and not threshold_failures
            and not error_counter_events
            and sum(frequency_warning_trials.values()) == 0
            and not high_cv_groups
            and not tail_regressions
            and not known_notes
        ):
            status = "PASS"
        else:
            status = "COMPLETED_WITH_LIMITATIONS"

    return {
        "benchmark_id": data.get("benchmark_id", "unknown"),
        "status": status,
        "trial_count": len(valid_trials),
        "paired_groups": len(summaries),
        "environment_restored": restored_ok,
        "restore_issues": restore_issues,
        "violations": violations,
        "error_counter_events": error_counter_events,
        "frequency_warning_trials": frequency_warning_trials,
        "high_cv_groups": high_cv_groups,
        "tail_regressions": tail_regressions,
        "threshold_failures": threshold_failures,
        "summaries": summaries,
        "limitations": list(dict.fromkeys(limitations)),
        "claim_guards": list(dict.fromkeys(claim_guards)),
    }


def load_and_analyze(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return analyze_run(data)


def format_report(result: dict, fmt: str = "table") -> str:
    if fmt == "json":
        return json.dumps(result, ensure_ascii=False, indent=2)

    lines: list[str] = []
    if fmt == "markdown":
        lines.append(f"### Benchmark Report: `{result['benchmark_id']}` — **{result['status']}**")
        lines.append(
            f"- Trials: {result['trial_count']} | Paired groups: {result['paired_groups']} | "
            f"Restored: {result['environment_restored']} | Error counters: {len(result['error_counter_events'])}"
        )
        lines.append("")
        lines.append("| Metric | Size | Physical Mean | Virtual Mean | VM/Phys % | Tail P99 Delta |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for s in result["summaries"]:
            p_mean = s.get("physical", {}).get("mean", "-")
            v_mean = s.get("virtual", {}).get("mean", "-")
            ratio = f"{s['vm_to_physical_percent']}%" if "vm_to_physical_percent" in s else "-"
            p99d = f"{s['p99_delta_percent']}%" if "p99_delta_percent" in s else "-"
            lines.append(f"| `{s['metric']}` | {s['payload_size']} | {p_mean} {s['unit']} | {v_mean} {s['unit']} | {ratio} | {p99d} |")
    else:
        lines.append(
            f"Benchmark: {result['benchmark_id']} | Status: {result['status']} | "
            f"Restored: {result['environment_restored']} | Error counters: {len(result['error_counter_events'])} | "
            f"Freq warnings: {result['frequency_warning_trials']}"
        )
        lines.append("-" * 92)
        for s in result["summaries"]:
            phys = s.get("physical", {})
            virt = s.get("virtual", {})
            line = (
                f"{s['metric']:<18} size={s['payload_size']:<6} "
                f"phys={phys.get('mean', '-')} {s['unit']} (cv={phys.get('cv_percent', '-')}%)  "
                f"virt={virt.get('mean', '-')} {s['unit']} (cv={virt.get('cv_percent', '-')}%)  "
                f"vm/phys={s.get('vm_to_physical_percent', '-')}%"
            )
            if "p99_delta_percent" in s:
                line += f"  p99_delta={s['p99_delta_percent']}%"
            lines.append(line)

    if result["limitations"]:
        lines.append("")
        lines.append("Limitations:")
        for item in result["limitations"]:
            lines.append(f"  - {item}")
    if result["claim_guards"]:
        lines.append("Claim Guards:")
        for g in result["claim_guards"]:
            lines.append(f"  - {g}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Paired physical-vs-VM performance benchmark analyzer")
    parser.add_argument("--input", required=True, help="Path to benchmark JSON file")
    parser.add_argument("--format", choices=["table", "json", "markdown"], default="table", help="Output format")
    parser.add_argument("--strict-pass", action="store_true", help="Exit with code 2 unless status == PASS")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = load_and_analyze(args.input)
    print(format_report(result, fmt=args.format))
    if args.strict_pass and result["status"] != "PASS":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
