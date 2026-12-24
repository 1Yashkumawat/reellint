# reellint

**ESLint for Reels, TikTok, Shorts & AI video renders — zero-dependency CLI, interactive HTML visual proof report, GitHub Action, Agent Skill, and stdio MCP server.**

![reellint demo](assets/demo.gif)

Stop shipping washed-out HDR iPhone renders, VFR audio drift, crushed full-range (`pc`) colors, silent hooks, black/frozen frames, missing `+faststart` atoms, or captions hidden behind Instagram/TikTok/Shorts UI chrome.

- **Zero Python dependencies** (Python 3.9+ standard library only; optional `ffmpeg`/`ffprobe` for deep probes & keyframe proofs)
- **Pure-Python MP4 box parser** checks `moov`-before-`mdat` (`+faststart`) even without `ffprobe`
- **All 5 surfaces in one tiny repo:** CLI · HTML UI-Chrome Proof Report · MCP Server (`reellint mcp`) · Agent Skill (`SKILL.md`) · GitHub Action (`action.yml`) + `Dockerfile`

---

## Quick Start

```bash
# After PyPI release:
pip install reellint          # or: uvx reellint check reel.mp4 --platform reels

# Or install from source:
git clone https://github.com/1Yashkumawat/reellint.git
cd reellint
pip install -e .
```

Try the self-contained demo (generates a broken HDR/silent/no-faststart Reel, builds the HTML proof, fixes it with 2-pass `loudnorm`, and verifies `PASS`):
```bash
bash demo_record.sh
```

*(Or run via Docker: `docker build -t reellint . && docker run --rm -v "$PWD:/work" reellint check reel.mp4 --platform reels`)*

### 1. Deep QA + Self-Contained Visual Proof Report
```bash
reellint check final_reel.mp4 --platform reels --deep --html-report qa_proof.html
```
Produces a single offline HTML report with 4 extracted keyframes, **toggleable Reels/TikTok/Shorts UI chrome overlays**, **`strict` vs `compact` safe-zone boxes**, a **defect timeline** (`Silence`, `Black`, `Freeze`), KPI strip, and a 1-click Copy FFmpeg fix.

### 2. Non-Destructive 2-Pass Auto-Fix + Auto-Verify
```bash
# Dry-run preview (default — never overwrites input in place)
reellint fix raw_iphone.mov --platform reels --two-pass --out fixed.mp4

# Execute & re-lint automatically to prove clean BT.709 / tv / +faststart / -14 LUFS
reellint fix raw_iphone.mov --platform reels --two-pass --out fixed.mp4 --apply --verify
```

### 3. Batch CI / Captions / Safe Zones
```bash
reellint batch ./exports --platform tiktok --deep --format github
reellint batch ./exports --platform reels --deep --format sarif > reellint.sarif
reellint audit-srt captions.vtt --platform reels                  # .srt and .vtt supported
reellint safe-zone --platform shorts --profile strict --svg-out shorts_safe.svg
```

---

## GitHub Composite Action (`action.yml`)

```yaml
- name: Lint rendered shorts
  uses: 1Yashkumawat/reellint@v1
  with:
    target: ./out
    platform: reels
    deep: "true"
    format: github
```

---

## Claude Code, Codex, Cursor & Antigravity (MCP + Skill)

[View ReelLint on Glama](https://glama.ai/mcp/servers/1Yashkumawat/reellint) to browse the MCP server listing.

**MCP config (zero extra `mcp` package needed):**
```json
{
  "mcpServers": {
    "reellint": {
      "command": "python3",
      "args": ["-m", "reellint", "mcp"]
    }
  }
}
```
Exposed tools: `check_video`, `suggest_fix`, `proof_report`, `audit_srt`, `get_safe_zone`, `list_platforms` (plus prompt `qa_rendered_video`).

**Agent Skill:** Copy [skills/reellint/SKILL.md](skills/reellint/SKILL.md) into your agent's skills directory so it automatically lints renders after Remotion / HyperFrames / FFmpeg exports.

---

## Verified 2026 Safe-Zone Profiles (`1080×1920`)

| Platform | Top (`strict`) | Bottom (`strict`) | Left | Right (`strict`) | Target Loudness |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Instagram Reels** | `269px` (14%) | `672px` (35%) | `65px` (6%) | `151px` (14%) | `-14 LUFS`, `-1.0 dBTP` |
| **TikTok** | `130px` (6.8%) | `484px` (25.2%) | `54px` (5%) | `140px` (13%) | `-14 LUFS`, `-1.0 dBTP` |
| **YouTube Shorts** | `288px` (15%) | `672px` (35%) | `54px` (5%) | `192px` (17.8%) | `-14 LUFS`, `-1.0 dBTP` |

Use `--profile compact` for lighter minimal-chrome overlays.

## Rule Reference

| Rule | Check | Severity |
| :--- | :--- | :--- |
| `RL101–RL103` | Aspect ratio, resolution, square pixel SAR (`1:1`) | ERROR / WARN |
| `RL201–RL203` | H.264/HEVC codec, `yuv420p` compat, VFR audio drift | ERROR / WARN |
| `RL301–RL303` | HDR/PQ/HLG trap, full-range `pc` tag, `signalstats` luma spill | ERROR / WARN |
| `RL401–RL403` | `+faststart` (`moov` before `mdat`), duration, file size | WARN / ERROR |
| `RL501–RL505` | AAC, `44.1`/`48 kHz`, `-14 LUFS`, `-1.0 dBTP`, **hook dead-air** | WARN / ERROR |
| `RL601–RL602` | Black segments (`blackdetect`), frozen spans (`freezedetect`) | WARN |
| `CS001–CS007` | SRT/WebVTT duration, flash cues, CPS, lines, width, overlaps, word density | ERROR / WARN |

## Benchmarks (Apple Silicon `arm64`, Python 3.9.6, FFmpeg 9.0)

| Clip | Size | Atom-Only (`+faststart`) | Standard (`ffprobe`) | Deep QA (`loudnorm` + silence/black/freeze/luma) | HTML Proof (4 Keyframes) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `1080×1920`, 15s | `19.82 MB` | **`0.09 ms`** | **`28.2 ms`** | **`0.73 s`** | **`0.22 s`** |
| `1080×1920`, 60s | `79.30 MB` | **`0.08 ms`** | **`13.9 ms`** | **`2.13 s`** | **`0.22 s`** |
| `2160×3840` (4K), 15s | `81.50 MB` | **`0.12 ms`** | **`26.3 ms`** | **`2.28 s`** | **`0.64 s`** |

*Measured locally on synthetic H.264/AAC MP4 clips via `testsrc2` + `sine`.*

## Related Open-Source Tools
- **[cineflow-ai](https://github.com/1Yashkumawat/cineflow-ai)** — Shoot workspace setup, media inventory, beat-sheet pacing audits, and cinematic prompt packs.
- **[trip-media-sorter](https://github.com/1Yashkumawat/trip-media-sorter)** — 100% offline, non-destructive macOS photo/video organizer with local ONNX face grouping.

## Tests

```bash
REELLINT_FFMPEG=$(which ffmpeg) REELLINT_FFPROBE=$(which ffprobe) python3 -m unittest discover -s tests -v
```
*(Real FFmpeg fixture tests auto-skip cleanly when FFmpeg is absent.)*

## License

MIT — see [LICENSE](LICENSE).
