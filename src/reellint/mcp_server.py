"""Zero-dependency JSON-RPC 2.0 stdio MCP server for Claude Code, Codex, and Cursor."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, TextIO

from . import __version__
from .overlay import compute_safe_zone
from .probe import probe_loudness_loudnorm, probe_media
from .report import extract_keyframes, render_html_report
from .rules import HDR_TRANSFERS, build_ffmpeg_fix_cmd, evaluate_video
from .specs import PLATFORM_SPECS, SAFE_PROFILES
from .srt import audit_srt

SUPPORTED_PROTOCOL_VERSION = "2024-11-05"
PLATFORM_ENUM = ["reels", "tiktok", "shorts", "linkedin", "square", "youtube"]

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "check_video",
        "description": "Lint a rendered video against Reels, TikTok, Shorts, LinkedIn, Square, or YouTube specs (codec, HDR, range, VFR, faststart, LUFS, true peak, silence/black/freeze).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the video file."},
                "platform": {"type": "string", "enum": PLATFORM_ENUM, "default": "reels"},
                "check_loudness": {"type": "boolean", "default": False},
                "deep": {"type": "boolean", "default": False},
            },
            "required": ["path"],
        },
    },
    {
        "name": "suggest_fix",
        "description": "Generate a non-destructive BT.709 limited-range yuv420p +faststart + LUFS-normalized ffmpeg fix command.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string", "default": "fixed.mp4"},
                "platform": {"type": "string", "enum": PLATFORM_ENUM, "default": "reels"},
                "is_hdr": {"type": "boolean", "default": False},
                "two_pass": {"type": "boolean", "default": False},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "proof_report",
        "description": "Generate a self-contained HTML visual proof report with keyframes, realistic platform UI chrome overlays, strict/compact safe zones, and defect timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the video file."},
                "output_html": {"type": "string", "description": "Destination path for the HTML proof report."},
                "platform": {"type": "string", "enum": PLATFORM_ENUM, "default": "reels"},
                "deep": {"type": "boolean", "default": True},
            },
            "required": ["path", "output_html"],
        },
    },
    {
        "name": "audit_srt",
        "description": "Lint SRT or WebVTT captions for reading speed (CPS), line length, overlaps, flash cues, and vertical word density.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to .srt or .vtt file."},
                "platform": {"type": "string", "enum": PLATFORM_ENUM, "default": "reels"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "get_safe_zone",
        "description": "Compute exact UI-safe pixel bounding box for text/logos on social video canvases (strict or compact profile).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": PLATFORM_ENUM, "default": "reels"},
                "profile": {"type": "string", "enum": list(SAFE_PROFILES), "default": "strict"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1920},
            },
        },
    },
    {
        "name": "list_platforms",
        "description": "List all supported platform delivery specs, loudness ceilings, and strict/compact safe-zone margins.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

MCP_PROMPTS: List[Dict[str, Any]] = [
    {
        "name": "qa_rendered_video",
        "description": "Inspect a freshly rendered vertical video, generate an HTML UI-chrome proof, and propose the exact non-destructive fix if any rule fails.",
        "arguments": [
            {"name": "path", "description": "Path to rendered video", "required": True},
            {"name": "platform", "description": "Target platform (reels/tiktok/shorts)", "required": False},
        ],
    }
]


def _call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "list_platforms":
        return {
            "platforms": [
                {
                    "key": spec.key,
                    "label": spec.label,
                    "aspect_ratio": f"{spec.aspect_ratio[0]}:{spec.aspect_ratio[1]}",
                    "min_resolution": f"{spec.min_width}x{spec.min_height}",
                    "max_duration_s": spec.max_duration_s,
                    "target_lufs": spec.target_lufs,
                    "max_true_peak_db": spec.max_true_peak_db,
                    "max_cps": spec.max_cps,
                    "strict_margins": vars(spec.strict_margins),
                    "compact_margins": vars(spec.compact_margins),
                }
                for spec in PLATFORM_SPECS.values()
            ]
        }
    if name == "check_video":
        path = Path(str(arguments["path"]))
        if not path.is_file():
            raise ValueError(f"Video file not found: {path}")
        meta = probe_media(
            path,
            check_loudness=bool(arguments.get("check_loudness", False)),
            deep=bool(arguments.get("deep", False)),
        )
        return evaluate_video(meta, platform=str(arguments.get("platform", "reels")))
    if name == "suggest_fix":
        in_path = str(arguments["input_path"])
        out_path = str(arguments.get("output_path", "fixed.mp4"))
        platform = str(arguments.get("platform", "reels"))
        is_hdr = bool(arguments.get("is_hdr", False))
        ln_stats = None
        src = Path(in_path)
        if src.is_file():
            meta = probe_media(src, check_loudness=False)
            if not is_hdr:
                is_hdr = str(meta.get("color_transfer") or "").lower() in HDR_TRANSFERS
            if bool(arguments.get("two_pass", False)) and meta.get("has_audio", True):
                spec = PLATFORM_SPECS[platform]
                ln_stats = probe_loudness_loudnorm(src, target_lufs=spec.target_lufs, target_tp=spec.max_true_peak_db)
        return {
            "command": build_ffmpeg_fix_cmd(
                input_path=in_path,
                output_path=out_path,
                platform=platform,
                is_hdr=is_hdr,
                loudnorm_stats=ln_stats,
            )
        }
    if name == "proof_report":
        src = Path(str(arguments["path"]))
        out_html = Path(str(arguments["output_html"]))
        if not src.is_file():
            raise ValueError(f"Video file not found: {src}")
        platform = str(arguments.get("platform", "reels"))
        meta = probe_media(src, check_loudness=True, deep=bool(arguments.get("deep", True)))
        report = evaluate_video(meta, platform=platform)
        dur_val = meta.get("duration_s")
        dur_f = float(dur_val) if isinstance(dur_val, (int, float)) else None
        frames = extract_keyframes(src, duration_s=dur_f)
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_html_report(report, frames=frames), encoding="utf-8")
        return {
            "output_html": str(out_html),
            "verdict": report["verdict"],
            "errors": report["errors"],
            "warnings": report["warnings"],
            "keyframes_embedded": len(frames),
        }
    if name == "audit_srt":
        path = Path(str(arguments["path"]))
        if not path.is_file():
            raise ValueError(f"Caption file not found: {path}")
        return audit_srt(path.read_text(encoding="utf-8"), platform=str(arguments.get("platform", "reels")))
    if name == "get_safe_zone":
        return compute_safe_zone(
            platform=str(arguments.get("platform", "reels")),
            width=int(arguments.get("width", 1080)),
            height=int(arguments.get("height", 1920)),
            profile=str(arguments.get("profile", "strict")),
        )
    raise ValueError(f"Unknown tool: {name}")


def handle_rpc_message(
    msg: Any,
    tool_runner: Callable[[str, Dict[str, Any]], Dict[str, Any]] = _call_tool,
) -> Optional[Dict[str, Any]]:
    """Handle one JSON-RPC 2.0 MCP message; returns None for notifications."""
    if not isinstance(msg, dict) or not isinstance(msg.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}

    method = msg["method"]
    msg_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    # Notifications (no id) require no response
    if msg_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": SUPPORTED_PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "prompts": {}},
                "serverInfo": {"name": "reellint", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": MCP_TOOLS}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": MCP_PROMPTS}}
    if method == "prompts/get":
        p_name = str(params.get("name") or "")
        p_args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if p_name == "qa_rendered_video":
            vid = str(p_args.get("path") or "<video.mp4>")
            plat = str(p_args.get("platform") or "reels")
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": (
                                    f"Run reellint check_video (deep=true) and proof_report on {vid} "
                                    f"for platform {plat}. If any error or warning appears, call suggest_fix "
                                    f"(two_pass=true) and present the exact non-destructive ffmpeg command."
                                ),
                            },
                        }
                    ]
                },
            }
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": f"Unknown prompt: {p_name}"}}
    if method == "tools/call":
        name = str(params.get("name") or "")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            result = tool_runner(name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(stdin: Optional[TextIO] = None, stdout: Optional[TextIO] = None) -> int:
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            out_stream.write(json.dumps(err) + "\n")
            out_stream.flush()
            continue
        reply = handle_rpc_message(msg)
        if reply is not None:
            out_stream.write(json.dumps(reply) + "\n")
            out_stream.flush()
    return 0
