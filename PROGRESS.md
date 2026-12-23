# Progress

## 2026-12-23 — Platform foundation

- Inspected the GitHub repository; initial tree contained only README.md.
- Created feat/local-platform-foundation and kept main untouched.
- Added React/Vite UI, FastAPI backend, SQLite jobs/logs, source-image validation, local job history and browser/API CI.
- Verified initial backend suite, production build and Playwright flow in hosted CPU-only GitHub Actions.

## 2026-12-23 — Kaggle/SVD-XT implementation

- Added Kaggle CLI dependency and backend-only `KAGGLE_API_TOKEN` / `KAGGLE_USERNAME_SLUG` setup.
- Added Kaggle account connection status check using the authenticated CLI.
- Added per-job `POST /jobs/{job_id}/run` endpoint with live GPU quota/private-upload/model-terms gates.
- Added single-job background worker: private input dataset, private kernel, T4 accelerator request, status polling, output download.
- Added `notebooks/svd_xt_inference.py` using Diffusers SVD-XT, FP16, model CPU offload, UNet chunking and decode chunk size 2.
- Added 25-frame MP4 export, JSON manifest and output validation (job, frame count, FPS, dimensions, size, SHA-256, MP4 signature, complete FFmpeg decode).
- Added success-only video/download URLs and per-job private dataset/kernel cleanup attempts.
- Added frontend Kaggle account/quota panel, explicit run button and per-job consent reset.
- Added tests for approval gates, Kaggle CLI status and live GPU quota parsing, private metadata generation, output integrity, MP4 endpoints and UI playback/download wiring.

## Verification

Latest GitHub Actions run **51271466227** on commit `b076f9631691d83c99f658a2891cd859c3598872`:
- Backend: **20 tests passed in 0.56s**.
- Frontend: TypeScript check and Vite production build passed.
- Browser/API: **2 Playwright Chromium tests passed in 3.6s**.
- All three hosted CPU-only jobs passed.

The test suite covers live quota JSON parsing and fail-closed submission gates with mocked account data, MP4 endpoint responses, and browser video/download wiring. No Kaggle credential was available, so no live account authentication, remote notebook, GPU inference or real MP4 generation has been run.

## Remaining runtime acceptance

1. Configure the user's Kaggle CLI token/username slug locally.
2. Verify the real current quota fetched from the Kaggle account CLI endpoint.
3. Run an explicitly approved one-job GPU test.
4. Verify actual MP4 playback/download and remote resource cleanup in that account.

## Environment boundary

The GitHub connector does not access the user's local Windows drives. `D:\\Kaggle-AI-Studio` and other local folders were not inspected or modified. No PS-AI-SO or D:\\KaggleAgent content/credentials were copied.
