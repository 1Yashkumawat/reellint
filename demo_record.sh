#!/usr/bin/env bash
# Reproducible 25-second demo generator for reellint v1.0.0 (zero external media required).
# Generates a realistic broken vertical clip (HDR PQ + leading silence + quiet audio + no faststart),
# lints it with an HTML UI-chrome proof report, fixes it with 2-pass loudnorm, and verifies PASS.
set -euo pipefail

OUT_DIR="${1:-./demo_out}"
mkdir -p "$OUT_DIR"

FFMPEG="${REELLINT_FFMPEG:-ffmpeg}"
if ! command -v "$FFMPEG" >/dev/null 2>&1 && [ ! -x "$FFMPEG" ]; then
  echo "FFmpeg not found. Install ffmpeg or set REELLINT_FFMPEG=/path/to/ffmpeg" >&2
  exit 1
fi

BROKEN="$OUT_DIR/broken_iphone_reel.mp4"
FIXED="$OUT_DIR/fixed_ready_to_post.mp4"
REPORT="$OUT_DIR/qa_proof.html"

echo "==> 1) Creating synthetic broken vertical Reel (HDR PQ + 1s dead-air + quiet audio + no faststart)..."
"$FFMPEG" -y -hide_banner -loglevel error \
  -f lavfi -i "testsrc2=size=1080x1920:rate=30:duration=4" \
  -f lavfi -i "anullsrc=r=48000:cl=mono:d=1.0" \
  -f lavfi -i "sine=frequency=440:sample_rate=48000:duration=3.0" \
  -filter_complex "[1:a][2:a]concat=n=2:v=0:a=1,volume=-18dB[a]" \
  -map 0:v -map "[a]" \
  -vf "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc:range=tv" \
  -c:v libx264 -preset ultrafast -crf 26 -pix_fmt yuv420p \
  -x264-params "colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:fullrange=off" \
  -c:a aac -b:a 96k -ar 48000 "$BROKEN"

echo ""
echo "==> 2) Running reellint check --deep --html-report ..."
python3 -m reellint check "$BROKEN" --platform reels --deep --html-report "$REPORT" || true

echo ""
echo "==> 3) Running reellint fix --two-pass --apply --verify ..."
python3 -m reellint fix "$BROKEN" --platform reels --two-pass --out "$FIXED" --apply --verify

echo ""
echo "Demo artifacts ready in: $OUT_DIR"
echo "  Broken clip : $BROKEN"
echo "  HTML Proof  : $REPORT"
echo "  Fixed clip  : $FIXED"
