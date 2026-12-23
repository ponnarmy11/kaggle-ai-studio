# Changelog

## Unreleased — foundation branch

- Added standalone React/Vite/TypeScript browser workspace.
- Added FastAPI backend and local SQLite job metadata/logs.
- Added validated JPEG/PNG/WebP uploads with size and pixel-count limits.
- Added same-origin Origin-header validation for browser job creation.
- Added local job create/list/detail/log endpoints and initial progress metadata.
- Added job history with inline logs and conditional MP4 preview/download UI.
- Added output route guards requiring a succeeded job and an .mp4 file inside managed outputs.
- Added Playwright Chromium end-to-end coverage for API connection, PNG upload, job creation, history and logs.
- Added CPU-only GitHub Actions; backend 8-test suite, frontend TypeScript/production build, and browser/API E2E passed on commit 7ee3194.
- Added architecture, API, testing, and Kaggle CLI safety documentation.
- Updated test client transport to httpx2 and Actions to current Node 24-compatible releases.
- Kaggle remote execution, SVD-XT inference, and real MP4 production are not implemented.
