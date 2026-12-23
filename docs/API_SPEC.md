# API Specification

Base path: /api/v1

All current endpoints are local-only and do not trigger Kaggle execution.

## GET /health

Returns service availability, configured provider state, and whether remote execution is enabled.

## GET /config

Returns safe client configuration:
- model identifier
- source-image requirement
- allowed image MIME types
- maximum upload size
- execution_enabled (false in this milestone)

No credentials or environment secret values are returned.

## POST /jobs

Content type: multipart/form-data

Fields:
- prompt: optional string, 0–500 characters; stored as user notes only. The SVD-XT model is not controllable through text, so this field is not passed to the model.
- source_image: required, fully decodable JPEG, PNG, or WebP image; maximum 10 MiB and 40 million pixels.
- seed: optional integer, default 42.
- motion_bucket_id: optional integer, 1–255; default 127.
- fps: optional integer, 1–30; default 7.

The backend checks the image's actual format and decodability; it does not trust the supplied filename or MIME header alone.

Response: 201 Created with the job resource, including progress=0. Initial state is awaiting_approval. This means local storage only, not Kaggle queueing. Progress remains zero until a future worker integration updates it.

## GET /jobs?limit=20

Returns newest local jobs first. limit is 1–100.

## GET /jobs/{job_id}

Returns one job or 404.

## GET /jobs/{job_id}/logs

Returns structured log entries for the job or 404.

## GET /jobs/{job_id}/video

Streams the MP4 only when the job status is succeeded and an .mp4 file is registered inside the local outputs directory. Returns 404 otherwise. This milestone does not generate or register output files.

## GET /jobs/{job_id}/download

Downloads the MP4 only when the job status is succeeded and an .mp4 file is registered inside the local outputs directory. Returns 404 otherwise. This milestone does not generate or register output files.

## Error format

FastAPI validation errors use 422. Missing jobs/files use 404. Invalid image data, unsupported image formats, or mismatched content type use 415. Uploads exceeding the configured limit use 413.

## Not yet exposed

There is deliberately no endpoint to submit, execute, or approve a Kaggle notebook in this milestone. Such an endpoint will be added only after the provider adapter, quota policy, audit logging, and explicit approval workflow are implemented.
