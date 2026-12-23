# Kaggle and SVD-XT workflow

Reviewed against the official Kaggle CLI 2.2.6+ documentation and current Hugging Face Diffusers SVD guidance on 2026-12-23.

## Authentication

The backend uses the official Kaggle CLI. Current CLI authentication supports a server-side `KAGGLE_API_TOKEN` or the interactive `kaggle auth login` flow. The account URL slug is separately configured as `KAGGLE_USERNAME_SLUG`, because it is used to name per-job Kaggle datasets and kernels.

The app checks `kaggle --version`, an authenticated `kaggle kernels list --mine` request, and `kaggle quota --format json` for live GPU quota. It does not expose or log credentials. Configure auth in the backend process only; never put tokens in Vite variables, browser storage, dataset files, notebooks, logs or Git.

## Private input dataset

The worker stages a generated source image filename plus a JSON settings file and dataset metadata. It calls `kaggle datasets create` without the `--public` flag, because the official CLI's default is private. It then checks dataset creation status before attaching the dataset to a kernel.

After output retrieval/validation, the worker attempts:
- `kaggle kernels delete <kernel> --yes`;
- `kaggle datasets delete <dataset> --yes`.

If either deletion fails, a warning is saved in the job logs. Check Kaggle Notebooks/Datasets and remove the temporary per-job resources manually. The local original upload remains in the app's local storage; the verified MP4 remains in local outputs.

## Run approval and quota

The current Kaggle CLI exposes the account-specific weekly GPU/TPU quota through `kaggle quota --format json`. The backend runs this command after authentication and parses the GPU row's used, remaining, total and refresh time. It refreshes quota again immediately before each run submission. A missing/malformed quota response blocks the run; the browser cannot submit its own quota figure.

The UI asks the user to:
1. review the live account-specific GPU quota displayed by the backend;
2. confirm that the reported quota is sufficient for this run;
3. explicitly allow this job's source image/settings to be uploaded to a private Kaggle dataset;
4. accept the SVD-XT model licence/use terms.

The backend requires at least 3.0 hours because it sets a three-hour kernel timeout. This is a local app safety threshold, not a claim about Kaggle's weekly quota policy. Quota remaining alone does not guarantee that the selected accelerator is immediately available.

## Notebook execution

The worker uses the official CLI commands:
- `kaggle datasets create` and `kaggle datasets status`;
- `kaggle kernels push --accelerator NvidiaTeslaT4 --timeout 10800`;
- `kaggle kernels status`;
- `kaggle kernels output`;
- cleanup commands noted above.

Important: `kernels push` executes the kernel by default. In this application it is called only from the distinct per-job run endpoint after all user confirmations and backend account readiness checks. Creating a local job or refreshing the browser never executes a notebook. A future source-only save operation must use `--no-run`.

The T4 accelerator is a requested accelerator, not a guarantee that Kaggle will allocate it. Kaggle may reject the run or have no available accelerator.

## SVD-XT model behaviour

The official SVD-XT checkpoint is an image-to-video model that generates 25 frames from a conditioning image at 576×1024. It cannot be controlled through text. The app's optional text is stored only as local job notes; it is not sent to the model.

The script uses:
- FP16 weights;
- model CPU offload;
- UNet forward chunking;
- `decode_chunk_size=2`;
- the requested seed, motion bucket and FPS micro-conditioning.

These memory settings follow the official Diffusers SVD guide; they reduce VRAM use but do not guarantee a run on every Kaggle accelerator or account.

## MP4 validation

Before a job is marked successful, the backend checks:
1. exactly one output MP4 and one manifest exist;
2. manifest job ID and success state match;
3. frame count is 25, FPS matches the request and dimensions are 1024×576;
4. file size and SHA-256 match the manifest;
5. the MP4 container has an `ftyp` signature;
6. FFmpeg successfully decodes the entire file.

Only then does the backend set the managed output path and the browser exposes the video player/download link.

## Official references

- Kaggle CLI installation/authentication: https://github.com/Kaggle/kaggle-cli
- Official kernel commands: https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
- Official dataset commands: https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md
- Kaggle API: https://www.kaggle.com/docs/api
- Kaggle GPU usage/quota guidance: https://www.kaggle.com/docs/efficient-gpu-usage
- Stable Video Diffusion Diffusers guide: https://huggingface.co/docs/diffusers/main/en/using-diffusers/svd
- SVD-XT model card: https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt
- Stability AI Community License: https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt/blob/main/LICENSE.md

## Verification boundary

Source code and CPU-only tests cover the CLI orchestration logic, confirmation gates, private resource metadata and MP4 validation. The quota parser and live quota gate are covered by mocked CPU tests. No Kaggle account credential, real account-specific quota response, GPU run or real generated MP4 has been used in this development session. A real end-to-end Kaggle run remains pending until the user configures the backend credential and confirms their current account quota.
