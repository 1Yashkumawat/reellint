# Contributing to reellint

1. Keep the core package **zero external Python dependencies** (Python 3.9+ stdlib only; `ffprobe`/`ffmpeg` must remain optional with clean degradation).
2. Add or update unit tests in `tests/test_reellint.py` for every new lint rule or platform spec.
3. Run `python3 -m unittest discover -s tests -v` before opening a PR.
