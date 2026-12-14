"""Generate a self-contained HTML defect report with strict Partial/Unknown safeguards."""

import html


def determine_verdict(finding: dict) -> str:
    """Refuse to classify a finding as PASS when terminal state or observations are incomplete."""
    raw = str(finding.get("verdict", "")).strip().upper()
    if not finding.get("terminal_state") or not finding.get("observations"):
        return "UNKNOWN" if raw in ("", "UNKNOWN") else "PARTIAL"
    if raw in ("PASS", "FAIL", "PARTIAL", "UNKNOWN"):
        return raw
    return "PARTIAL"


def render_html_report(findings: list[dict]) -> str:
    """Render an XSS-escaped single-file HTML report from structured test findings."""
    rows = []
    for item in findings:
        verdict = determine_verdict(item)
        obs = ", ".join(str(x) for x in item.get("observations", [])) or "(missing)"
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(item.get('case_id', '')))}</td>"
            f"<td>{html.escape(verdict)}</td>"
            f"<td>{html.escape(str(item.get('expected', '')))}</td>"
            f"<td>{html.escape(str(item.get('actual', '')))}</td>"
            f"<td>{html.escape(str(item.get('terminal_state', '(missing)')))}</td>"
            f"<td>{html.escape(obs)}</td>"
            "</tr>"
        )
    return (
        "<!doctype html>\n<html lang='en'><head><meta charset='utf-8'>"
        "<title>SDET Visual Defect Report</title>"
        "<style>body{font-family:sans-serif;margin:24px}table{border-collapse:collapse;width:100%}"
        "th,td{border:1px solid #ccc;padding:8px;text-align:left}th{background:#f3f5f8}</style>"
        "</head><body><h1>SDET Visual Defect Report</h1>"
        "<table><thead><tr><th>Case</th><th>Verdict</th><th>Expected</th>"
        "<th>Actual</th><th>Terminal State</th><th>Observations</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></body></html>\n"
    )
