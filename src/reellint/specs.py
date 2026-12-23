"""Platform delivery specs and verified 2026 UI safe-zone margin profiles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class SafeMargins:
    top_pct: float
    bottom_pct: float
    left_pct: float
    right_pct: float


@dataclass(frozen=True)
class PlatformSpec:
    key: str
    label: str
    aspect_ratio: Tuple[int, int]
    min_width: int
    min_height: int
    max_duration_s: float
    max_file_mb: float
    target_lufs: float
    lufs_tolerance: float
    max_true_peak_db: float
    strict_margins: SafeMargins
    compact_margins: SafeMargins
    max_cps: float
    max_line_chars: int


# Safe-zone presets grounded in 2026 mobile UI chrome measurements (1080x1920 baseline):
# - strict: protects ads, multi-line captions, profile handle, and right-rail buttons
# - compact: lighter organic chrome for minimal UI frames
PLATFORM_SPECS: Dict[str, PlatformSpec] = {
    "reels": PlatformSpec(
        key="reels",
        label="Instagram Reels",
        aspect_ratio=(9, 16),
        min_width=1080,
        min_height=1920,
        max_duration_s=180.0,
        max_file_mb=1024.0,
        target_lufs=-14.0,
        lufs_tolerance=2.0,
        max_true_peak_db=-1.0,
        strict_margins=SafeMargins(0.14, 0.35, 0.06, 0.14),   # 269 / 672 / 65 / 151 px
        compact_margins=SafeMargins(0.11, 0.20, 0.05, 0.14),  # 211 / 384 / 54 / 151 px
        max_cps=20.0,
        max_line_chars=36,
    ),
    "tiktok": PlatformSpec(
        key="tiktok",
        label="TikTok",
        aspect_ratio=(9, 16),
        min_width=1080,
        min_height=1920,
        max_duration_s=600.0,
        max_file_mb=500.0,
        target_lufs=-14.0,
        lufs_tolerance=2.0,
        max_true_peak_db=-1.0,
        strict_margins=SafeMargins(0.068, 0.252, 0.05, 0.13),  # 130 / 484 / 54 / 140 px
        compact_margins=SafeMargins(0.068, 0.20, 0.05, 0.13),
        max_cps=20.0,
        max_line_chars=34,
    ),
    "shorts": PlatformSpec(
        key="shorts",
        label="YouTube Shorts",
        aspect_ratio=(9, 16),
        min_width=1080,
        min_height=1920,
        max_duration_s=180.0,
        max_file_mb=1024.0,
        target_lufs=-14.0,
        lufs_tolerance=2.0,
        max_true_peak_db=-1.0,
        strict_margins=SafeMargins(0.15, 0.35, 0.05, 0.178),   # 288 / 672 / 54 / 192 px
        compact_margins=SafeMargins(0.11, 0.21, 0.05, 0.15),
        max_cps=20.0,
        max_line_chars=36,
    ),
    "linkedin": PlatformSpec(
        key="linkedin",
        label="LinkedIn Vertical",
        aspect_ratio=(4, 5),
        min_width=1080,
        min_height=1350,
        max_duration_s=600.0,
        max_file_mb=500.0,
        target_lufs=-14.0,
        lufs_tolerance=2.5,
        max_true_peak_db=-1.0,
        strict_margins=SafeMargins(0.06, 0.12, 0.05, 0.05),
        compact_margins=SafeMargins(0.05, 0.08, 0.05, 0.05),
        max_cps=19.0,
        max_line_chars=40,
    ),
    "square": PlatformSpec(
        key="square",
        label="Square 1:1",
        aspect_ratio=(1, 1),
        min_width=1080,
        min_height=1080,
        max_duration_s=180.0,
        max_file_mb=500.0,
        target_lufs=-14.0,
        lufs_tolerance=2.0,
        max_true_peak_db=-1.0,
        strict_margins=SafeMargins(0.06, 0.06, 0.06, 0.06),
        compact_margins=SafeMargins(0.05, 0.05, 0.05, 0.05),
        max_cps=20.0,
        max_line_chars=40,
    ),
    "youtube": PlatformSpec(
        key="youtube",
        label="YouTube 16:9",
        aspect_ratio=(16, 9),
        min_width=1920,
        min_height=1080,
        max_duration_s=43200.0,
        max_file_mb=256000.0,
        target_lufs=-14.0,
        lufs_tolerance=2.0,
        max_true_peak_db=-1.0,
        strict_margins=SafeMargins(0.05, 0.08, 0.05, 0.05),
        compact_margins=SafeMargins(0.04, 0.05, 0.04, 0.04),
        max_cps=17.0,
        max_line_chars=42,
    ),
}

SAFE_PROFILES = ("strict", "compact")


def get_spec(platform: str) -> PlatformSpec:
    key = platform.strip().lower()
    if key not in PLATFORM_SPECS:
        valid = ", ".join(sorted(PLATFORM_SPECS))
        raise ValueError(f"Unknown platform '{platform}'. Choose from: {valid}")
    return PLATFORM_SPECS[key]


def get_margins(platform: str, profile: str = "strict") -> SafeMargins:
    spec = get_spec(platform)
    prof = profile.strip().lower()
    if prof == "strict":
        return spec.strict_margins
    if prof == "compact":
        return spec.compact_margins
    raise ValueError(f"Unknown safe-zone profile '{profile}'. Choose from: {', '.join(SAFE_PROFILES)}")
