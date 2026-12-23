"""Pure-stdlib SRT & WebVTT caption readability linter for Reels/TikTok/Shorts."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Dict, List

from .specs import get_spec

_TS_RE = re.compile(
    r"(?:(\d{2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})[,.](\d{3})"
)
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class CaptionCue:
    index: int
    start_s: float
    end_s: float
    lines: List[str]


def _to_seconds(h: str | None, m: str, s: str, ms: str) -> float:
    return (int(h) if h else 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_captions(text: str) -> List[CaptionCue]:
    """Parse either SRT (.srt) or WebVTT (.vtt) cues using stdlib only."""
    cleaned = text.lstrip("\ufeff").strip()
    is_vtt = cleaned.startswith("WEBVTT")
    blocks = re.split(r"\r?\n\r?\n+", cleaned)
    cues: List[CaptionCue] = []
    for block in blocks:
        raw_lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        if not raw_lines:
            continue
        if is_vtt and (
            raw_lines[0].startswith("WEBVTT")
            or raw_lines[0].startswith("NOTE")
            or raw_lines[0].startswith("STYLE")
            or raw_lines[0].startswith("REGION")
        ):
            continue
        ts_idx = -1
        for idx, line in enumerate(raw_lines[:2]):
            if _TS_RE.search(line):
                ts_idx = idx
                break
        if ts_idx < 0:
            continue
        m = _TS_RE.search(raw_lines[ts_idx])
        assert m is not None
        cue_num = int(raw_lines[0]) if ts_idx == 1 and raw_lines[0].isdigit() else len(cues) + 1
        start_s = _to_seconds(*m.groups()[:4])
        end_s = _to_seconds(*m.groups()[4:])
        text_lines = [_TAG_RE.sub("", ln).strip() for ln in raw_lines[ts_idx + 1 :]]
        text_lines = [ln for ln in text_lines if ln]
        if text_lines:
            cues.append(CaptionCue(index=cue_num, start_s=start_s, end_s=end_s, lines=text_lines))
    return cues


def parse_srt(text: str) -> List[CaptionCue]:
    """Backward-compatible alias for parse_captions."""
    return parse_captions(text)


def audit_srt(
    text: str,
    platform: str = "reels",
    max_lines: int = 2,
    min_dur_s: float = 0.7,
    max_words_vertical: int = 7,
) -> Dict[str, object]:
    """Audit SRT or WebVTT captions for CPS, line length, overlaps, flash cues, and density."""
    spec = get_spec(platform)
    fmt = "vtt" if text.lstrip("\ufeff").strip().startswith("WEBVTT") else "srt"
    cues = parse_captions(text)
    issues: List[Dict[str, object]] = []
    peak_cps = 0.0
    is_vertical = spec.aspect_ratio[1] > spec.aspect_ratio[0]

    for i, cue in enumerate(cues):
        dur = round(cue.end_s - cue.start_s, 3)
        joined = " ".join(cue.lines)
        chars = len(joined)
        words = len(joined.split())
        cps = round(chars / dur, 1) if dur > 0 else 999.0
        peak_cps = max(peak_cps, cps)

        if dur <= 0:
            issues.append({"rule_id": "CS001", "severity": "ERROR", "cue": cue.index, "message": "Non-positive cue duration."})
            continue
        if dur < min_dur_s:
            issues.append({"rule_id": "CS002", "severity": "WARN", "cue": cue.index, "message": f"Flash caption ({dur:.2f}s < {min_dur_s:.1f}s)."})
        if cps > spec.max_cps:
            issues.append({"rule_id": "CS003", "severity": "WARN", "cue": cue.index, "message": f"Too fast ({cps:.1f} CPS > {spec.max_cps:.0f} CPS limit)."})
        if len(cue.lines) > max_lines:
            issues.append({"rule_id": "CS004", "severity": "WARN", "cue": cue.index, "message": f"{len(cue.lines)} lines exceeds max {max_lines} lines."})
        for ln in cue.lines:
            if len(ln) > spec.max_line_chars:
                issues.append({"rule_id": "CS005", "severity": "WARN", "cue": cue.index, "message": f"Line length {len(ln)} exceeds {spec.max_line_chars} chars."})
        if i > 0 and cue.start_s < cues[i - 1].end_s:
            issues.append({"rule_id": "CS006", "severity": "ERROR", "cue": cue.index, "message": f"Overlaps previous cue #{cues[i - 1].index}."})
        if is_vertical and words > max_words_vertical:
            issues.append({"rule_id": "CS007", "severity": "WARN", "cue": cue.index, "message": f"{words} words in one vertical cue (> {max_words_vertical} recommended for mobile retention)."})

    errors = sum(1 for x in issues if x["severity"] == "ERROR")
    warnings = sum(1 for x in issues if x["severity"] == "WARN")
    return {
        "format": fmt,
        "platform": spec.key,
        "cue_count": len(cues),
        "peak_cps": peak_cps,
        "verdict": "FAIL" if errors > 0 else ("PASS_WITH_WARNINGS" if warnings > 0 else "PASS"),
        "errors": errors,
        "warnings": warnings,
        "issues": issues,
        "cues": [asdict(c) for c in cues[:5]],
    }
