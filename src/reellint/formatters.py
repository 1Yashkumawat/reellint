"""Output formatters for CI/CD integration: GitHub Actions annotations & SARIF v2.1.0."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from . import __version__


def format_github_annotations(reports: List[Dict[str, Any]]) -> str:
    """Emit native GitHub Actions workflow command annotations."""
    lines: List[str] = []
    for report in reports:
        path = str(report.get("path") or "").replace(",", "%2C")
        platform = str(report.get("platform") or "")
        issues = report.get("issues") or []
        if not issues:
            lines.append(f"::notice file={path},title=reellint ({platform})::PASS - 0 errors, 0 warnings")
            continue
        for issue in issues:
            sev = "error" if issue.get("severity") == "ERROR" else "warning"
            rule_id = str(issue.get("rule_id") or "RL000")
            msg = f"{issue.get('message', '')} Fix: {issue.get('fix_hint', '')}".replace("\n", " ")
            lines.append(f"::{sev} file={path},title=reellint {rule_id} ({platform})::{msg}")
    return "\n".join(lines)


def build_sarif(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build a SARIF v2.1.0 object compatible with GitHub Code Scanning."""
    rules_map: Dict[str, Dict[str, Any]] = {}
    results: List[Dict[str, Any]] = []

    for report in reports:
        uri = str(report.get("path") or "video.mp4")
        for issue in report.get("issues") or []:
            rule_id = str(issue.get("rule_id") or "RL000")
            level = "error" if issue.get("severity") == "ERROR" else "warning"
            if rule_id not in rules_map:
                rules_map[rule_id] = {
                    "id": rule_id,
                    "shortDescription": {"text": f"reellint rule {rule_id}"},
                    "help": {"text": str(issue.get("fix_hint") or "")},
                    "defaultConfiguration": {"level": level},
                }
            results.append(
                {
                    "ruleId": rule_id,
                    "level": level,
                    "message": {"text": f"{issue.get('message', '')} Fix: {issue.get('fix_hint', '')}"},
                    "locations": [{"physicalLocation": {"artifactLocation": {"uri": uri}}}],
                }
            )

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "reellint",
                        "version": __version__,
                        "informationUri": "https://github.com/1Yashkumawat/reellint",
                        "rules": list(rules_map.values()),
                    }
                },
                "results": results,
            }
        ],
    }


def format_sarif_json(reports: List[Dict[str, Any]]) -> str:
    return json.dumps(build_sarif(reports), indent=2)
