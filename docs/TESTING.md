# Testing

## Backend (Windows PowerShell)

From the repository root:

```powershell
cd apps/api
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest
```

Backend tests use a temporary SQLite database and do not authenticate to Kaggle or load SVD-XT weights.

Coverage includes:
- local job creation, detail, history and logs;
- image decoding, MIME/signature checks, upload limits and invalid inputs;
- SQLite schema migrations;
- same-origin request protection;
- Kaggle readiness and credential redaction;
- parsing of the Kaggle CLI's structured live GPU quota response;
- live quota threshold and three explicit per-job approvals;
- authenticated-provider gate before run submission;
- Kaggle CLI status parser;
- private dataset/kernel metadata generation;
- MP4 manifest, size, SHA-256 and container-signature validation;
- local MP4 stream/download response headers and contents;
- approved run endpoint delegation using a fake runner (no remote execution).

## Frontend build

From `apps/web`:

```powershell
npm install
npm run build
```

This runs TypeScript checking before Vite production bundling.

## Browser/API E2E

From `apps/web`:

```powershell
npx playwright install chromium
npm run test:e2e
```

Playwright tests:
- open the actual React UI with a local FastAPI process;
- upload a PNG and create a local job;
- verify its status/history/logs and that Run on Kaggle remains disabled when the account is not configured;
- use a synthetic API fixture to verify the MP4 player and download link are exposed for a job already marked as verified.

The synthetic MP4 fixture tests browser/API wiring only. It is not a real SVD-XT-generated video and is not used to claim actual video decoding.

## Hosted CI

GitHub Actions runs:
- Python backend compile + pytest;
- frontend TypeScript + production build;
- Chromium browser/API tests.

CI uses CPU-only hosted runners and no Kaggle credentials. It never submits or executes a Kaggle notebook and does not incur GPU usage.

## Manual Kaggle acceptance test (requires the user's own account)

1. Add `KAGGLE_USERNAME_SLUG` and `KAGGLE_API_TOKEN` to the local git-ignored `.env`, or use `kaggle auth login` in the backend's Windows user account.
2. Start backend and frontend as documented in the README.
3. Confirm the UI reports Kaggle account verified.
4. Confirm the Kaggle panel displays the live GPU used/remaining/total hours and refresh time returned by `kaggle quota --format json`.
5. Create a source-image job and provide the three per-job confirmations.
6. Run one test job on Kaggle. Confirm the backend refreshed quota before submission, then verify job transitions, logs, output retrieval and cleanup.
7. Check the final local MP4 with a browser and download it. Confirm the worker logs report full FFmpeg decode success.

This manual acceptance test has not yet been run in this session: no Kaggle credential or account quota was available.
