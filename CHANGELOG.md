# Changelog

## Unreleased — foundation branch

- Added standalone React/Vite/TypeScript browser workspace.
- Added FastAPI backend and local SQLite job metadata/logs.
- Added validated JPEG/PNG/WebP uploads with size and pixel-count limits.
- Added local job create/list/detail/log endpoints and initial progress metadata.
- Added job history with inline logs and conditional MP4 preview/download UI.
- Added output route guards requiring succeeded status and an output .mp4 file inside the managed outputs directory.
- Added architecture, API, testing, and Kaggle CLI safety documentation.
- Added CPU-only GitHub Actions; backend 7-test suite and frontend TypeScript/production build passed on commit 34f5e3f.
- Added a Playwright Chromium end-to-end test for UI/API connection, image upload, local job creation, history and logs.
- Updated test client transport to httpx2 and Actions to current Node 24-compatible releases.
- Kaggle remote execution, SVD-XT inference, and real MP4 production are not implemented.
