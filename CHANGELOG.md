# Changelog

## [1.0.0] - 2026-12-23

First stable release — **ESLint for Reels, TikTok, Shorts & AI video renders**.

### Highlights
- **Core QA Engine:** Verified 2026 safe-zone profiles (`strict` + `compact`) across `reels`, `tiktok`, `shorts`, `linkedin`, `square`, and `youtube`; pure-stdlib MP4/MOV top-level box parser checking `moov`-before-`mdat` (`+faststart`) even without `ffprobe`; deep FFmpeg probes (2-pass EBU R128 `loudnorm`, `silencedetect` hook dead-air `RL505`, `blackdetect` `RL601`, `freezedetect` with EOF flush `RL602`, `signalstats` luma spill `RL303`).
- **Safe Non-Destructive Auto-Fix:** `reellint fix --two-pass --apply --verify` outputs explicit `yuv420p(tv, bt709)` (`setparams` + `-x264-params`), `-fps_mode cfr`, linear 2-pass `loudnorm`, `+faststart`, refuses in-place overwrite, and automatically re-lints the output.
- **Interactive HTML Visual Proof Report:** `--html-report` generates a single offline HTML file with 4 extracted keyframes, adaptive realistic platform UI chrome overlays, `strict`/`compact` toggles, defect timeline pins, KPI strip, and 1-click Copy FFmpeg fix.
- **Captions & CI Formats:** `.srt` + WebVTT (`.vtt`) readability linter (`CS001–CS007`, incl. vertical word density) and `--format text|json|github|sarif` (native GitHub Actions PR annotations + SARIF v2.1.0).
- **Ecosystem Multipliers:** Zero-dependency stdio MCP server (`reellint mcp` — 6 tools + `qa_rendered_video` prompt + `-32600` validation), drop-in Agent Skill (`skills/reellint/SKILL.md`), GitHub Composite Action (`action.yml`), non-root `Dockerfile`, OIDC Trusted-Publishing PyPI workflow (`publish.yml`), and cross-OS CI matrix (`ubuntu-latest` w/ live `ffmpeg` + `macos-latest`).
- **Real Test Fixtures & Demo Kit:** `tests/fixtures_generator.py` builds 6 real synthetic MP4s in CI; `demo_record.sh` reproduces the full broken → HTML proof → fixed → PASS demo.
