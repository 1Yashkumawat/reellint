"""Unit and real-FFmpeg integration tests for reellint (Day 1)."""

from __future__ import annotations

import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from fixtures_generator import generate_fixtures  # noqa: E402
from reellint.cli import main as cli_main  # noqa: E402
from reellint.formatters import build_sarif, format_github_annotations  # noqa: E402
from reellint.mcp_server import handle_rpc_message, serve_stdio  # noqa: E402
from reellint.overlay import compute_safe_zone, format_report_text, render_safe_zone_svg  # noqa: E402
from reellint.probe import (  # noqa: E402
    extract_ffprobe_summary,
    parse_freeze_stderr,
    parse_mp4_atom_order,
    parse_silence_stderr,
    probe_media,
    resolve_tool,
)
from reellint.report import build_ui_chrome_svg, render_html_report  # noqa: E402
from reellint.rules import build_ffmpeg_fix_cmd, evaluate_video  # noqa: E402
from reellint.srt import audit_srt  # noqa: E402


def _make_box(box_type: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), box_type) + payload


class TestReellintUnit(unittest.TestCase):
    def test_pure_stdlib_mp4_faststart_parser(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fast = Path(td) / "fast.mp4"
            fast.write_bytes(_make_box(b"ftyp", b"isom") + _make_box(b"moov", b"xxxx") + _make_box(b"mdat", b"yyyy"))
            self.assertTrue(parse_mp4_atom_order(fast)["faststart"])  # type: ignore[index]

            slow = Path(td) / "slow.mp4"
            slow.write_bytes(_make_box(b"ftyp", b"isom") + _make_box(b"mdat", b"yyyy") + _make_box(b"moov", b"xxxx"))
            self.assertFalse(parse_mp4_atom_order(slow)["faststart"])  # type: ignore[index]

    def test_strict_vs_compact_safe_zone_presets(self) -> None:
        strict = compute_safe_zone("reels", 1080, 1920, profile="strict")
        compact = compute_safe_zone("reels", 1080, 1920, profile="compact")
        self.assertEqual(strict["margins_px"]["bottom"], 672)  # type: ignore[index]
        self.assertEqual(compact["margins_px"]["bottom"], 384)  # type: ignore[index]
        svg = render_safe_zone_svg(strict)
        self.assertIn("REELS STRICT", svg)

        tiktok = compute_safe_zone("tiktok", 1080, 1920, profile="strict")
        self.assertEqual(tiktok["margins_px"]["bottom"], 484)  # type: ignore[index]
        shorts = compute_safe_zone("shorts", 1080, 1920, profile="strict")
        self.assertEqual(shorts["margins_px"]["right"], 192)  # type: ignore[index]

    def test_evaluate_video_all_day1_rules(self) -> None:
        raw_ffprobe = {
            "format": {"duration": "45.5", "format_name": "mov,mp4"},
            "streams": [
                {
                    "codec_type": "video",
                    "width": 1080,
                    "height": 1920,
                    "codec_name": "h264",
                    "pix_fmt": "yuv444p",
                    "sample_aspect_ratio": "1:1",
                    "r_frame_rate": "60/1",
                    "avg_frame_rate": "57.2/1",
                    "color_primaries": "bt2020",
                    "color_transfer": "smpte2084",
                    "color_range": "pc",
                },
                {
                    "codec_type": "audio",
                    "codec_name": "pcm_s16le",
                    "sample_rate": "44100",
                    "channels": 2,
                },
            ],
        }
        meta = extract_ffprobe_summary(raw_ffprobe)
        meta.update({
            "path": "broken.mp4",
            "faststart": False,
            "integrated_lufs": -23.0,
            "true_peak_db": 0.4,
            "silences": [{"start_s": 0.0, "end_s": 0.9, "duration_s": 0.9}],
            "black_intervals": [{"start_s": 0.0, "end_s": 0.4, "duration_s": 0.4}],
            "freeze_intervals": [{"start_s": 1.0, "duration_s": 2.0}],
            "loudnorm_stats": {
                "measured_I": -23.0,
                "measured_TP": 0.4,
                "measured_LRA": 8.0,
                "measured_thresh": -33.0,
                "offset": 0.2,
            },
        })
        report = evaluate_video(meta, platform="reels")
        self.assertEqual(report["verdict"], "FAIL")
        ids = {item["rule_id"] for item in report["issues"]}  # type: ignore[union-attr]
        for expected in ("RL202", "RL203", "RL301", "RL302", "RL401", "RL501", "RL503", "RL504", "RL505", "RL601", "RL602"):
            self.assertIn(expected, ids)
        cmd = str(report["suggested_fix_cmd"])
        self.assertIn("tonemap=hable", cmd)
        self.assertIn("measured_I=-23.00", cmd)
        self.assertIn("linear=true", cmd)
        self.assertIn("-fps_mode cfr", cmd)
        self.assertIn("[FAIL] broken.mp4", format_report_text(report))

    def test_signalstats_luma_spill_rule(self) -> None:
        meta = {
            "path": "spill.mp4",
            "has_video": True,
            "has_audio": False,
            "width": 1080,
            "height": 1920,
            "color_range": "tv",
            "signalstats": {"ymin_min": 0.0, "ymax_max": 255.0, "samples": 5.0},
        }
        report = evaluate_video(meta, platform="reels")
        ids = {i["rule_id"] for i in report["issues"]}  # type: ignore[union-attr]
        self.assertIn("RL303", ids)

    def test_parsers_silence_and_freeze(self) -> None:
        sil = parse_silence_stderr("[silencedetect] silence_start: 0\n[silencedetect] silence_end: 0.85 | silence_duration: 0.85")
        self.assertEqual(sil, [{"start_s": 0.0, "end_s": 0.85, "duration_s": 0.85}])
        frz = parse_freeze_stderr("[freezedetect] freeze_start: 0.5\n[freezedetect] freeze_duration: 2.1")
        self.assertEqual(frz, [{"start_s": 0.5, "duration_s": 2.1}])

    def test_refuses_in_place_overwrite(self) -> None:
        with self.assertRaises(ValueError):
            build_ffmpeg_fix_cmd("same.mp4", "same.mp4")

    def test_srt_audit_detects_fast_and_overlap(self) -> None:
        srt = (
            "1\n00:00:00,000 --> 00:00:00,500\nThis caption is way too long and flashes instantly\n\n"
            "2\n00:00:00,400 --> 00:00:02,000\nLine one\nLine two\nLine three\n"
        )
        res = audit_srt(srt, platform="reels")
        self.assertEqual(res["verdict"], "FAIL")
        ids = {i["rule_id"] for i in res["issues"]}  # type: ignore[union-attr]
        for code in ("CS002", "CS003", "CS004", "CS005", "CS006"):
            self.assertIn(code, ids)

    def test_webvtt_and_vertical_density_rule(self) -> None:
        vtt = (
            "WEBVTT\n\n"
            "NOTE skip this comment\n\n"
            "00:00.100 --> 00:03.500\n"
            "<v Speaker><i>One two three four five six seven eight nine</i></v>\n"
        )
        res = audit_srt(vtt, platform="reels")
        self.assertEqual(res["format"], "vtt")
        self.assertEqual(res["cue_count"], 1)
        self.assertIn("CS007", {i["rule_id"] for i in res["issues"]})  # type: ignore[union-attr]
        self.assertNotIn("<i>", res["cues"][0]["lines"][0])  # type: ignore[index]

    def test_github_annotations_and_sarif_output(self) -> None:
        meta = {
            "path": "clip.mp4",
            "has_video": True,
            "has_audio": False,
            "color_transfer": "smpte2084",
            "color_range": "pc",
        }
        rep = evaluate_video(meta, platform="reels")
        ann = format_github_annotations([rep])
        self.assertIn("::error file=clip.mp4,title=reellint RL301 (reels)::", ann)
        self.assertIn("::warning file=clip.mp4,title=reellint RL302 (reels)::", ann)
        clean_ann = format_github_annotations([{"path": "ok.mp4", "platform": "reels", "issues": []}])
        self.assertIn("::notice file=ok.mp4", clean_ann)

        sarif = build_sarif([rep])
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["tool"]["driver"]["name"], "reellint")
        self.assertGreaterEqual(len(sarif["runs"][0]["results"]), 2)

    def test_html_report_and_landscape_chrome(self) -> None:
        landscape_svg = build_ui_chrome_svg("youtube", 1920, 1080)
        self.assertNotIn("24.1K", landscape_svg)
        rep = evaluate_video(
            {"path": "demo.mp4", "has_video": True, "has_audio": False, "width": 1080, "height": 1920, "duration_s": 3.0, "silences": [{"start_s": 0.0, "duration_s": 0.8}]},
            platform="reels",
        )
        doc = render_html_report(rep)
        self.assertIn("Show Platform UI Chrome", doc)
        self.assertIn("Strict Safe Zone", doc)
        self.assertIn("Silence 0.00s", doc)
        self.assertNotIn("<script src=", doc)
        self.assertNotIn("href=\"http", doc)

    def test_mcp_stdio_roundtrip(self) -> None:
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "prompts/list"},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "prompts/get",
                "params": {"name": "qa_rendered_video", "arguments": {"path": "reel.mp4", "platform": "tiktok"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "list_platforms", "arguments": {}},
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "get_safe_zone", "arguments": {"platform": "reels", "profile": "compact", "width": 1080, "height": 1920}},
            },
        ]
        stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout = io.StringIO()
        self.assertEqual(serve_stdio(stdin=stdin, stdout=stdout), 0)
        replies = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(replies), 6)
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "reellint")
        self.assertEqual(len(replies[1]["result"]["tools"]), 6)
        self.assertEqual(replies[2]["result"]["prompts"][0]["name"], "qa_rendered_video")
        self.assertIn("reel.mp4", replies[3]["result"]["messages"][0]["content"]["text"])
        platforms = json.loads(replies[4]["result"]["content"][0]["text"])["platforms"]
        self.assertEqual(len(platforms), 6)
        compact_zone = json.loads(replies[5]["result"]["content"][0]["text"])
        self.assertEqual(compact_zone["margins_px"]["bottom"], 384)
        self.assertIsNone(handle_rpc_message({"jsonrpc": "2.0", "method": "notifications/cancelled"}))
        self.assertEqual(handle_rpc_message("bad-msg")["error"]["code"], -32600)  # type: ignore[index]

    def test_day3_ecosystem_files_present(self) -> None:
        required = [
            ROOT / "action.yml",
            ROOT / "Dockerfile",
            ROOT / ".dockerignore",
            ROOT / "skills" / "reellint" / "SKILL.md",
            ROOT / ".github" / "workflows" / "ci.yml",
            ROOT / ".github" / "workflows" / "publish.yml",
        ]
        for path in required:
            self.assertTrue(path.is_file(), msg=f"Missing {path}")
        self.assertIn("using: \"composite\"", (ROOT / "action.yml").read_text(encoding="utf-8"))
        self.assertIn("id-token: write", (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8"))
        self.assertIn("os: [ubuntu-latest, macos-15]", (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))


@unittest.skipUnless(resolve_tool("ffmpeg") and resolve_tool("ffprobe"), "FFmpeg/FFprobe not available")
class TestReellintRealFFmpeg(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._td = tempfile.TemporaryDirectory()
        cls.fixtures = generate_fixtures(Path(cls._td.name), ffmpeg_bin=str(resolve_tool("ffmpeg")))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._td.cleanup()

    def test_clean_fixture_passes_deep(self) -> None:
        meta = probe_media(self.fixtures["clean"], check_loudness=True, deep=False)
        report = evaluate_video(meta, platform="reels")
        self.assertEqual(report["errors"], 0, msg=str(report))
        self.assertTrue(meta["faststart"])

    def test_hdr_and_pc_and_no_faststart_detected(self) -> None:
        hdr_rep = evaluate_video(probe_media(self.fixtures["hdr"]), platform="reels")
        self.assertIn("RL301", {i["rule_id"] for i in hdr_rep["issues"]})  # type: ignore[union-attr]

        pc_rep = evaluate_video(probe_media(self.fixtures["pc_range"]), platform="reels")
        self.assertIn("RL302", {i["rule_id"] for i in pc_rep["issues"]})  # type: ignore[union-attr]

        nf_rep = evaluate_video(probe_media(self.fixtures["no_faststart"]), platform="reels")
        self.assertIn("RL401", {i["rule_id"] for i in nf_rep["issues"]})  # type: ignore[union-attr]

    def test_hook_silence_and_black_freeze_detected(self) -> None:
        sil_rep = evaluate_video(probe_media(self.fixtures["hook_silence"], deep=True), platform="reels")
        sil_ids = {i["rule_id"] for i in sil_rep["issues"]}  # type: ignore[union-attr]
        self.assertIn("RL505", sil_ids, msg=str(sil_rep))

        bf_rep = evaluate_video(probe_media(self.fixtures["black_freeze"], deep=True), platform="reels")
        bf_ids = {i["rule_id"] for i in bf_rep["issues"]}  # type: ignore[union-attr]
        self.assertIn("RL601", bf_ids, msg=str(bf_rep))
        self.assertIn("RL602", bf_ids, msg=str(bf_rep))

    def test_fix_two_pass_apply_and_verify_roundtrip(self) -> None:
        out_path = Path(self._td.name) / "fixed_verified.mp4"
        rc = cli_main([
            "fix",
            str(self.fixtures["hook_silence"]),
            "--out",
            str(out_path),
            "--platform",
            "reels",
            "--two-pass",
            "--apply",
            "--verify",
        ])
        self.assertEqual(rc, 0)
        self.assertTrue(out_path.is_file())
        check = evaluate_video(probe_media(out_path, check_loudness=True), platform="reels")
        self.assertEqual(check["errors"], 0, msg=str(check))
        self.assertTrue(check["telemetry"]["faststart"])  # type: ignore[index]
        # Verify explicit BT.709 VUI tagging (setparams + x264-params fix)
        self.assertEqual(check["telemetry"]["color_transfer"], "bt709", msg=str(check))  # type: ignore[index]
        self.assertEqual(check["telemetry"]["color_range"], "tv", msg=str(check))  # type: ignore[index]

    def test_html_report_real_keyframes_and_sarif_cli(self) -> None:
        out_html = Path(self._td.name) / "proof.html"
        rc = cli_main([
            "check",
            str(self.fixtures["black_freeze"]),
            "--platform",
            "reels",
            "--deep",
            "--html-report",
            str(out_html),
            "--format",
            "sarif",
        ])
        self.assertEqual(rc, 0)
        self.assertTrue(out_html.is_file())
        content = out_html.read_text(encoding="utf-8")
        self.assertIn("data:image/jpeg;base64,", content)
        self.assertIn("Black 0.00s", content)
        self.assertIn("Freeze 0.60s", content)

    def test_mcp_proof_report_real_ffmpeg(self) -> None:
        out_html = Path(self._td.name) / "mcp_proof.html"
        reply = handle_rpc_message({
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "proof_report",
                "arguments": {"path": str(self.fixtures["hook_silence"]), "output_html": str(out_html), "platform": "reels"},
            },
        })
        assert reply is not None
        self.assertFalse(reply["result"]["isError"])
        res = json.loads(reply["result"]["content"][0]["text"])
        self.assertGreaterEqual(res["keyframes_embedded"], 1)
        self.assertTrue(out_html.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
