# Kaggle AI Studio

A standalone browser application for preparing and managing image-to-video jobs, with Kaggle GPU execution as a separately approved compute provider.

## Project boundaries

This repository is independent. It does not depend on PS-AI-SO or D:\\KaggleAgent. No unrelated project files, credentials, configurations, or deployments are imported.

## Current milestone

- Responsive React + TypeScript + Vite studio UI.
- FastAPI backend with persistent SQLite job metadata and logs.
- Local-only job creation with decoded JPEG/PNG/WebP source-image validation.
- Job history, log viewing, and an MP4 preview/download UI when a verified output exists.
- Remote execution is disabled. This version does not generate an MP4.
- Kaggle integration and SVD-XT inference are not yet implemented.

## SVD-XT input requirement

Stable Video Diffusion XT is an image-to-video model. A source image is required; a text prompt alone is not sufficient, and the model cannot be controlled through text. The official model workflow generates 25 frames at 576 × 1024. Optional text notes are stored only as job metadata and are not sent to the model. The UI labels this limitation explicitly. Review the model licence and intended-use terms before distribution or commercial use.

## Quick start (Windows PowerShell)

Open PowerShell in the repository root.

### Backend

```powershell
cd apps/api
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
if (-not (Test-Path ..\..\.env)) { Copy-Item ..\..\.env.example ..\..\.env }
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --env-file ..\..\.env
```

### Frontend (a second PowerShell window)

```powershell
cd apps/web
npm install
npm run dev
```

Open http://127.0.0.1:5173. The Vite development server proxies /api requests to the loopback FastAPI server.

### Tests

Backend, from apps/api:

```powershell
python -m pytest
```

Frontend, from apps/web:

```powershell
npm run build
```

Browser/API end-to-end, from apps/web:

```powershell
npx playwright install chromium
npm run test:e2e
```

## Safety

- The API and Vite development server bind to loopback.
- Creating a job stores its source image and metadata locally; it does not queue a Kaggle job.
- No Kaggle notebook is submitted or executed.
- No GPU workload starts from this version.
- Kaggle credentials, when integrated in a future backend adapter, must remain server-side and must never be placed in frontend code, browser storage, notebook source, or logs.
- Remote execution, paid services, and public deployment require explicit approval.

See docs/ARCHITECTURE.md, docs/API_SPEC.md, docs/TESTING.md, docs/KAGGLE_WORKFLOW.md, STATUS_REPORT.md, and PROGRESS.md.
