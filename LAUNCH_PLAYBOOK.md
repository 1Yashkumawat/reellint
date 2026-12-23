# `reellint` v1.0.0 — Complete Launch & Growth Playbook

All copy below is factual, concise, and ready to paste once `reellint` is live on GitHub (and PyPI). No fake stars, no spam, no mass-tagging.

---

## 1. Publish to GitHub (5 Minutes — Mouse Only OR Git)

### Create Repo
1. Go to **`https://github.com/new`**
2. **Repository name:** `reellint`
3. **Visibility:** **Public** (leave README, `.gitignore`, and License **unchecked**)
4. Click **Create repository**
5. Click **Settings / About (gear icon)**:
   - **Description:**
     ```text
     ESLint for Reels, TikTok, Shorts & AI video renders — zero-dep CLI, HTML UI-chrome proof report, GitHub Action, Agent Skill & MCP server.
     ```
   - **Topics:**
     ```text
     ffmpeg, ffprobe, mcp, mcp-server, claude-code, codex, remotion, video-editing, reels, tiktok, youtube-shorts, python, cli, github-action
     ```

### Upload Files
- **Mouse-only (easiest):** Click **Add file → Upload files** → open your local `reellint` folder in Finder → **`Cmd + Shift + .`** (shows `.github`, `.gitignore`, `.dockerignore`) → **`Cmd + A`** → drag into GitHub → Commit (`Release reellint v1.0.0`).
- **Git CLI (preserves all nested dotfiles cleanly):**
  ```bash
  cd <path-to>/reellint
  git init -b main
  git remote add origin https://github.com/1Yashkumawat/reellint.git
  git add . && git commit -m "feat: release reellint v1.0.0 (CLI, HTML proof, MCP, Skill, Action)"
  git tag v1.0.0 && git push -u origin main --tags
  ```

### Verify Green CI + Publish Release `v1.0.0`
1. Open **Actions** tab → confirm both **`ubuntu-latest` (Python 3.9–3.12, live `ffmpeg`)** and **`macos-latest` (Python 3.12)** are green.
2. Open **Releases → Draft a new release** → tag **`v1.0.0`** → title `reellint v1.0.0` → paste notes from `CHANGELOG.md` → **Publish release**.

---

## 2. Publish to PyPI with Zero Stored Tokens (Trusted Publishing OIDC)
1. Create a free account at **`https://pypi.org`**.
2. Go to **Account settings → Publishing → Add a new pending publisher**:
   - **PyPI Project Name:** `reellint`
   - **Owner:** `1Yashkumawat`
   - **Repository name:** `reellint`
   - **Workflow name:** `publish.yml`
   - **Environment name:** `pypi`
3. In GitHub repo **Settings → Environments**, create an environment named **`pypi`**.
4. Publishing Release **`v1.0.0`** (or re-running `Publish to PyPI` workflow) automatically uploads `reellint` so anyone can run `pip install reellint` or `uvx reellint`!

---

## 3. Record ONE 25-Second Viral Demo GIF/Video
Run `./demo_record.sh` (with `REELLINT_FFMPEG` set if not on `PATH`), then record your screen:
- **0–5s:** Terminal runs `reellint check broken_iphone_reel.mp4 --platform reels --deep --html-report qa_proof.html` → shows red `[FAIL]` with exact rule IDs (`RL301` HDR, `RL401` faststart, `RL503`/`RL505` loudness + hook dead-air).
- **5–14s:** Open `qa_proof.html` in browser → toggle **Show Platform UI Chrome** + switch **`Strict` ↔ `Compact`** safe zone + hover the orange **Silence** pin on the Defect Timeline.
- **14–21s:** Terminal runs `reellint fix ... --two-pass --apply --verify` → prints `yuv420p(tv, bt709)` + `[PASS] 0 error(s), 0 warning(s)`.
- **21–25s:** End card: `pip install reellint · MCP · GitHub Action · SKILL.md · MIT`.

Save as `assets/demo.gif` and drop it directly below the `README.md` subtitle!

---

## 4. Ready-to-Paste Honest Community Launches

### Hacker News (`Show HN`)
- **Title:** `Show HN: Reellint – ESLint for Reels, Shorts & AI video renders (CLI + MCP)`
- **Text:**
  > I built reellint because rendering vertical videos with Remotion/FFmpeg/coding agents kept shipping silent bugs that platforms punish: HDR PQ metadata looking washed out, full-range `pc` spills, VFR audio drift, missing `+faststart` atoms, quiet/clipping audio, hook dead-air silence, and captions buried behind Instagram/TikTok/Shorts UI chrome.
  >
  > It's a zero-dependency Python 3.9+ CLI (+ optional `ffmpeg`/`ffprobe`) with a built-in pure-Python MP4 box parser (`moov` before `mdat`), a self-contained HTML proof report that overlays translucent Reels/TikTok/Shorts UI chrome on extracted keyframes, SARIF/GitHub PR annotations, a GitHub Composite Action, an Agent Skill (`SKILL.md`), and a zero-dependency JSON-RPC stdio MCP server (`python3 -m reellint mcp`) so Claude Code / Codex / Cursor can lint and suggest 2-pass `loudnorm` fixes automatically.
  >
  > MIT licensed: https://github.com/1Yashkumawat/reellint — would love feedback on export quirks from your camera, CapCut, Premiere, or Remotion pipelines!

### Reddit — `r/remotion`, `r/VideoEditing`, `r/ffmpeg`, `r/ClaudeCode`
- **Title:** `I built reellint — a zero-dependency linter for Reels/TikTok/Shorts renders (HDR, VFR, +faststart, -14 LUFS, UI safe-zone HTML proof + MCP)`
- **Body:** Link the **25-second demo GIF**, list the exact 3–4 bugs it catches (e.g., `RL301` HDR washed-out, `RL505` hook dead-air, `RL602` frozen render frames, `strict` vs `compact` UI safe zones), include the 1-line MCP snippet for `r/ClaudeCode` or `action.yml` for `r/remotion`, and ask what platform/camera quirks you should add in `v1.1`.

---

## 5. Curated Awesome-List PR Snippets (Submit After PyPI Is Live)

### `vargHQ/awesome-ai-video-agents`
```markdown
- [reellint](https://github.com/1Yashkumawat/reellint) - Zero-dependency CLI, HTML UI-chrome proof report, GitHub Action, Agent Skill, and stdio MCP server that lints Reels/TikTok/Shorts & AI video renders for HDR, VFR, `+faststart`, loudness, dead-air, and safe-zone compliance.
```

### `punkpeye/awesome-mcp-servers`
```markdown
- [1Yashkumawat/reellint](https://github.com/1Yashkumawat/reellint) - Zero-dependency Python stdio MCP server ("ESLint for Reels, Shorts & AI video renders"): checks HDR/BT.709, VFR, `+faststart`, EBU R128 loudness, hook dead-air, captions (`.srt`/`.vtt`), safe zones, and generates HTML UI-chrome proof reports + 2-pass `ffmpeg` fixes.
```

---

## 6. When to Apply for the 6-Month Free Grants
- **[OpenAI Codex for Open Source](https://openai.com/form/codex-for-oss):** Apply right after `reellint v1.0.0` + demo GIF + PyPI + initial real organic traction (stars / feedback issues / downloads). Point primary repo to `https://github.com/1Yashkumawat/reellint` and cross-link `cineflow-ai` + `trip-media-sorter` + `deal-tracker`.
- **[Anthropic Claude for Open Source](https://claude.com/contact-sales/claude-for-oss):** Apply once real ecosystem metrics build up (PyPI downloads, awesome-list merges, external contributors/issues, and/or genuine upstream PRs). Your 90-day activity window is already green until **March 2027** from today's commits.
