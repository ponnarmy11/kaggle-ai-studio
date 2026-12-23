# API Specification

Base path: `/api/v1`.

The API listens on loopback during local development. Kaggle access is separately approval-gated.

## GET /health

Returns API health and execution policy:
- `execution_enabled: true`: a gated Kaggle execution path is implemented.
- `automatic_execution: false`: creating a job never runs it automatically.
- `manual_approval_required: true`: a separate per-job run request is required.

## GET /config

Returns non-secret browser configuration, including the model ID, accepted image formats, source-image requirement, upload limit, three-hour maximum run time and approval policy. It never returns credentials.

## GET /providers/kaggle/status

Checks whether:
- the Kaggle CLI is available in the backend environment,
- `KAGGLE_USERNAME_SLUG` is configured and syntactically valid,
- the CLI can run an authenticated `kernels list --mine` request,
- `kaggle quota --format json` returns the current GPU quota.

Returns account readiness, CLI version, configured username slug, GPU used/remaining/total hours and quota refresh timestamp. No token or secret is returned. The frontend only displays the structured quota result; it does not accept a user-supplied replacement value.

The quota command is an account-specific authenticated API query, not a fixed public quota assumption. If Kaggle returns no GPU quota or the command fails, provider readiness is false and runs remain blocked.

## POST /jobs

Content type: `multipart/form-data`.

Fields:
- `source_image`: required fully decodable JPEG, PNG or WebP; max 10 MiB and 40 million pixels.
- `prompt`: optional 0–500 character user note. It is metadata only; SVD-XT is not text-controlled.
- `seed`: optional integer, default 42.
- `motion_bucket_id`: optional integer, 1–255; default 127.
- `fps`: optional integer, 1–30; default 7.

The backend verifies the actual image data, not just the extension/MIME header. The new job is saved locally with status `awaiting_approval` and progress 0. This endpoint does not contact Kaggle.

## POST /jobs/{job_id}/run

Starts one separately approved Kaggle run. Request body:

```json
{
  "quota_confirmed": true,
  "private_upload_confirmed": true,
  "model_terms_confirmed": true
}
```

Requirements:
- job exists and is still `awaiting_approval`;
- source image still exists in the managed local uploads folder;
- the account reports a ready/authenticated Kaggle CLI and a live GPU quota response;
- the freshly fetched `gpu_quota_remaining_hours` is at least 3.0;
- all three per-job confirmations are true;
- the local single-job worker is not already occupied.

Returns `202 Accepted` with the updated job when the background worker accepts it.

Possible errors:
- 403: request Origin is not in the configured local allowlist.
- 404: job not found.
- 409: job is not in a submittable state or the local worker is busy.
- 422: insufficient live quota or missing confirmation.
- 503: Kaggle CLI/account authentication is not ready.

## Job history and logs

- `GET /jobs?limit=20`: newest jobs, limit 1–100.
- `GET /jobs/{job_id}`: one job.
- `GET /jobs/{job_id}/logs`: structured local and Kaggle CLI logs.

A worker updates status/progress through `submitting`, `queued`, `running`, `downloading`, then `succeeded` or `failed`. The progress figure is an approximate phase indicator, not a measured GPU progress percentage.

## MP4 output

- `GET /jobs/{job_id}/video`: streams the verified output as `video/mp4` with inline disposition.
- `GET /jobs/{job_id}/download`: downloads the verified output as an attachment.

Both routes return 404 unless the job is `succeeded` and an MP4 file exists in the managed outputs directory. A job is not marked successful until the worker verifies the Kaggle manifest, job ID, expected 25 frames, selected FPS, 1024×576 dimensions, file size, SHA-256, MP4 container signature, and a full FFmpeg decode.

## Error format

FastAPI validation errors use 422. Unsupported or invalid image data uses 415. Oversized uploads use 413. Missing resources use 404.

## Security boundaries

- Kaggle credentials are read only by the backend process.
- Browser job creation and run requests with an Origin header must match the configured CORS allowlist.
- Only one Kaggle job runs per backend process.
- This local app is not a public multi-user service. Public deployment requires authentication, HTTPS, CSRF protection, rate limiting, durable worker/queue recovery and secret management.
