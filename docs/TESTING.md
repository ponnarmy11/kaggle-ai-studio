# Testing

## Backend

PowerShell:

    cd apps/api
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements-dev.txt
    python -m pytest

The tests use a temporary SQLite database and temporary upload directory. They do not connect to Kaggle and do not load SVD-XT weights.

Coverage in this milestone:
- Health/config report remote execution disabled.
- Valid source-image upload creates an awaiting_approval job.
- Job history and log retrieval.
- Unsupported image signatures are rejected.
- Empty prompts are rejected.

## Frontend

    cd apps/web
    npm install
    npm run build

The build runs TypeScript checking before Vite production bundling.

## Manual local integration

1. Start FastAPI on 127.0.0.1:8000.
2. Start Vite on 127.0.0.1:5173.
3. Open the UI and verify the API connection indicator.
4. Upload a small JPEG/PNG/WebP and create a local job.
5. Confirm that the job appears in history with awaiting_approval.
6. Confirm no Kaggle notebook is submitted and no output video is advertised.
7. Verify the API docs at http://127.0.0.1:8000/docs.

## Explicitly not verified here

No local Windows shell is attached to the GitHub repository connector. Therefore package installation, pytest, npm build, browser rendering, and MP4 integrity checks have not been run by this integration.
