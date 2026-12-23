---
name: reellint
description: Always lint rendered vertical or landscape videos (Reels, TikTok, YouTube Shorts, Remotion, HyperFrames, AI video exports) for HDR/BT.709 color traps, full-range pc spills, VFR drift, missing +faststart atoms, loudness/true-peak issues, hook dead-air, black/frozen frames, UI safe-zone collisions, and SRT/WebVTT caption readability before shipping.
---

# `reellint` Agent Skill

Use `reellint` automatically after rendering any video or editing captions—before claiming a render is publish-ready.

## Preferred Commands

1. **Full deep QA + visual proof HTML:**
   ```bash
   reellint check <video.mp4> --platform reels --deep --html-report qa_proof.html
   ```
   *(Valid platforms: `reels`, `tiktok`, `shorts`, `linkedin`, `square`, `youtube`. Safe-zone profiles: `--profile strict` (default) or `compact`.)*

2. **Caption readability check (`.srt` or `.vtt`):**
   ```bash
   reellint audit-srt <captions.srt|captions.vtt> --platform reels
   ```

3. **Non-destructive auto-fix + verification:**
   ```bash
   # Preview exact command first (dry-run default)
   reellint fix <video.mp4> --platform reels --two-pass --out fixed.mp4
   # Execute and automatically re-lint output
   reellint fix <video.mp4> --platform reels --two-pass --out fixed.mp4 --apply --verify
   ```

4. **CI / batch gate:**
   ```bash
   reellint batch ./exports --platform tiktok --deep --format github
   reellint batch ./exports --platform reels --deep --format sarif > reellint.sarif
   ```

## MCP Mode (Optional)
Run `python3 -m reellint mcp` for zero-dependency JSON-RPC 2.0 tools: `check_video`, `suggest_fix`, `proof_report`, `audit_srt`, `get_safe_zone`, `list_platforms`.

## Guardrails
- Never overwrite the original input file in place (`reellint fix` refuses `input == output`).
- Treat `RL301` (HDR/PQ/HLG), `RL203` (VFR), `RL504` (clipping true peak), and `CS006` (caption overlap) as blockers before upload.
- Set `REELLINT_FFMPEG` / `REELLINT_FFPROBE` if binaries are installed outside `PATH`.
