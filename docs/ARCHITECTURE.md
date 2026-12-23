# Architecture

## Technology decision

The first implementation uses:

| Layer | Selection | Reason |
|---|---|---|
| Browser UI | React + TypeScript + Vite | Mature ecosystem, fast development server, static production output, easy local hosting. |
| Backend API | FastAPI + Pydantic | Python-native boundary for future Diffusers/Kaggle integration; typed request validation and OpenAPI. |
| Job metadata | SQLite (stdlib sqlite3) | Persistent local history without a database server or additional ORM dependency. |
| Local files | Generated-ID paths under storage/ | Keeps uploads and outputs out of source control; avoids trusting user-supplied file paths. |
| Remote compute | Kaggle CLI adapter (future) | Official Kaggle CLI exposes notebook push, status/log and output operations. It must be separately gated. |
| Video model | Diffusers StableVideoDiffusionPipeline (future) | Official SVD-XT workflow and model checkpoint are documented by Hugging Face. |

Alternatives considered:
- Next.js full-stack: capable, but duplicates the Python runtime needed for model orchestration and does not remove the separate API requirement.
- SvelteKit + FastAPI: smaller UI option, but React has a wider component and maintenance ecosystem for this application.
- FastAPI + SQLite was preferred over a separate Node API or managed database to minimize moving parts and recurring cost.

## Request path

1. Browser uploads a source image and generation settings to FastAPI.
2. Backend checks an optional same-origin browser Origin header, validates model settings, and fully decodes the image to confirm its actual format and pixel dimensions.
3. Backend writes the image under a generated UUID filename.
4. SQLite stores the job and its audit log entry.
5. Job is returned as awaiting_approval. This means it is stored locally only; it is not a Kaggle submission.
6. Future approved execution adapter will update job state, collect notebook logs, retrieve output, verify the MP4, and mark success only after file validation.

## Job lifecycle

Current state:
- awaiting_approval: local job exists; no remote compute action has been initiated.

Planned states:
- submitting: execution request accepted after explicit approval.
- queued: Kaggle accepted the notebook request.
- running: remote notebook is executing.
- downloading: execution finished and output retrieval is in progress.
- succeeded: MP4 has been retrieved and validated.
- failed: execution, retrieval, or validation failed.
- cancelled: cancellation was confirmed.

No automatic transitions beyond awaiting_approval exist in this milestone. Progress is initialized to 0 and cannot be advanced until a future worker adapter is implemented.

The optional prompt field is retained as user notes for job history only. Stable Video Diffusion XT cannot be controlled through text; the source image and image-conditioned motion settings drive the future pipeline.

## Security boundaries

- Backend listens on 127.0.0.1 by default.
- CORS allows only the local Vite development origins by default.
- Browser job-creation POST requests with an Origin header are rejected unless that origin exactly matches the configured allowlist; non-browser clients without an Origin header remain usable for local testing.
- User filenames are never used for filesystem paths.
- Upload size is bounded; accepted image formats are identified by file signatures.
- Job identifiers are generated server-side.
- Secrets are not returned by health/config endpoints and are not logged.
- Future Kaggle credentials must be stored server-side in environment variables or a secret manager. Never use VITE_ variables for secrets.
- Do not expose this local API to a public network until authentication, HTTPS, CSRF strategy, rate limits, and persistent deployment storage are implemented.

## Storage layout

- storage/jobs.sqlite3: job metadata and structured logs.
- storage/uploads/<job-id>.<ext>: validated source images.
- storage/outputs/<job-id>.mp4: reserved for verified MP4 output.

The storage directory is gitignored.

## Kaggle execution safety

The official Kaggle CLI documentation says kernels push executes a notebook by default and supports --no-run to save a version without executing it. A future adapter must never call the default push path during development. Any GPU execution must be gated by an explicit approval action and quota check; this version has no execution adapter and cannot start a Kaggle run.
