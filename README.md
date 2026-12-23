# Kaggle AI Studio

A standalone local web application for image-to-video jobs using Stability AI Stable Video Diffusion XT (SVD-XT) on a user-approved Kaggle GPU notebook.

## Current implementation

- React + TypeScript + Vite browser UI.
- FastAPI backend with SQLite job history and structured logs.
- Validated JPEG/PNG/WebP source image upload.
- Kaggle CLI account connection check on the backend.
- Live account-specific GPU quota fetched with `kaggle quota --format json`, plus per-job private-image-upload and SVD-XT licence confirmations.
- Private per-job Kaggle input dataset and private GPU kernel.
- SVD-XT image-to-video inference script, 25-frame MP4 export and manifest.
- MP4 verification using output manifest, SHA-256, MP4 container signature and full FFmpeg decode.
- Browser video element and MP4 download link for verified successful jobs.
- Per-job private Kaggle dataset/kernel cleanup after output retrieval.

The Kaggle workflow is implemented in source and covered by CPU-only CI tests. It has **not** been authenticated against the user's Kaggle account or run on a real GPU yet. A real generated MP4 is not claimed until a Kaggle run succeeds.

## Model behaviour and licence

SVD-XT is an image-to-video model. It requires an input image, produces 25 frames at the model's 576 × 1024 image size, and cannot be controlled with text. The optional text field in this app is job metadata only. See the [SVD-XT model card](https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt) and its [Stability AI Community License](https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt/blob/main/LICENSE.md). For commercial use, check Stability AI's current licensing requirements.

## Windows setup (PowerShell)

Clone or open this repository, then run the following from the repository root.

### 1. Backend and Kaggle CLI

In PowerShell window 1:

```powershell
cd apps/api
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt

if (-not (Test-Path ..\..\.env)) {
    Copy-Item ..\..\.env.example ..\..\.env
}
notepad ..\..\.env
```

Set these values in the repository-root `.env` file:

```dotenv
KAGGLE_USERNAME_SLUG=your-kaggle-username
KAGGLE_API_TOKEN=your-kaggle-api-token
KAS_KAGGLE_CLI=kaggle
```

- `KAGGLE_USERNAME_SLUG` is the account's URL username/slug, not the display name.
- Create the token in [Kaggle API settings](https://www.kaggle.com/settings/api).
- Keep the token in this local, git-ignored `.env` file. Never paste it into ChatGPT, a source file, browser storage, or Git.
- Alternatively, run `kaggle auth login` in the same Windows user account that runs the backend. The CLI's saved authentication must be available to that backend process.

Start the API, still from `apps/api`:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --env-file ..\..\.env
```

Open http://127.0.0.1:8000/docs to inspect the local API.

### 2. Browser UI

In PowerShell window 2, from the repository root:

```powershell
cd apps/web
npm install
npm run dev
```

Open http://127.0.0.1:5173.

The Kaggle panel should show **ACCOUNT VERIFIED** only after the backend CLI connection check succeeds. If it says **NOT CONNECTED**, check the backend terminal, username slug, token/OAuth setup, and that the backend was restarted after editing `.env`.

## Run a real SVD-XT job

1. Create a job with a source image. The image is stored locally first; no Kaggle request is made at this step.
2. The Kaggle panel fetches the account's current GPU quota through the authenticated CLI command `kaggle quota --format json`. It displays GPU hours used, remaining, total and quota refresh time.
3. Review the live quota. The app requires at least **3.0 remaining GPU hours** because the worker caps a run at three hours. The backend fetches quota again immediately before submission; the browser cannot override the reported amount.
4. For that job, confirm all three items: review/approval of the live quota, permission to upload the source image/settings to a **private** Kaggle dataset, and acceptance of the SVD-XT model terms.
5. Click **Run on Kaggle** on that job. This explicitly submits a private Kaggle dataset and starts a T4 kernel. Kaggle may still reject the accelerator or run due to account/resource restrictions.
6. Watch the job state, progress and logs in Recent jobs.
7. A video player and **Download MP4** link appear only after the backend has checked the output manifest, SHA-256, MP4 signature and full video decode, then set the job to `succeeded`.

Each submission requires fresh confirmations. The app resets the consent checkboxes after Kaggle accepts a run.

### Privacy and cleanup

The source image and its settings are uploaded only after the per-job private-upload confirmation. The dataset is created without Kaggle's `--public` option, so it defaults to private. After output retrieval, the backend attempts to delete that per-job dataset and private kernel (including remote output). If cleanup cannot be confirmed, the job log displays a warning; review Kaggle Datasets/Notebooks and delete the temporary resources manually.

The original source image remains in local `storage/uploads`, and the verified MP4 is saved under `storage/outputs`. Keep the backend running until the job finishes. The current single-process in-memory worker does not automatically resume a remote job after the local backend process is stopped or restarted.

## Tests

Backend, from `apps/api`:

```powershell
python -m pytest
```

Frontend build, from `apps/web`:

```powershell
npm run build
```

Chromium browser/API tests, from `apps/web`:

```powershell
npx playwright install chromium
npm run test:e2e
```

GitHub Actions runs all three checks on hosted CPU-only runners. CI does not receive Kaggle credentials and never starts GPU inference.

## Safety

- Both development servers bind to loopback.
- Kaggle credentials are backend-only and are not returned by API status/config.
- A run cannot be submitted until the API confirms Kaggle CLI authentication and the user confirms quota, private input upload, and model terms.
- Current GPU quota is fetched from Kaggle's authenticated CLI quota API and checked again immediately before each submission.
- No public deployment is configured. Do not expose this local API publicly without authentication, HTTPS, CSRF protection, rate limiting, persistent job orchestration and a secrets manager.

See `docs/ARCHITECTURE.md`, `docs/API_SPEC.md`, `docs/KAGGLE_WORKFLOW.md`, `docs/TESTING.md`, `STATUS_REPORT.md`, and `PROGRESS.md`.
