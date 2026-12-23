"""Pure-stdlib MP4 faststart (moov atom) inspector + optional FFmpeg/FFprobe deep probes."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple


_LUFS_RE = re.compile(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS")
_TP_RE = re.compile(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS")
_LOUDNORM_JSON_RE = re.compile(r"\{\s*\"input_i\"[\s\S]*?\}")
_SILENCE_START_RE = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")
_BLACK_RE = re.compile(r"black_start:(-?\d+(?:\.\d+)?)\s+black_end:(-?\d+(?:\.\d+)?)\s+black_duration:(-?\d+(?:\.\d+)?)")
_FREEZE_START_RE = re.compile(r"freeze_start:\s*(-?\d+(?:\.\d+)?)")
_FREEZE_DUR_RE = re.compile(r"freeze_duration:\s*(-?\d+(?:\.\d+)?)")
_YMIN_RE = re.compile(r"lavfi\.signalstats\.YMIN=(\d+(?:\.\d+)?)")
_YMAX_RE = re.compile(r"lavfi\.signalstats\.YMAX=(\d+(?:\.\d+)?)")


def resolve_tool(name: str) -> Optional[str]:
    """Locate ffmpeg/ffprobe via REELLINT_FFMPEG / REELLINT_FFPROBE override or PATH."""
    env_key = f"REELLINT_{name.upper()}"
    override = os.environ.get(env_key, "").strip()
    if override and Path(override).is_file():
        return override
    return shutil.which(name)


def parse_mp4_atom_order(path: Path, max_atoms: int = 64) -> Optional[Dict[str, object]]:
    """Pure-Python ISO BMFF top-level box scanner detecting moov-before-mdat (faststart)."""
    if path.suffix.lower() not in {".mp4", ".mov", ".m4v"}:
        return None
    try:
        file_size = path.stat().st_size
    except OSError:
        return None

    atoms: List[str] = []
    offset = 0
    try:
        with path.open("rb") as fh:
            for _ in range(max_atoms):
                if offset + 8 > file_size:
                    break
                fh.seek(offset)
                header = fh.read(8)
                if len(header) < 8:
                    break
                size32, raw_type = struct.unpack(">I4s", header)
                atom_type = raw_type.decode("ascii", errors="replace")
                if size32 == 1:
                    ext = fh.read(8)
                    if len(ext) < 8:
                        break
                    size = struct.unpack(">Q", ext)[0]
                elif size32 == 0:
                    size = file_size - offset
                else:
                    size = size32
                if size < 8:
                    break
                atoms.append(atom_type)
                offset += size
    except OSError:
        return None

    if "moov" not in atoms and "mdat" not in atoms:
        return None
    moov_idx = atoms.index("moov") if "moov" in atoms else None
    mdat_idx = atoms.index("mdat") if "mdat" in atoms else None
    faststart = bool(moov_idx is not None and (mdat_idx is None or moov_idx < mdat_idx))
    return {"atoms": atoms, "has_moov": moov_idx is not None, "has_mdat": mdat_idx is not None, "faststart": faststart}


def _parse_ratio(value: Optional[str]) -> Optional[float]:
    if not value or value in ("0/0", "N/A"):
        return None
    if "/" in value:
        left, right = value.split("/", 1)
        try:
            den = float(right)
            return round(float(left) / den, 3) if den != 0 else None
        except ValueError:
            return None
    try:
        return round(float(value), 3)
    except ValueError:
        return None


def probe_media(path: Path, check_loudness: bool = False, deep: bool = False) -> Dict[str, object]:
    """Collect video telemetry via pure-stdlib atom parser + optional ffprobe/ffmpeg probes."""
    ffprobe_bin = resolve_tool("ffprobe")
    ffmpeg_bin = resolve_tool("ffmpeg")
    info: Dict[str, object] = {
        "path": str(path),
        "file_size_bytes": path.stat().st_size,
        "ffprobe_available": bool(ffprobe_bin),
        "ffmpeg_available": bool(ffmpeg_bin),
    }
    atom_info = parse_mp4_atom_order(path)
    if atom_info is not None:
        info["faststart"] = atom_info["faststart"]
        info["atoms"] = atom_info["atoms"]

    if ffprobe_bin:
        cmd = [
            ffprobe_bin,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
            if proc.returncode == 0 and proc.stdout.strip():
                raw = json.loads(proc.stdout)
                info.update(extract_ffprobe_summary(raw))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            info["ffprobe_error"] = str(exc)

    want_loudness = check_loudness or deep
    if want_loudness and ffmpeg_bin and info.get("has_audio", True):
        ln_stats = probe_loudness_loudnorm(path, ffmpeg_bin=ffmpeg_bin)
        if ln_stats:
            info["loudnorm_stats"] = ln_stats
            info["integrated_lufs"] = ln_stats["measured_I"]
            info["true_peak_db"] = ln_stats["measured_TP"]
        else:
            lufs, true_peak = probe_loudness_ebur128(path, ffmpeg_bin=ffmpeg_bin)
            if lufs is not None:
                info["integrated_lufs"] = lufs
            if true_peak is not None:
                info["true_peak_db"] = true_peak

    if deep and ffmpeg_bin:
        if info.get("has_audio", True):
            info["silences"] = probe_silence(path, ffmpeg_bin=ffmpeg_bin)
        if info.get("has_video", True):
            info["black_intervals"] = probe_black_frames(path, ffmpeg_bin=ffmpeg_bin)
            dur_val = info.get("duration_s")
            total_dur = float(dur_val) if isinstance(dur_val, (int, float)) else None
            info["freeze_intervals"] = probe_freeze_frames(path, ffmpeg_bin=ffmpeg_bin, total_duration_s=total_dur)
            luma = probe_signalstats(path, ffmpeg_bin=ffmpeg_bin)
            if luma:
                info["signalstats"] = luma

    return info


def extract_ffprobe_summary(ffprobe_json: Dict[str, object]) -> Dict[str, object]:
    """Normalize raw ffprobe JSON into a flat dict for deterministic linting."""
    streams = ffprobe_json.get("streams") or []
    fmt = ffprobe_json.get("format") or {}
    vstream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), None)

    summary: Dict[str, object] = {
        "duration_s": _parse_ratio(str(fmt.get("duration"))) if isinstance(fmt, dict) else None,
        "format_name": fmt.get("format_name") if isinstance(fmt, dict) else None,
        "has_video": vstream is not None,
        "has_audio": astream is not None,
    }
    if vstream:
        summary.update(
            {
                "width": vstream.get("width"),
                "height": vstream.get("height"),
                "video_codec": str(vstream.get("codec_name") or "").lower(),
                "pix_fmt": str(vstream.get("pix_fmt") or "").lower(),
                "sar": str(vstream.get("sample_aspect_ratio") or "1:1"),
                "r_fps": _parse_ratio(str(vstream.get("r_frame_rate") or "")),
                "avg_fps": _parse_ratio(str(vstream.get("avg_frame_rate") or "")),
                "color_primaries": str(vstream.get("color_primaries") or "").lower(),
                "color_transfer": str(vstream.get("color_transfer") or "").lower(),
                "color_space": str(vstream.get("color_space") or "").lower(),
                "color_range": str(vstream.get("color_range") or "").lower(),
            }
        )
    if astream:
        summary.update(
            {
                "audio_codec": str(astream.get("codec_name") or "").lower(),
                "audio_sample_rate": int(astream["sample_rate"]) if astream.get("sample_rate") else None,
                "audio_channels": astream.get("channels"),
            }
        )
    return summary


def probe_loudness_ebur128(path: Path, ffmpeg_bin: Optional[str] = None) -> Tuple[Optional[float], Optional[float]]:
    """Measure integrated LUFS & peak dBFS using ffmpeg ebur128 filter."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe:
        return None, None
    cmd = [exe, "-nostats", "-hide_banner", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None, None
    stderr = proc.stderr or ""
    lufs_matches = _LUFS_RE.findall(stderr)
    tp_matches = _TP_RE.findall(stderr)
    lufs = float(lufs_matches[-1]) if lufs_matches else None
    tp = float(tp_matches[-1]) if tp_matches else None
    return lufs, tp


def probe_loudness_loudnorm(
    path: Path,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
    target_lra: float = 11.0,
    ffmpeg_bin: Optional[str] = None,
) -> Optional[Dict[str, float]]:
    """Run pass 1 of EBU R128 loudnorm and parse measured JSON stats for true 2-pass fixes."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe:
        return None
    filt = f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json"
    cmd = [exe, "-nostats", "-hide_banner", "-i", str(path), "-af", filt, "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    m = _LOUDNORM_JSON_RE.search(proc.stderr or "")
    if not m:
        return None
    try:
        raw = json.loads(m.group(0))
        return {
            "measured_I": float(raw["input_i"]),
            "measured_TP": float(raw["input_tp"]),
            "measured_LRA": float(raw["input_lra"]),
            "measured_thresh": float(raw["input_thresh"]),
            "offset": float(raw["target_offset"]),
        }
    except (KeyError, ValueError, TypeError):
        return None


def probe_silence(
    path: Path,
    noise_db: float = -38.0,
    min_dur_s: float = 0.35,
    ffmpeg_bin: Optional[str] = None,
) -> List[Dict[str, float]]:
    """Detect silent spans via ffmpeg silencedetect."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe:
        return []
    filt = f"silencedetect=noise={noise_db}dB:d={min_dur_s}"
    cmd = [exe, "-nostats", "-hide_banner", "-i", str(path), "-af", filt, "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_silence_stderr(proc.stderr or "")


def parse_silence_stderr(stderr: str) -> List[Dict[str, float]]:
    spans: List[Dict[str, float]] = []
    pending_start: Optional[float] = None
    for line in stderr.splitlines():
        ms = _SILENCE_START_RE.search(line)
        if ms:
            pending_start = float(ms.group(1))
            continue
        me = _SILENCE_END_RE.search(line)
        if me and pending_start is not None:
            end_s = float(me.group(1))
            spans.append({"start_s": round(pending_start, 3), "end_s": round(end_s, 3), "duration_s": round(end_s - pending_start, 3)})
            pending_start = None
    return spans


def probe_black_frames(
    path: Path,
    min_dur_s: float = 0.15,
    pix_th: float = 0.05,
    ffmpeg_bin: Optional[str] = None,
) -> List[Dict[str, float]]:
    """Detect black/blank spans via ffmpeg blackdetect."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe:
        return []
    filt = f"blackdetect=d={min_dur_s}:pix_th={pix_th}"
    cmd = [exe, "-nostats", "-hide_banner", "-i", str(path), "-vf", filt, "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    return [
        {"start_s": round(float(s), 3), "end_s": round(float(e), 3), "duration_s": round(float(d), 3)}
        for s, e, d in _BLACK_RE.findall(proc.stderr or "")
    ]


def probe_freeze_frames(
    path: Path,
    min_dur_s: float = 1.5,
    noise_db: float = -60.0,
    ffmpeg_bin: Optional[str] = None,
    total_duration_s: Optional[float] = None,
) -> List[Dict[str, float]]:
    """Detect stuck/frozen video segments via ffmpeg freezedetect."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe:
        return []
    filt = f"freezedetect=n={noise_db}dB:d={min_dur_s}"
    cmd = [exe, "-nostats", "-hide_banner", "-i", str(path), "-vf", filt, "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_freeze_stderr(proc.stderr or "", total_duration_s=total_duration_s)


def parse_freeze_stderr(stderr: str, total_duration_s: Optional[float] = None) -> List[Dict[str, float]]:
    spans: List[Dict[str, float]] = []
    pending_start: Optional[float] = None
    for line in stderr.splitlines():
        ms = _FREEZE_START_RE.search(line)
        if ms:
            pending_start = float(ms.group(1))
            continue
        md = _FREEZE_DUR_RE.search(line)
        if md and pending_start is not None:
            dur = float(md.group(1))
            spans.append({"start_s": round(pending_start, 3), "duration_s": round(dur, 3)})
            pending_start = None
    # Flush open freeze segment that runs through EOF (FFmpeg omits freeze_duration at end)
    if pending_start is not None:
        dur = round(max(0.0, total_duration_s - pending_start), 3) if total_duration_s is not None else 0.0
        spans.append({"start_s": round(pending_start, 3), "duration_s": dur})
    return spans


def probe_signalstats(
    path: Path,
    sample_frames: int = 12,
    ffmpeg_bin: Optional[str] = None,
) -> Optional[Dict[str, float]]:
    """Sample luma YMIN/YMAX via ffmpeg signalstats to catch tv/pc range spills."""
    exe = ffmpeg_bin or resolve_tool("ffmpeg")
    if not exe:
        return None
    cmd = [
        exe,
        "-v",
        "error",
        "-i",
        str(path),
        "-vf",
        "fps=1,signalstats,metadata=print:file=-",
        "-frames:v",
        str(sample_frames),
        "-f",
        "null",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    ymins = [float(v) for v in _YMIN_RE.findall(text)]
    ymaxs = [float(v) for v in _YMAX_RE.findall(text)]
    if not ymins or not ymaxs:
        return None
    return {"ymin_min": min(ymins), "ymax_max": max(ymaxs), "samples": float(min(len(ymins), len(ymaxs)))}
