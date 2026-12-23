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
- Optional job notes may be empty; notes remain metadata only.
- Missing job/video/download resources return 404.
- Existing SQLite database schema is migrated with the progress column.
- Browser upload/job creation requests from untrusted Origin headers are rejected with 403.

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

GitHub Actions push run 51264260004 on commit 7ee319479f9d6d0bc5e05cb4dcc059a1268278e5:
- Backend: 8 tests passed in 0.51s using Python 3.12.
- Frontend: TypeScript check and Vite production build passed.
- Browser/API E2E: 1 Playwright Chromium test passed in 2.3s.
- All three jobs completed successfully on hosted CPU-only GitHub Actions runners.

## Not yet verified

- Manual browser interaction on the user's Windows PC.
- Kaggle authentication, quota check, notebook submission, and output retrieval.
- SVD-XT inference.
- Generation and integrity/decode validation of a real MP4.
- Playback and download of an SVD-XT-generated MP4.
