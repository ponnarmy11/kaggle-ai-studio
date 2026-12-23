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

Current test coverage:
- Health/config responses confirm remote execution is disabled.
- Valid PNG upload creates a local awaiting_approval job with progress=0.
- Upload is persisted and appears in history/detail.
- Job log endpoint returns the local-only audit entry.
- Invalid image bytes and mismatched content type are rejected.
- Blank prompts are rejected.
- Missing job/video/download resources return 404.
- Existing SQLite database schema is migrated with the progress column.

## Frontend

Node.js 22.12+ is required by the Vite 8 toolchain.

```powershell
cd apps/web
npm install
npm run build
```

The build script runs TypeScript checking before Vite production bundling.

## Browser/API end-to-end test

The Playwright test starts a real local FastAPI process and the Vite development server, launches Chromium, uploads a generated PNG fixture through the UI, creates a local job, and reads its job log.

Install Chromium once:

```powershell
cd apps/web
npx playwright install chromium
npm run test:e2e
```

The test uses a temporary .e2e-storage directory and never connects to Kaggle. It is also part of the CPU-only GitHub Actions workflow.

## Manual local integration

1. Start FastAPI on 127.0.0.1:8000.
2. Start Vite on 127.0.0.1:5173.
3. Open the UI and verify the API connection indicator.
4. Upload a real JPEG/PNG/WebP and create a local job.
5. Confirm the job appears in history in awaiting_approval state, with logs and progress at 0.
6. Confirm no Kaggle notebook is submitted and no MP4 is shown for a job without verified output.
7. Verify API docs at http://127.0.0.1:8000/docs.

## Verified hosted CI

GitHub Actions run 51263276747 on commit e053b16e015fa075e30c53236e4df24a439966a6:
- Backend: 7 passed using Python 3.12 and httpx2.
- Frontend: TypeScript check and Vite 8.4.5 production build passed using Node 22.
- Browser/API E2E: 1 Playwright Chromium test passed in 3.1s.
- All three jobs completed successfully.
- npm audit: 0 vulnerabilities.

The run was triggered by a push and used hosted CPU-only GitHub Actions runners.

## Not yet verified

The connector does not expose the user's Windows shell/filesystem, and the execution container could not resolve github.com during a local clone attempt. Manual local browser interaction, Kaggle integration, SVD-XT inference, and real MP4 integrity/playback/download remain untested. The automated Playwright browser/API test passed in GitHub Actions run 51263276747 on commit e053b16e015fa075e30c53236e4df24a439966a6. Result: 1 passed in 3.1s. It opened the UI in Chromium, confirmed the API connection, uploaded a PNG, created a local job, checked the history/status, and read the job log.
