"""Video lint rule engine & exact 1-line / 2-pass ffmpeg fix command generator."""

from __future__ import annotations

import math
import shlex
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from .specs import PlatformSpec, get_spec


HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
HDR_PRIMARIES = {"bt2020"}
ALLOWED_VIDEO_CODECS = {"h264", "hevc"}
ALLOWED_PIX_FMTS = {"yuv420p"}
ALLOWED_AUDIO_CODECS = {"aac"}


@dataclass(frozen=True)
class LintIssue:
    rule_id: str
    severity: str  # ERROR | WARN
    message: str
    fix_hint: str


def evaluate_video(meta: Dict[str, object], platform: str = "reels") -> Dict[str, object]:
    """Lint normalized video metadata against platform delivery standards."""
    spec: PlatformSpec = get_spec(platform)
    issues: List[LintIssue] = []

    if meta.get("has_video") is False:
        issues.append(LintIssue("RL001", "ERROR", "No video stream detected.", "Ensure input contains a video track."))
        return _finalize_report(meta, spec, issues)

    # Dimensions & aspect ratio
    width = meta.get("width")
    height = meta.get("height")
    if isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0:
        target_ar = spec.aspect_ratio[0] / spec.aspect_ratio[1]
        actual_ar = width / height
        if abs(actual_ar - target_ar) > 0.03:
            issues.append(
                LintIssue(
                    "RL101",
                    "ERROR",
                    f"Aspect ratio {width}x{height} ({actual_ar:.2f}) does not match {spec.aspect_ratio[0]}:{spec.aspect_ratio[1]} ({target_ar:.2f}).",
                    f"Scale/crop to {spec.min_width}x{spec.min_height}.",
                )
            )
        if width < spec.min_width or height < spec.min_height:
            issues.append(
                LintIssue(
                    "RL102",
                    "WARN",
                    f"Resolution {width}x{height} is below recommended {spec.min_width}x{spec.min_height}.",
                    f"Export at {spec.min_width}x{spec.min_height} for crisp mobile playback.",
                )
            )

    sar = str(meta.get("sar") or "")
    if sar and sar not in ("1:1", "N/A", "0:1"):
        issues.append(
            LintIssue("RL103", "ERROR", f"Non-square pixel aspect ratio (SAR {sar}).", "Apply setsar=1 during encode.")
        )

    # Codec & pixel format compatibility
    vcodec = str(meta.get("video_codec") or "").lower()
    if vcodec and vcodec not in ALLOWED_VIDEO_CODECS:
        issues.append(
            LintIssue("RL201", "ERROR", f"Video codec '{vcodec}' risks failed/slow platform ingestion.", "Encode H.264 (libx264).")
        )
    pix_fmt = str(meta.get("pix_fmt") or "").lower()
    if pix_fmt and pix_fmt not in ALLOWED_PIX_FMTS:
        sev = "ERROR" if pix_fmt in ("yuv444p", "rgb24", "gbrp", "yuva420p") else "WARN"
        issues.append(
            LintIssue(
                "RL202",
                sev,
                f"Pixel format '{pix_fmt}' may break iOS/Instagram/browser playback or shift color.",
                "Use -pix_fmt yuv420p.",
            )
        )

    # VFR detection
    r_fps = meta.get("r_fps")
    avg_fps = meta.get("avg_fps")
    if isinstance(r_fps, (int, float)) and isinstance(avg_fps, (int, float)):
        if abs(r_fps - avg_fps) > 0.25:
            issues.append(
                LintIssue(
                    "RL203",
                    "ERROR",
                    f"Variable frame rate detected (r_fps={r_fps}, avg_fps={avg_fps}); causes audio drift.",
                    "Convert to constant frame rate (-fps_mode cfr -r 30).",
                )
            )

    # HDR / Color space / Full-range gamma shift traps
    transfer = str(meta.get("color_transfer") or "").lower()
    primaries = str(meta.get("color_primaries") or "").lower()
    if transfer in HDR_TRANSFERS or primaries in HDR_PRIMARIES:
        issues.append(
            LintIssue(
                "RL301",
                "ERROR",
                f"HDR color metadata detected (transfer={transfer or '?'}, primaries={primaries or '?'}). Uploads often look washed out.",
                "Tone-map to SDR BT.709 limited range before posting.",
            )
        )
    color_range = str(meta.get("color_range") or "").lower()
    if color_range == "pc":
        issues.append(
            LintIssue(
                "RL302",
                "WARN",
                "Full-range color ('pc') detected; many social apps crush shadows expecting limited ('tv') range.",
                "Add -color_range tv with BT.709 tags.",
            )
        )

    # Luma range spill via signalstats
    sig = meta.get("signalstats")
    if isinstance(sig, dict):
        ymin = float(sig.get("ymin_min", 16.0))
        ymax = float(sig.get("ymax_max", 235.0))
        if color_range in ("tv", "") and (ymin < 10.0 or ymax > 245.0):
            issues.append(
                LintIssue(
                    "RL303",
                    "WARN",
                    f"Luma range spill detected (YMIN={ymin:.0f}, YMAX={ymax:.0f}); shadows/highlights may clip on mobile.",
                    "Normalize levels into limited BT.709 range (16-235).",
                )
            )

    # Faststart (moov atom before mdat)
    if meta.get("faststart") is False:
        issues.append(
            LintIssue(
                "RL401",
                "WARN",
                "MP4 moov atom appears after mdat (missing +faststart); slows streaming & upload checks.",
                "Remux with -movflags +faststart.",
            )
        )

    # Duration & file size
    duration = meta.get("duration_s")
    if isinstance(duration, (int, float)) and duration > spec.max_duration_s:
        issues.append(
            LintIssue(
                "RL402",
                "ERROR",
                f"Duration {duration:.1f}s exceeds {spec.label} limit ({spec.max_duration_s:.0f}s).",
                "Trim or split into shorter parts.",
            )
        )
    size_bytes = meta.get("file_size_bytes")
    if isinstance(size_bytes, int):
        mb = size_bytes / (1024.0 * 1024.0)
        if mb > spec.max_file_mb:
            issues.append(
                LintIssue(
                    "RL403",
                    "ERROR",
                    f"File size {mb:.1f} MB exceeds {spec.label} limit ({spec.max_file_mb:.0f} MB).",
                    "Re-encode with CRF 20-23.",
                )
            )

    # Audio checks
    if meta.get("has_audio") is True:
        acodec = str(meta.get("audio_codec") or "").lower()
        if acodec and acodec not in ALLOWED_AUDIO_CODECS:
            issues.append(
                LintIssue("RL501", "WARN", f"Audio codec '{acodec}'; AAC is safest across social apps.", "Encode -c:a aac -b:a 192k.")
            )
        sr = meta.get("audio_sample_rate")
        if isinstance(sr, int) and sr not in (44100, 48000):
            issues.append(
                LintIssue("RL502", "WARN", f"Audio sample rate {sr} Hz; 48000 Hz is broadcast standard.", "Resample with -ar 48000.")
            )
        lufs = meta.get("integrated_lufs")
        if isinstance(lufs, (int, float)) and math.isfinite(lufs):
            if abs(lufs - spec.target_lufs) > spec.lufs_tolerance:
                issues.append(
                    LintIssue(
                        "RL503",
                        "WARN",
                        f"Audio loudness {lufs:.1f} LUFS misses {spec.label} target ({spec.target_lufs:.1f} +/- {spec.lufs_tolerance:.1f} LUFS).",
                        f"Run 2-pass loudnorm=I={spec.target_lufs:.0f}:TP={spec.max_true_peak_db:.0f}:LRA=11.",
                    )
                )
        tp = meta.get("true_peak_db")
        if isinstance(tp, (int, float)) and math.isfinite(tp) and tp > spec.max_true_peak_db:
            issues.append(
                LintIssue(
                    "RL504",
                    "ERROR",
                    f"True peak {tp:.1f} dBFS exceeds ceiling ({spec.max_true_peak_db:.1f} dBFS) and risks clipping.",
                    f"Limit peak to {spec.max_true_peak_db:.1f} dBTP via 2-pass loudnorm.",
                )
            )

    # Retention & render-defect checks (deep probes)
    silences = meta.get("silences")
    if isinstance(silences, list):
        for span in silences:
            if isinstance(span, dict) and float(span.get("start_s", 99.0)) <= 0.15 and float(span.get("duration_s", 0.0)) >= 0.50:
                issues.append(
                    LintIssue(
                        "RL505",
                        "WARN",
                        f"Hook dead-air detected: {float(span['duration_s']):.2f}s of leading silence hurts 3s retention.",
                        "Trim leading silence so voice/music hits within 0.2s.",
                    )
                )
                break

    blacks = meta.get("black_intervals")
    if isinstance(blacks, list) and blacks:
        first = blacks[0]
        issues.append(
            LintIssue(
                "RL601",
                "WARN",
                f"Detected {len(blacks)} black segment(s) (first at {float(first.get('start_s', 0.0)):.2f}s for {float(first.get('duration_s', 0.0)):.2f}s).",
                "Check transition seams and timeline tail for blank frames.",
            )
        )

    freezes = meta.get("freeze_intervals")
    if isinstance(freezes, list) and freezes:
        first = freezes[0]
        issues.append(
            LintIssue(
                "RL602",
                "WARN",
                f"Detected {len(freezes)} frozen video span(s) (first at {float(first.get('start_s', 0.0)):.2f}s for {float(first.get('duration_s', 0.0)):.2f}s).",
                "Inspect render for stuck frames or long static holds.",
            )
        )

    return _finalize_report(meta, spec, issues)


def _finalize_report(meta: Dict[str, object], spec: PlatformSpec, issues: List[LintIssue]) -> Dict[str, object]:
    error_count = sum(1 for i in issues if i.severity == "ERROR")
    warn_count = sum(1 for i in issues if i.severity == "WARN")
    ln_stats = meta.get("loudnorm_stats")
    return {
        "path": str(meta.get("path") or ""),
        "platform": spec.key,
        "platform_label": spec.label,
        "verdict": "FAIL" if error_count > 0 else ("PASS_WITH_WARNINGS" if warn_count > 0 else "PASS"),
        "errors": error_count,
        "warnings": warn_count,
        "issues": [asdict(i) for i in issues],
        "telemetry": {
            "width": meta.get("width"),
            "height": meta.get("height"),
            "video_codec": meta.get("video_codec"),
            "pix_fmt": meta.get("pix_fmt"),
            "avg_fps": meta.get("avg_fps"),
            "color_transfer": meta.get("color_transfer"),
            "color_range": meta.get("color_range"),
            "faststart": meta.get("faststart"),
            "duration_s": meta.get("duration_s"),
            "audio_codec": meta.get("audio_codec"),
            "integrated_lufs": meta.get("integrated_lufs"),
            "true_peak_db": meta.get("true_peak_db"),
            "signalstats": meta.get("signalstats"),
            "silences": meta.get("silences"),
            "black_intervals": meta.get("black_intervals"),
            "freeze_intervals": meta.get("freeze_intervals"),
        },
        "suggested_fix_cmd": build_ffmpeg_fix_cmd(
            str(meta.get("path") or "input.mp4"),
            "fixed.mp4",
            platform=spec.key,
            is_hdr=str(meta.get("color_transfer") or "").lower() in HDR_TRANSFERS,
            normalize_audio=bool(meta.get("has_audio", True)),
            target_fps=30,
            loudnorm_stats=ln_stats if isinstance(ln_stats, dict) else None,
        ),
    }


def build_ffmpeg_fix_cmd(
    input_path: str,
    output_path: str,
    platform: str = "reels",
    is_hdr: bool = False,
    normalize_audio: bool = True,
    target_fps: Optional[int] = 30,
    loudnorm_stats: Optional[Dict[str, float]] = None,
    ffmpeg_bin: str = "ffmpeg",
) -> str:
    """Build a safe, non-destructive BT.709 limited-range yuv420p +faststart ffmpeg command."""
    if Path(input_path).resolve() == Path(output_path).resolve():
        raise ValueError("Refusing to overwrite input file in place; choose a different output path.")

    spec = get_spec(platform)
    vf_parts: List[str] = []
    if is_hdr:
        vf_parts.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv")
    vf_parts.append(
        f"scale={spec.min_width}:{spec.min_height}:force_original_aspect_ratio=increase,"
        f"crop={spec.min_width}:{spec.min_height},setsar=1,"
        f"setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
    )
    parts: List[str] = [
        ffmpeg_bin,
        "-y",
        "-i",
        input_path,
        "-vf",
        ",".join(vf_parts),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-x264-params",
        "colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-color_range",
        "tv",
    ]
    if target_fps:
        parts.extend(["-fps_mode", "cfr", "-r", str(target_fps)])
    if normalize_audio:
        base_ln = f"loudnorm=I={spec.target_lufs:.0f}:TP={spec.max_true_peak_db:.0f}:LRA=11"
        if loudnorm_stats and all(
            math.isfinite(float(loudnorm_stats[k]))
            for k in ("measured_I", "measured_TP", "measured_LRA", "measured_thresh", "offset")
        ):
            af = (
                f"{base_ln}"
                f":measured_I={loudnorm_stats['measured_I']:.2f}"
                f":measured_TP={loudnorm_stats['measured_TP']:.2f}"
                f":measured_LRA={loudnorm_stats['measured_LRA']:.2f}"
                f":measured_thresh={loudnorm_stats['measured_thresh']:.2f}"
                f":offset={loudnorm_stats['offset']:.2f}"
                f":linear=true"
            )
        else:
            af = base_ln
        parts.extend(["-af", af, "-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
    parts.extend(["-movflags", "+faststart", output_path])
    return shlex.join(parts)
