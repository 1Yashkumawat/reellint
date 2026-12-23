"""Command-line interface for reellint."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .formatters import format_github_annotations, format_sarif_json
from .mcp_server import serve_stdio
from .overlay import compute_safe_zone, format_report_text, render_safe_zone_svg
from .probe import probe_loudness_loudnorm, probe_media, resolve_tool
from .report import extract_keyframes, render_html_report
from .rules import HDR_TRANSFERS, build_ffmpeg_fix_cmd, evaluate_video
from .specs import PLATFORM_SPECS, SAFE_PROFILES
from .srt import audit_srt

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
PLATFORM_CHOICES = tuple(sorted(PLATFORM_SPECS))
FORMAT_CHOICES = ("text", "json", "github", "sarif")


def _cmd_check(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if not target.is_file():
        print(f"File not found: {target}", file=sys.stderr)
        return 2
    meta = probe_media(target, check_loudness=args.loudness, deep=args.deep)
    report = evaluate_video(meta, platform=args.platform)
    if args.svg_out:
        w = int(meta.get("width") or PLATFORM_SPECS[args.platform].min_width)
        h = int(meta.get("height") or PLATFORM_SPECS[args.platform].min_height)
        zone = compute_safe_zone(args.platform, w, h, profile=args.profile)
        out = Path(args.svg_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_safe_zone_svg(zone), encoding="utf-8")
        report["svg_out"] = str(out)

    if args.html_report:
        dur_val = meta.get("duration_s")
        dur_f = float(dur_val) if isinstance(dur_val, (int, float)) else None
        frames = extract_keyframes(target, duration_s=dur_f)
        html_out = Path(args.html_report)
        html_out.parent.mkdir(parents=True, exist_ok=True)
        html_out.write_text(render_html_report(report, frames=frames), encoding="utf-8")
        report["html_report"] = str(html_out)

    fmt = "json" if args.json else args.format
    if fmt == "json":
        print(json.dumps(report, indent=2))
    elif fmt == "github":
        print(format_github_annotations([report]))
    elif fmt == "sarif":
        print(format_sarif_json([report]))
    else:
        print(format_report_text(report))
    return 1 if report["verdict"] == "FAIL" else 0


def _cmd_batch(args: argparse.Namespace) -> int:
    folder = Path(args.dir)
    if not folder.is_dir():
        print(f"Directory not found: {folder}", file=sys.stderr)
        return 2
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
    reports = [
        evaluate_video(probe_media(p, check_loudness=args.loudness, deep=args.deep), platform=args.platform)
        for p in files
    ]
    failed = sum(1 for r in reports if r["verdict"] == "FAIL")
    payload = {"directory": str(folder), "platform": args.platform, "total": len(reports), "failed": failed, "reports": reports}
    fmt = "json" if args.json else args.format
    if fmt == "json":
        print(json.dumps(payload, indent=2))
    elif fmt == "github":
        print(format_github_annotations(reports))
    elif fmt == "sarif":
        print(format_sarif_json(reports))
    else:
        for r in reports:
            print(format_report_text(r))
            print("")
        print(f"Summary: {len(reports) - failed}/{len(reports)} passed (0 errors).")
    return 1 if failed > 0 else 0


def _cmd_fix(args: argparse.Namespace) -> int:
    src = Path(args.input)
    out = Path(args.out)
    is_hdr = args.hdr
    ln_stats = None
    ffmpeg_bin = resolve_tool("ffmpeg") or "ffmpeg"

    if src.is_file():
        meta = probe_media(src, check_loudness=False)
        if not is_hdr:
            is_hdr = str(meta.get("color_transfer") or "").lower() in HDR_TRANSFERS
        if args.two_pass and not args.no_audio_norm and meta.get("has_audio", True):
            ln_stats = probe_loudness_loudnorm(
                src,
                target_lufs=PLATFORM_SPECS[args.platform].target_lufs,
                target_tp=PLATFORM_SPECS[args.platform].max_true_peak_db,
            )

    try:
        cmd = build_ffmpeg_fix_cmd(
            input_path=str(src),
            output_path=str(out),
            platform=args.platform,
            is_hdr=is_hdr,
            normalize_audio=not args.no_audio_norm,
            target_fps=None if args.keep_fps else args.fps,
            loudnorm_stats=ln_stats,
            ffmpeg_bin=ffmpeg_bin,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print(cmd)
    if not args.apply:
        return 0
    proc = subprocess.run(shlex.split(cmd), check=False)
    if proc.returncode != 0:
        return int(proc.returncode)

    if args.verify:
        print("\n=== Post-fix verification ===")
        verify_meta = probe_media(out, check_loudness=not args.no_audio_norm, deep=False)
        verify_report = evaluate_video(verify_meta, platform=args.platform)
        print(format_report_text(verify_report))
        return 1 if verify_report["verdict"] == "FAIL" else 0
    return 0


def _cmd_audit_srt(args: argparse.Namespace) -> int:
    p = Path(args.srt)
    if not p.is_file():
        print(f"SRT file not found: {p}", file=sys.stderr)
        return 2
    report = audit_srt(p.read_text(encoding="utf-8"), platform=args.platform, max_lines=args.max_lines)
    print(json.dumps(report, indent=2))
    return 1 if report["verdict"] == "FAIL" else 0


def _cmd_safe_zone(args: argparse.Namespace) -> int:
    zone = compute_safe_zone(args.platform, args.width, args.height, profile=args.profile)
    if args.svg_out:
        out = Path(args.svg_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_safe_zone_svg(zone), encoding="utf-8")
        zone["svg_out"] = str(out)
    print(json.dumps(zone, indent=2))
    return 0


def _cmd_mcp(_args: argparse.Namespace) -> int:
    return serve_stdio()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reellint",
        description="ESLint for Reels, TikTok, Shorts & AI video renders (+ zero-dependency MCP server).",
    )
    parser.add_argument("--version", action="version", version=f"reellint {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_chk = sub.add_parser("check", help="Lint one rendered video against platform specs")
    p_chk.add_argument("path")
    p_chk.add_argument("--platform", choices=PLATFORM_CHOICES, default="reels")
    p_chk.add_argument("--profile", choices=SAFE_PROFILES, default="strict")
    p_chk.add_argument("--loudness", action="store_true", help="Measure LUFS & true peak via ffmpeg")
    p_chk.add_argument("--deep", action="store_true", help="Run loudnorm + silence + black + freeze + signalstats probes")
    p_chk.add_argument("--svg-out", default="", help="Write transparent safe-zone SVG overlay")
    p_chk.add_argument("--html-report", default="", help="Write self-contained HTML visual proof report")
    p_chk.add_argument("--format", choices=FORMAT_CHOICES, default="text", help="Output format")
    p_chk.add_argument("--json", action="store_true", help="Shorthand for --format json")
    p_chk.set_defaults(func=_cmd_check)

    p_bat = sub.add_parser("batch", help="Lint every video in a folder (CI exit code)")
    p_bat.add_argument("dir")
    p_bat.add_argument("--platform", choices=PLATFORM_CHOICES, default="reels")
    p_bat.add_argument("--loudness", action="store_true")
    p_bat.add_argument("--deep", action="store_true")
    p_bat.add_argument("--format", choices=FORMAT_CHOICES, default="text", help="Output format")
    p_bat.add_argument("--json", action="store_true", help="Shorthand for --format json")
    p_bat.set_defaults(func=_cmd_batch)

    p_fix = sub.add_parser("fix", help="Print (or apply with --apply) a social-ready ffmpeg transcode command")
    p_fix.add_argument("input")
    p_fix.add_argument("--out", default="fixed.mp4")
    p_fix.add_argument("--platform", choices=PLATFORM_CHOICES, default="reels")
    p_fix.add_argument("--hdr", action="store_true", help="Force HDR -> SDR BT.709 tone-mapping filter")
    p_fix.add_argument("--two-pass", action="store_true", help="Measure audio first for exact 2-pass loudnorm")
    p_fix.add_argument("--verify", action="store_true", help="Re-lint output after --apply to confirm PASS")
    p_fix.add_argument("--fps", type=int, default=30)
    p_fix.add_argument("--keep-fps", action="store_true")
    p_fix.add_argument("--no-audio-norm", action="store_true")
    p_fix.add_argument("--apply", action="store_true", help="Execute ffmpeg command (defaults to dry-run print)")
    p_fix.set_defaults(func=_cmd_fix)

    p_srt = sub.add_parser("audit-srt", help="Lint SRT/WebVTT captions for reading speed (CPS) & overlaps")
    p_srt.add_argument("srt")
    p_srt.add_argument("--platform", choices=PLATFORM_CHOICES, default="reels")
    p_srt.add_argument("--max-lines", type=int, default=2)
    p_srt.set_defaults(func=_cmd_audit_srt)

    p_sz = sub.add_parser("safe-zone", help="Compute platform UI-safe pixel bounds & export SVG overlay")
    p_sz.add_argument("--platform", choices=PLATFORM_CHOICES, default="reels")
    p_sz.add_argument("--profile", choices=SAFE_PROFILES, default="strict")
    p_sz.add_argument("--width", type=int, default=1080)
    p_sz.add_argument("--height", type=int, default=1920)
    p_sz.add_argument("--svg-out", default="")
    p_sz.set_defaults(func=_cmd_safe_zone)

    p_mcp = sub.add_parser("mcp", help="Run zero-dependency JSON-RPC 2.0 stdio MCP server")
    p_mcp.set_defaults(func=_cmd_mcp)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
