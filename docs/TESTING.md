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

## Manual local integration

1. Start FastAPI on 127.0.0.1:8000.
2. Start Vite on 127.0.0.1:5173.
3. Open the UI and verify the API connection indicator.
4. Upload a real JPEG/PNG/WebP and create a local job.
5. Confirm the job appears in history in awaiting_approval state, with logs and progress at 0.
6. Confirm no Kaggle notebook is submitted and no MP4 is shown for a job without verified output.
7. Verify API docs at http://127.0.0.1:8000/docs.

## Verified hosted CI

GitHub Actions run 51262740180 on commit 34f5e3f613805aa1f923f433c8b0770d51510775:
- Backend: 7 passed in 0.41s using Python 3.12 and httpx2.
- Frontend: TypeScript check and Vite production build passed using Node 22.
- npm audit: 0 vulnerabilities.

Pull request run 51262743828 also reports both jobs successful.

## Not yet verified

The connector does not expose the user's Windows shell/filesystem, and the execution container could not resolve github.com during a local clone attempt. Manual local browser interaction, full UI/API E2E, Kaggle integration, SVD-XT inference, and real MP4 integrity/playback/download remain untested.
