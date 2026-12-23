"""Generate small real synthetic MP4 fixtures via FFmpeg for end-to-end QA tests."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg fixture command failed: {' '.join(cmd)}\n{proc.stderr[-800:]}")


def generate_fixtures(out_dir: Path, ffmpeg_bin: str = "ffmpeg") -> Dict[str, Path]:
    """Create 6 real tiny synthetic MP4 clips exercising reellint rules end-to-end."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}

    # 1. Clean 1080x1920 BT.709 limited-range AAC 48kHz +faststart (~14 LUFS)
    clean = out_dir / "clean_reel.mp4"
    _run([
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
        "-af", "volume=-11dB,loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
        "-movflags", "+faststart", str(clean),
    ])
    paths["clean"] = clean

    # 2. HDR PQ metadata tagged clip (tests RL301) — embed VUI tags via setparams + x264-params
    hdr = out_dir / "hdr_pq_reel.mp4"
    _run([
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
        "-vf", "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc:range=tv",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
        "-x264-params", "colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:fullrange=off",
        "-c:a", "aac", "-b:a", "96k", "-ar", "48000",
        "-movflags", "+faststart", str(hdr),
    ])
    paths["hdr"] = hdr

    # 3. Full-range pc clip (tests RL302)
    pc = out_dir / "pc_range_reel.mp4"
    _run([
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=1",
        "-vf", "setparams=range=pc",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
        "-x264-params", "fullrange=on",
        "-movflags", "+faststart", str(pc),
    ])
    paths["pc_range"] = pc

    # 4. Quiet audio + leading hook dead-air (tests RL503 & RL505)
    hook_sil = out_dir / "hook_silence_reel.mp4"
    _run([
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=2",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=1.0",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
        "-filter_complex", "[1:a][2:a]concat=n=2:v=0:a=1,volume=-18dB[a]",
        "-map", "0:v", "-map", "[a]",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ar", "48000",
        "-movflags", "+faststart", str(hook_sil),
    ])
    paths["hook_silence"] = hook_sil

    # 5. Black intro + frozen solid frame (tests RL601 & RL602)
    black_freeze = out_dir / "black_freeze_reel.mp4"
    _run([
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=black:s=540x960:r=30:d=0.6",
        "-f", "lavfi", "-i", "color=c=blue:s=540x960:r=30:d=2.2",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
        "-map", "[v]",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(black_freeze),
    ])
    paths["black_freeze"] = black_freeze

    # 6. Missing +faststart (moov atom after mdat, tests RL401)
    no_fast = out_dir / "no_faststart_reel.mp4"
    _run([
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=green:s=540x960:r=30:d=1",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
        str(no_fast),
    ])
    paths["no_faststart"] = no_fast

    return paths
