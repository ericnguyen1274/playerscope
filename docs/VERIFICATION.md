# Verification

Run and passing:
- `scripts/test.sh`: 34 tests (schema, security, statistics, API permissions, movement maths, reports,
  upload, job queue, track mapping, review, shot maps, photo upload, provider search and import, profile update, season statistics, career history, league results).
- `scripts/e2e.cjs` in headless Chromium, desktop and 390px width.

NOT run:
- Calls to the real openfootball, API-Football and TheSportsDB services. Search and import are tested against a local stand-in
  with invented players; response shapes may differ.
- YOLO11 / ByteTrack inference. Ultralytics, PyTorch and model weights were unavailable. Video tests use a
  stand-in detector (`backend/tests/fake_worker.py`) with invented boxes.
- Docker image builds and containers, Windows or macOS, Firefox or Safari.
- The optional language-model report (no API key).
