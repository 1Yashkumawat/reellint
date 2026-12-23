"""Safe-zone overlay SVG generator and clean terminal report formatter."""

from __future__ import annotations

from typing import Dict

from .specs import get_margins, get_spec


def compute_safe_zone(platform: str, width: int, height: int, profile: str = "strict") -> Dict[str, object]:
    spec = get_spec(platform)
    margins = get_margins(platform, profile=profile)
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive integers")
    top_px = round(height * margins.top_pct)
    bottom_px = round(height * margins.bottom_pct)
    left_px = round(width * margins.left_pct)
    right_px = round(width * margins.right_pct)
    return {
        "platform": spec.key,
        "platform_label": spec.label,
        "profile": profile,
        "canvas": {"width": width, "height": height},
        "margins_px": {"top": top_px, "bottom": bottom_px, "left": left_px, "right": right_px},
        "safe_box_px": {"x": left_px, "y": top_px, "width": width - left_px - right_px, "height": height - top_px - bottom_px},
    }


def render_safe_zone_svg(zone: Dict[str, object]) -> str:
    canvas = zone["canvas"]  # type: ignore[assignment]
    box = zone["safe_box_px"]  # type: ignore[assignment]
    w, h = int(canvas["width"]), int(canvas["height"])  # type: ignore[index]
    x, y, bw, bh = int(box["x"]), int(box["y"]), int(box["width"]), int(box["height"])  # type: ignore[index]
    profile = str(zone.get("profile") or "strict").upper()
    label = f"{str(zone['platform']).upper()} {profile} {bw}x{bh}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<rect x="0" y="0" width="{w}" height="{y}" fill="rgba(239,68,68,0.25)"/>'
        f'<rect x="0" y="{y + bh}" width="{w}" height="{h - (y + bh)}" fill="rgba(239,68,68,0.25)"/>'
        f'<rect x="0" y="{y}" width="{x}" height="{bh}" fill="rgba(245,158,11,0.20)"/>'
        f'<rect x="{x + bw}" y="{y}" width="{w - (x + bw)}" height="{bh}" fill="rgba(245,158,11,0.20)"/>'
        f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="none" stroke="#10b981" stroke-width="4" stroke-dasharray="14,10"/>'
        f'<text x="{x + 20}" y="{y + 44}" font-family="ui-monospace, monospace" font-size="28" fill="#10b981">{label}</text>'
        f"</svg>\n"
    )


def format_report_text(report: Dict[str, object]) -> str:
    verdict = str(report["verdict"])
    badge = "PASS" if verdict == "PASS" else ("WARN" if verdict == "PASS_WITH_WARNINGS" else "FAIL")
    lines = [
        f"[{badge}] {report['path']}  ({report['platform_label']})",
        f"       {report['errors']} error(s), {report['warnings']} warning(s)",
    ]
    issues = report.get("issues") or []
    for issue in issues:  # type: ignore[union-attr]
        lines.append(f"  - [{issue['severity']}] {issue['rule_id']}: {issue['message']}")
        lines.append(f"      fix: {issue['fix_hint']}")
    if issues:
        lines.append("")
        lines.append(f"Suggested fix:\n  {report['suggested_fix_cmd']}")
    return "\n".join(lines)
