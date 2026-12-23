# Testing

## Backend

Run from Windows PowerShell:

```powershell
cd apps/api
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest
```

Tests use a temporary SQLite database and temporary upload directory. They do not connect to Kaggle and do not load SVD-XT weights.

Coverage:
- Health/config responses confirm remote execution is disabled.
- Valid PNG upload creates a local awaiting_approval job with progress=0.
- Upload is persisted and appears in history/detail.
- Job log endpoint returns the local-only audit entry.
- Invalid image bytes and mismatched content type are rejected.
- Blank prompts are rejected.
- Missing job/video/download resources return 404.
- Existing SQLite database schema is migrated with the progress column.
- Browser upload/job creation requests from untrusted Origin headers are rejected.

## Frontend

Node.js 22.12+ is required by the Vite 8 toolchain.

```powershell
cd apps/web
npm install
npm run build
```

The build script runs TypeScript checking before Vite production bundling.

## Browser/API end-to-end test

The Playwright test starts a local FastAPI process and the Vite development server, launches Chromium, uploads a PNG fixture through the UI, creates a local job, verifies its history/status, and reads its job log.

```powershell
cd apps/web
npx playwright install chromium
npm run test:e2e
```

The test uses a temporary .e2e-storage directory and never connects to Kaggle.

## Verified hosted CI

GitHub Actions push run 51263276747 on commit e053b16e015fa075e30c53236e4df24a439966a6:
- Backend: 7 tests passed using Python 3.12 and httpx2.
- Frontend: TypeScript check and Vite 8.4.5 production build passed using Node 22.
- Browser/API E2E: 1 Playwright Chromium test passed in 3.1s.
- All three jobs completed successfully.
- npm audit: 0 vulnerabilities.

These were hosted CPU-only GitHub Actions checks.

## Not yet verified

- Manual browser interaction on the user's Windows PC.
- Kaggle authentication, quota check, notebook execution, and output retrieval.
- SVD-XT inference.
- Generation and integrity/decode validation of a real MP4.
- Playback and download of an SVD-XT-generated MP4.
