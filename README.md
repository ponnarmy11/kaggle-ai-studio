# Kaggle AI Studio

A standalone browser application for preparing and managing image-to-video jobs, with Kaggle GPU execution as a separately approved compute provider.

## Project boundaries

This repository is independent. It does not depend on PS-AI-SO or D:\\KaggleAgent. No unrelated project files, credentials, configurations, or deployments are imported.

## Current capabilities

- React + TypeScript web workspace (foundation in progress).
- FastAPI backend with persistent SQLite job metadata.
- Local-safe job creation and history.
- Source-image upload validation and local storage.
- Explicitly disabled remote execution by default.
- Kaggle execution and SVD-XT inference are not yet connected.

## SVD-XT input requirement

Stable Video Diffusion XT is an image-to-video model. A source image is required; a text prompt alone is not sufficient. The official model workflow generates 25 frames at 576 × 1024. Review the model licence and intended-use terms before distribution or commercial use.

## Quick start

### Backend (PowerShell)

    cd apps/api
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements-dev.txt
    uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

### Frontend (a second PowerShell window)

    cd apps/web
    npm install
    npm run dev

Open http://127.0.0.1:5173. The Vite development server proxies /api requests to the loopback FastAPI server.

### Tests

From apps/api:

    python -m pytest

The frontend production/type check is:

    cd apps/web
    npm run build

## Safety

- The API binds to loopback by default.
- Creating a job only stores its input and metadata locally.
- No Kaggle notebook is submitted or executed.
- No GPU workload starts from this version.
- Kaggle credentials must remain server-side and must never be placed in frontend code, browser storage, or logs.
- Remote execution, paid services, and public deployment require explicit approval.

See docs/ARCHITECTURE.md, docs/API_SPEC.md, docs/TESTING.md, STATUS_REPORT.md, and PROGRESS.md.
