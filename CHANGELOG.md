# Changelog

## Unreleased — Kaggle integration branch

- Added Kaggle CLI dependency and backend-only token/owner-slug configuration.
- Added account connection check and per-job run endpoint.
- Added live account GPU quota retrieval via `kaggle quota --format json` plus private-upload and model-terms approval gates.
- Added private per-job Kaggle dataset/kernel staging, T4 run request, status polling and output retrieval.
- Added SVD-XT 25-frame inference script with FP16/offload/chunked decoding.
- Added output manifest, size, SHA-256, MP4 signature and full FFmpeg decode verification.
- Added cleanup attempts for per-job private dataset/kernel and remote output.
- Added UI connection/quota panel and per-job Run on Kaggle action.
- Added browser video element/MP4 download flow for verified outputs.
- Added backend and browser tests for live quota parsing, approval gates, resource metadata, MP4 endpoints and player/download wiring.
- Real Kaggle account authentication, account-specific GPU quota, GPU inference and a real generated MP4 remain unverified pending the user's local credentials and approval.
