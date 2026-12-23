"""Self-contained interactive HTML visual proof report with realistic UI chrome overlays."""

from __future__ import annotations

import base64
import html
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__
from .overlay import compute_safe_zone
from .probe import resolve_tool


def build_ui_chrome_svg(platform: str, width: int, height: int) -> str:
    """Return realistic translucent platform UI chrome SVG overlay scaled to canvas size."""
    w, h = max(1, int(width)), max(1, int(height))
    if w >= h:
        # Landscape / square player: bottom scrubber bar instead of vertical right-rail
        bar_y = round(h * 0.90)
        bar_h = max(4, round(h * 0.012))
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'style="width:100%;height:100%;display:block" aria-hidden="true">'
            f'<rect x="0" y="{round(h * 0.84)}" width="{w}" height="{round(h * 0.16)}" fill="rgba(0,0,0,0.45)"/>'
            f'<rect x="{round(w * 0.04)}" y="{bar_y}" width="{round(w * 0.92)}" height="{bar_h}" rx="4" fill="rgba(255,255,255,0.35)"/>'
            f'<rect x="{round(w * 0.04)}" y="{bar_y}" width="{round(w * 0.34)}" height="{bar_h}" rx="4" fill="rgba(239,68,68,0.9)"/>'
            f'<circle cx="{round(w * 0.38)}" cy="{bar_y + bar_h / 2:.1f}" r="{bar_h * 1.4:.1f}" fill="#fff"/>'
            f"</svg>"
        )

    rail_x = round(w * 0.90)
    icon_r = round(min(w, h) * 0.032)
    ys = [round(h * f) for f in (0.56, 0.65, 0.74, 0.83)]
    handle_y = round(h * 0.84)
    caption_y = round(h * 0.88)
    top_y = round(h * 0.055)
    label = {"reels": "Reels", "tiktok": "Following  |  For You", "shorts": "Shorts"}.get(platform, platform.title())

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'style="width:100%;height:100%;display:block" aria-hidden="true">'
        f'<defs><linearGradient id="btm" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="rgba(0,0,0,0)"/>'
        f'<stop offset="100%" stop-color="rgba(0,0,0,0.68)"/></linearGradient></defs>'
        f'<rect x="0" y="{round(h * 0.72)}" width="{w}" height="{round(h * 0.28)}" fill="url(#btm)"/>'
        f'<text x="{round(w * 0.06)}" y="{top_y}" font-family="system-ui,sans-serif" '
        f'font-size="{round(w * 0.038)}" font-weight="700" fill="rgba(255,255,255,0.92)">{html.escape(label)}</text>'
        f'<circle cx="{rail_x}" cy="{ys[0]}" r="{icon_r}" fill="rgba(255,255,255,0.82)"/>'
        f'<circle cx="{rail_x}" cy="{ys[1]}" r="{icon_r}" fill="rgba(255,255,255,0.75)"/>'
        f'<circle cx="{rail_x}" cy="{ys[2]}" r="{icon_r}" fill="rgba(255,255,255,0.75)"/>'
        f'<rect x="{rail_x - icon_r}" y="{ys[3] - icon_r}" width="{icon_r * 2}" height="{icon_r * 2}" rx="{round(icon_r * 0.3)}" fill="rgba(255,255,255,0.72)"/>'
        f'<text x="{rail_x}" y="{ys[0] + round(icon_r * 1.75)}" text-anchor="middle" font-family="system-ui,sans-serif" font-size="{round(w * 0.025)}" fill="rgba(255,255,255,0.9)">24.1K</text>'
        f'<text x="{rail_x}" y="{ys[1] + round(icon_r * 1.75)}" text-anchor="middle" font-family="system-ui,sans-serif" font-size="{round(w * 0.025)}" fill="rgba(255,255,255,0.9)">412</text>'
        f'<text x="{rail_x}" y="{ys[2] + round(icon_r * 1.75)}" text-anchor="middle" font-family="system-ui,sans-serif" font-size="{round(w * 0.025)}" fill="rgba(255,255,255,0.9)">Share</text>'
        f'<rect x="{round(w * 0.06)}" y="{handle_y}" width="{round(w * 0.36)}" height="{round(h * 0.018)}" rx="6" fill="rgba(255,255,255,0.82)"/>'
        f'<rect x="{round(w * 0.06)}" y="{caption_y}" width="{round(w * 0.68)}" height="{round(h * 0.014)}" rx="5" fill="rgba(255,255,255,0.58)"/>'
        f'<rect x="{round(w * 0.06)}" y="{caption_y + round(h * 0.024)}" width="{round(w * 0.52)}" height="{round(h * 0.014)}" rx="5" fill="rgba(255,255,255,0.45)"/>'
        f"</svg>"
    )


def extract_keyframes(video_path: Path, duration_s: Optional[float], ffmpeg_bin: Optional[str] = None) -> List[Dict[str, Any]]:
    """Extract 4 representative keyframes (hook, 25%, 50%, 90% CTA) as base64 JPEG data URIs."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe or not video_path.is_file():
        return []

    dur = float(duration_s) if isinstance(duration_s, (int, float)) and duration_s > 0.2 else 1.0
    points = [
        ("Hook (0.2s)", min(0.2, dur * 0.1)),
        ("25%", dur * 0.25),
        ("Mid (50%)", dur * 0.50),
        ("CTA (90%)", max(0.0, dur * 0.90)),
    ]
    frames: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as td:
        for idx, (label, ts) in enumerate(points):
            out_jpg = Path(td) / f"f_{idx}.jpg"
            cmd = [
                exe, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{ts:.3f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "6",
                str(out_jpg),
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=15, check=False)
                if proc.returncode == 0 and out_jpg.is_file() and out_jpg.stat().st_size > 0:
                    b64 = base64.b64encode(out_jpg.read_bytes()).decode("ascii")
                    frames.append({"label": label, "time_s": round(ts, 2), "data_uri": f"data:image/jpeg;base64,{b64}"})
            except (OSError, subprocess.SubprocessError):
                continue
    return frames


def _build_zone_rect_svg(zone: Dict[str, Any], stroke: str, fill_alpha: float) -> str:
    canvas = zone["canvas"]
    box = zone["safe_box_px"]
    w, h = int(canvas["width"]), int(canvas["height"])
    x, y, bw, bh = int(box["x"]), int(box["y"]), int(box["width"]), int(box["height"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" style="width:100%;height:100%;display:block">'
        f'<rect x="0" y="0" width="{w}" height="{y}" fill="rgba(239,68,68,{fill_alpha})"/>'
        f'<rect x="0" y="{y + bh}" width="{w}" height="{h - (y + bh)}" fill="rgba(239,68,68,{fill_alpha})"/>'
        f'<rect x="0" y="{y}" width="{x}" height="{bh}" fill="rgba(245,158,11,{fill_alpha * 0.8})"/>'
        f'<rect x="{x + bw}" y="{y}" width="{w - (x + bw)}" height="{bh}" fill="rgba(245,158,11,{fill_alpha * 0.8})"/>'
        f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="none" stroke="{stroke}" stroke-width="6" stroke-dasharray="18,12"/>'
        f"</svg>"
    )


def _timeline_html(report: Dict[str, Any]) -> str:
    tel = report.get("telemetry") or {}
    dur = float(tel.get("duration_s") or 0.0)
    if dur <= 0:
        return '<div class="muted">Duration unavailable for defect timeline.</div>'

    segments: List[str] = []
    for sp in tel.get("silences") or []:
        s, d = float(sp.get("start_s", 0)), float(sp.get("duration_s", 0))
        left = max(0.0, min(100.0, s / dur * 100))
        width = max(1.5, min(100.0 - left, d / dur * 100))
        segments.append(f'<div class="pin sil" style="left:{left:.2f}%;width:{width:.2f}%" title="Silence {s:.2f}s ({d:.2f}s)"></div>')
    for sp in tel.get("black_intervals") or []:
        s, d = float(sp.get("start_s", 0)), float(sp.get("duration_s", 0))
        left = max(0.0, min(100.0, s / dur * 100))
        width = max(1.5, min(100.0 - left, d / dur * 100))
        segments.append(f'<div class="pin blk" style="left:{left:.2f}%;width:{width:.2f}%" title="Black {s:.2f}s ({d:.2f}s)"></div>')
    for sp in tel.get("freeze_intervals") or []:
        s, d = float(sp.get("start_s", 0)), float(sp.get("duration_s", 0))
        left = max(0.0, min(100.0, s / dur * 100))
        width = max(1.5, min(100.0 - left, max(d, 0.2) / dur * 100))
        segments.append(f'<div class="pin frz" style="left:{left:.2f}%;width:{width:.2f}%" title="Freeze {s:.2f}s ({d:.2f}s)"></div>')

    legend = (
        '<div class="legend">'
        '<span><i class="sw sil"></i>Silence / Dead-air</span>'
        '<span><i class="sw blk"></i>Black frames</span>'
        '<span><i class="sw frz"></i>Frozen span</span>'
        f'<span class="mono">Total {dur:.2f}s</span></div>'
    )
    if not segments:
        return f'<div class="track"><div class="track-ok">No silence, black, or freeze defects detected</div></div>{legend}'
    return f'<div class="track">{"".join(segments)}</div>{legend}'


def render_html_report(report: Dict[str, Any], frames: Optional[List[Dict[str, Any]]] = None) -> str:
    """Render a zero-dependency, self-contained HTML QA proof report."""
    tel = report.get("telemetry") or {}
    platform = str(report.get("platform") or "reels")
    w = int(tel.get("width") or 1080)
    h = int(tel.get("height") or 1920)
    strict_zone = compute_safe_zone(platform, w, h, profile="strict")
    compact_zone = compute_safe_zone(platform, w, h, profile="compact")
    chrome_svg = build_ui_chrome_svg(platform, w, h)
    strict_svg = _build_zone_rect_svg(strict_zone, "#10b981", 0.24)
    compact_svg = _build_zone_rect_svg(compact_zone, "#3b82f6", 0.16)
    verdict = str(report.get("verdict") or "PASS")
    badge_cls = "pass" if verdict == "PASS" else ("warn" if verdict == "PASS_WITH_WARNINGS" else "fail")

    frame_items = frames or [
        {"label": "Safe-Zone Preview (no ffmpeg frames)", "time_s": 0.0, "data_uri": ""}
    ]
    cards_html = []
    for f in frame_items:
        bg = (
            f'<img src="{f["data_uri"]}" alt="{html.escape(str(f["label"]))}" class="frame-img" />'
            if f.get("data_uri")
            else '<div class="frame-placeholder">No keyframe extracted</div>'
        )
        cards_html.append(
            f'<div class="frame-card">'
            f'<div class="frame-stage" style="aspect-ratio:{w}/{h}">{bg}'
            f'<div class="layer layer-strict">{strict_svg}</div>'
            f'<div class="layer layer-compact hidden">{compact_svg}</div>'
            f'<div class="layer layer-chrome">{chrome_svg}</div>'
            f'</div>'
            f'<div class="frame-cap"><span>{html.escape(str(f["label"]))}</span><span class="mono">{float(f["time_s"]):.2f}s</span></div>'
            f'</div>'
        )

    issues_html = []
    for iss in report.get("issues") or []:
        sev = str(iss.get("severity") or "WARN").lower()
        issues_html.append(
            f'<li class="issue {sev}">'
            f'<div class="iss-head"><span class="pill {sev}">{html.escape(str(iss.get("rule_id")))}</span>'
            f'<strong>{html.escape(str(iss.get("message")))}</strong></div>'
            f'<div class="muted">Fix: {html.escape(str(iss.get("fix_hint")))}</div>'
            f'</li>'
        )
    if not issues_html:
        issues_html.append('<li class="issue ok">All checked rules passed with zero errors and zero warnings.</li>')

    fix_cmd = html.escape(str(report.get("suggested_fix_cmd") or ""))
    esc_path = html.escape(str(report.get("path") or ""))
    esc_plat = html.escape(str(report.get("platform_label") or platform))
    timeline = _timeline_html(report)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width,initial-scale=1.0" />
<title>reellint report — {esc_path}</title>
<style>
  :root {{ --bg:#0f172a; --card:#1e293b; --line:#334155; --fg:#f8fafc; --mut:#94a3b8; --ok:#10b981; --warn:#f59e0b; --err:#ef4444; --acc:#3b82f6; }}
  @media (prefers-color-scheme: light) {{
    :root {{ --bg:#f8fafc; --card:#ffffff; --line:#cbd5e1; --fg:#0f172a; --mut:#475569; }}
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:20px; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--fg); line-height:1.45; }}
  .wrap {{ max-width:1100px; margin:0 auto; display:flex; flex-direction:column; gap:16px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px; }}
  header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; }}
  .title {{ font-size:18px; font-weight:700; margin:0; }}
  .mono {{ font-family:ui-monospace,SFMono-Regular,monospace; font-size:12px; }}
  .muted {{ color:var(--mut); font-size:12px; }}
  .badge {{ padding:5px 12px; border-radius:999px; font-weight:700; font-size:12px; }}
  .badge.pass {{ background:rgba(16,185,129,.18); color:var(--ok); border:1px solid var(--ok); }}
  .badge.warn {{ background:rgba(245,158,11,.18); color:var(--warn); border:1px solid var(--warn); }}
  .badge.fail {{ background:rgba(239,68,68,.18); color:var(--err); border:1px solid var(--err); }}
  .controls {{ display:flex; flex-wrap:wrap; gap:14px; font-size:13px; align-items:center; }}
  .controls label {{ display:inline-flex; align-items:center; gap:6px; cursor:pointer; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:14px; }}
  .frame-card {{ display:flex; flex-direction:column; gap:6px; }}
  .frame-stage {{ position:relative; width:100%; background:#020617; border-radius:10px; overflow:hidden; border:1px solid var(--line); }}
  .frame-img {{ width:100%; height:100%; object-fit:cover; display:block; }}
  .frame-placeholder {{ width:100%; height:100%; display:flex; align-items:center; justify-content:center; color:#64748b; font-size:12px; text-align:center; padding:8px; }}
  .layer {{ position:absolute; inset:0; pointer-events:none; }}
  .hidden {{ display:none; }}
  .frame-cap {{ display:flex; justify-content:space-between; font-size:12px; color:var(--mut); }}
  .track {{ position:relative; height:28px; border-radius:8px; background:var(--bg); border:1px solid var(--line); overflow:hidden; }}
  .track-ok {{ height:100%; display:flex; align-items:center; padding-left:10px; font-size:12px; color:var(--ok); }}
  .pin {{ position:absolute; top:0; bottom:0; }}
  .pin.sil, .sw.sil {{ background:rgba(245,158,11,.85); }}
  .pin.blk, .sw.blk {{ background:rgba(239,68,68,.9); }}
  .pin.frz, .sw.frz {{ background:rgba(59,130,246,.85); }}
  .legend {{ display:flex; flex-wrap:wrap; gap:14px; font-size:12px; color:var(--mut); margin-top:8px; }}
  .sw {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:5px; vertical-align:middle; }}
  ul.issues {{ list-style:none; padding:0; margin:0; display:flex; flex-direction:column; gap:8px; }}
  .issue {{ padding:10px 12px; border-radius:8px; background:var(--bg); border:1px solid var(--line); font-size:13px; }}
  .iss-head {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:2px; }}
  .pill {{ font-family:ui-monospace,monospace; font-size:11px; padding:2px 6px; border-radius:4px; font-weight:700; }}
  .pill.error {{ background:rgba(239,68,68,.2); color:var(--err); }}
  .pill.warn {{ background:rgba(245,158,11,.2); color:var(--warn); }}
  .fixbox {{ display:flex; gap:8px; align-items:flex-start; }}
  pre {{ margin:0; padding:12px; background:var(--bg); border:1px solid var(--line); border-radius:8px; overflow-x:auto; font-size:12px; flex:1; }}
  button.copy {{ background:var(--acc); color:#fff; border:none; border-radius:8px; padding:8px 12px; font-weight:600; cursor:pointer; font-size:12px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(120px,1fr)); gap:10px; font-size:12px; }}
  .kpi {{ background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:8px 10px; }}
  .kpi b {{ display:block; font-size:14px; font-family:ui-monospace,monospace; margin-top:2px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <header>
      <div>
        <h1 class="title">reellint v{__version__} — {esc_plat}</h1>
        <div class="mono muted">{esc_path}</div>
      </div>
      <span class="badge {badge_cls}">{html.escape(verdict)} · {report.get("errors", 0)} err · {report.get("warnings", 0)} warn</span>
    </header>
  </div>

  <div class="card kpis">
    <div class="kpi"><span class="muted">Resolution</span><b>{w}x{h}</b></div>
    <div class="kpi"><span class="muted">Codec / PixFmt</span><b>{html.escape(str(tel.get("video_codec") or "—"))} / {html.escape(str(tel.get("pix_fmt") or "—"))}</b></div>
    <div class="kpi"><span class="muted">Color / Range</span><b>{html.escape(str(tel.get("color_transfer") or "—"))} / {html.escape(str(tel.get("color_range") or "—"))}</b></div>
    <div class="kpi"><span class="muted">Faststart (moov)</span><b>{html.escape(str(tel.get("faststart")))}</b></div>
    <div class="kpi"><span class="muted">Loudness</span><b>{html.escape(str(tel.get("integrated_lufs") if tel.get("integrated_lufs") is not None else "—"))} LUFS</b></div>
    <div class="kpi"><span class="muted">True Peak</span><b>{html.escape(str(tel.get("true_peak_db") if tel.get("true_peak_db") is not None else "—"))} dBFS</b></div>
  </div>

  <div class="card">
    <div class="controls" style="margin-bottom:12px">
      <strong>Keyframe UI Proof</strong>
      <label><input type="checkbox" id="tgl-chrome" checked /> Show Platform UI Chrome</label>
      <label><input type="radio" name="prof" value="strict" checked /> Strict Safe Zone</label>
      <label><input type="radio" name="prof" value="compact" /> Compact Safe Zone</label>
    </div>
    <div class="grid">{"".join(cards_html)}</div>
  </div>

  <div class="card">
    <strong style="display:block;margin-bottom:8px;font-size:13px">Defect Timeline</strong>
    {timeline}
  </div>

  <div class="card">
    <strong style="display:block;margin-bottom:8px;font-size:13px">Findings</strong>
    <ul class="issues">{"".join(issues_html)}</ul>
  </div>

  <div class="card">
    <strong style="display:block;margin-bottom:8px;font-size:13px">Suggested Non-Destructive FFmpeg Fix</strong>
    <div class="fixbox">
      <pre id="fix-cmd">{fix_cmd}</pre>
      <button class="copy" id="copy-btn">Copy</button>
    </div>
  </div>
</div>
<script>
  const chrome = document.getElementById("tgl-chrome");
  chrome.addEventListener("change", () => {{
    document.querySelectorAll(".layer-chrome").forEach(el => el.classList.toggle("hidden", !chrome.checked));
  }});
  document.querySelectorAll("input[name='prof']").forEach(r => r.addEventListener("change", () => {{
    const isStrict = r.value === "strict" && r.checked;
    document.querySelectorAll(".layer-strict").forEach(el => el.classList.toggle("hidden", !isStrict));
    document.querySelectorAll(".layer-compact").forEach(el => el.classList.toggle("hidden", isStrict));
  }}));
  document.getElementById("copy-btn").addEventListener("click", async (e) => {{
    const text = document.getElementById("fix-cmd").textContent;
    try {{ await navigator.clipboard.writeText(text); e.target.textContent = "Copied!"; setTimeout(() => e.target.textContent = "Copy", 1500); }}
    catch {{ e.target.textContent = "Select & Copy"; }}
  }});
</script>
</body>
</html>
"""
