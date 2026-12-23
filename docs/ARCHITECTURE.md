# Architecture

## Technology

| Layer | Selection | Why |
|---|---|---|
| Browser UI | React + TypeScript + Vite | Mature frontend stack, responsive local workspace and static production build. |
| Backend | FastAPI | Python-native service boundary for Diffusers/Kaggle tooling. |
| Job store | SQLite | Local durable job metadata, state and logs without a database service. |
| Local artifacts | Managed uploads/outputs folders | Generated IDs; no user-controlled paths. |
| Remote compute | Kaggle CLI 2.2.6+ | Official Kaggle dataset and kernel create/status/output operations. |
| Model | Diffusers SVD-XT | Image-conditioned video generation. |

## Local request path

1. Browser uploads a source image and validated SVD-XT settings.
2. FastAPI decodes the image, validates its format, dimensions and byte size.
3. Backend writes the image to `storage/uploads/<job-id>.<ext>`.
4. SQLite stores job metadata and an audit log entry.
5. Job is returned as `awaiting_approval`. No Kaggle operation happens during job creation.

## Approved Kaggle execution path

1. The browser reads the backend's Kaggle CLI/account readiness endpoint.
2. Backend executes `kaggle quota --format json` and returns live GPU hours used/remaining/total and the next quota refresh time.
3. User reviews the displayed account-specific quota and separately confirms quota approval, private source-image transfer and the SVD-XT model terms for that job.
4. Backend fetches the quota again immediately before submission and blocks the run unless the authenticated response reports at least three hours remaining.
5. Worker stages one image and a generated `job.json` in a per-job folder.
6. Worker creates a private Kaggle dataset (the CLI's default; `--public` is not used).
7. Worker creates/updates a private Kaggle script kernel referencing that dataset.
8. Worker explicitly invokes `kaggle kernels push` with the T4 accelerator and a three-hour maximum. This command runs the kernel; it is called only after the per-job approval request.
9. Worker polls dataset/kernel status, then downloads kernel output.
10. Worker verifies the output manifest, job ID, 25 frames, requested FPS, 1024×576 dimensions, byte size, SHA-256 and MP4 file signature. It also runs FFmpeg across the whole video to check decoding.
11. Only after every check passes does SQLite mark the job `succeeded`; the browser then receives the video and download URLs.
12. The worker attempts to delete that job's private Kaggle dataset and private kernel/output. Cleanup failure is recorded as a warning in the job log.

## SVD-XT inference

The Kaggle script:
- reads exactly one input `job.json` and image from `/kaggle/input`;
- EXIF-corrects and resizes/crops the image to 1024×576;
- requires CUDA and does not fall back to CPU;
- loads `stabilityai/stable-video-diffusion-img2vid-xt` in FP16;
- enables model CPU offload, UNet forward chunking and VAE decode chunks of 2 to reduce VRAM;
- generates 25 frames using the seed, motion bucket and FPS micro-conditioning values;
- exports an MP4 and writes a SHA-256 output manifest.

Text notes are never passed as model conditioning. SVD-XT cannot be controlled through text.

## Job lifecycle

- `awaiting_approval`: local job saved; no remote job has been created.
- `submitting`: worker is preparing the private dataset/kernel.
- `queued`: Kaggle input has been uploaded and kernel submission is next.
- `running`: Kaggle kernel has been submitted/executing.
- `downloading`: remote output is being retrieved and checked.
- `succeeded`: verified MP4 is stored locally.
- `failed`: submit, inference, output download, or validation failed.

Progress is a rough phase indicator. It is not a measured GPU percentage.

## Quota and account verification

Kaggle account authentication and live account-specific GPU quota are tested server-side through the CLI. The quota panel displays the `kaggle quota --format json` result. The backend refreshes that result again at submission time and requires at least three remaining hours because the worker caps a run at three hours. Remaining quota does not guarantee that an accelerator is immediately available.

## Storage

- `storage/jobs.sqlite3`: job state and logs.
- `storage/uploads`: user's local source images.
- `storage/outputs`: locally retained, verified MP4 files.
- `storage/kaggle-runs`: temporary per-job CLI staging and downloaded outputs; deleted on success, retained on failures for diagnosis.

The entire storage root is git-ignored.

## Security and operational boundaries

- Backend and Vite development server bind to loopback.
- Kaggle tokens are never returned to the browser, included in the dataset, written to notebook source, or logged.
- The private dataset contains only that job's source image/settings.
- Each job requires fresh quota, private-upload and model-terms consent; consent checkboxes reset after acceptance.
- The single worker processes one job per backend process. Keep the backend running until the job finishes. This initial worker does not automatically resume remote jobs after the local API process is stopped/restarted.
- Do not expose this app publicly until multi-user authentication, HTTPS, CSRF protection, rate limits, durable queue/recovery and managed secrets are implemented.
