"""Deterministic structural completeness checker for Markdown test plans.

Verifies that a test plan / review report includes:
  1. Risk analysis / ambiguities
  2. Positive, boundary, and negative scenario coverage
  3. Async / rollback / cleanup checks
  4. Agent or automation failure-mode risk checks
  5. Automation vs manual verification classification
  6. Explicit open confirmations / anti-hallucination tracking

Exit codes:
  0 = PASS (all 6 required dimensions covered)
  2 = FAIL (missing one or more required dimensions)
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

REQUIRED_CHECKS: list[tuple[str, str, list[str]]] = [
    (
        "risk_analysis",
        "需求风险分析（含模糊点、依赖或高风险模块）",
        [r"风险分析|风险清单|risk\s+analysis", r"模糊点|高风险|依赖"],
    ),
    (
        "scenario_matrix",
        "正向 / 边界 / 异常三类场景区分",
        [r"正向", r"边界", r"异常|负面"],
    ),
    (
        "async_and_recovery",
        "异步终态 / 超时回滚 / 资源清理维度",
        [r"异步|超时|终态", r"回滚|恢复|清理|幂等"],
    ),
    (
        "agent_or_tool_risk",
        "Agent / 工具误判或假绿风险场景",
        [r"agent", r"假通过|假绿|误判|幻觉|重发|僵尸|泄漏"],
    ),
    (
        "automation_split",
        "自动化执行 vs 人工核验标注",
        [r"自动执行|可自动化|自动化可行性", r"人工核验|手工核验|人工确认"],
    ),
    (
        "open_confirmations",
        "【待人工确认】或明确的待确认项边界",
        [r"待人工确认|待确认|open\s+questions|暂无待确认"],
    ),
]


def check_plan_text(text: str) -> dict:
    results: list[dict[str, object]] = []
    missing: list[dict[str, str]] = []

    for check_id, desc, patterns in REQUIRED_CHECKS:
        matched_patterns = [p for p in patterns if re.search(p, text, re.IGNORECASE)]
        ok = len(matched_patterns) == len(patterns)
        results.append(
            {
                "id": check_id,
                "description": desc,
                "passed": ok,
                "matched_count": len(matched_patterns),
                "required_count": len(patterns),
            }
        )
        if not ok:
            missing.append({"id": check_id, "description": desc})

    return {
        "passed": len(missing) == 0,
        "verdict": "PASS" if not missing else "FAIL",
        "score": f"{len(REQUIRED_CHECKS) - len(missing)}/{len(REQUIRED_CHECKS)}",
        "checks": results,
        "missing": missing,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Markdown test plan structural completeness")
    parser.add_argument("path", help="Path to Markdown test plan")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="Output format")
    args = parser.parse_args(argv)

    text = Path(args.path).read_text(encoding="utf-8")
    report = check_plan_text(text)

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Plan Check: {args.path} -> {report['verdict']} ({report['score']})")
        for item in report["checks"]:
            mark = "OK  " if item["passed"] else "MISS"
            print(f"  {mark} | {item['id']:<20} | {item['description']}")

    return 0 if report["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
