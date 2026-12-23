# Kaggle Workflow Research

Reviewed against the official Kaggle CLI kernel command reference, Kaggle GPU guidance, and Diffusers SVD documentation on 2026-12-23.

## Verified CLI operations

The official Kaggle CLI documents these kernel operations:

- `kernels init`: creates a kernel metadata file.
- `kernels push`: uploads notebook/script and metadata, then runs the notebook by default.
- `kernels push --no-run`: saves a new version without executing notebook cells.
- `kernels status`: reports the latest run as running, successful, or failed.
- `kernels output`: downloads files produced by the latest run.
- `kernels files`: lists output files for a kernel.

The default push command is execution-triggering. A future safe source/notebook save action must use `--no-run`. A remote run action must be separate, visibly confirmed, audited, and never invoked by normal job creation.

The current CLI docs list accelerator IDs, but note that some accelerators are restricted to competition participants or Kaggle administrators. The adapter must not hardcode an accelerator as universally available.

## GPU quota and availability

The official Kaggle guidance describes a weekly GPU quota that can vary with demand/resources. The account's current quota is shown in Kaggle account/notebook UI locations, including the notebook list/editor and session management views. A public generic quota figure is not a safe substitute for the current account-specific balance.

The Kaggle CLI kernel command reference does not document a command that returns the user's remaining GPU-hour balance. Therefore this repository does not pretend to query quota through the CLI. Before inference is enabled, the product must either establish a reliable authenticated quota interface or require an explicit user-confirmed account quota check immediately before submission. GPU availability can also involve queueing; remaining quota alone does not guarantee an accelerator is immediately available.

## SVD-XT workflow constraints

Stable Video Diffusion XT is image-to-video, not text-to-video. Its pipeline must receive a conditioning image. The documented SVD-XT checkpoint is designed for 25 frames and the published Diffusers example exports at 7 FPS. Optional text is stored as job notes in the current web/API foundation; it is not a text-conditioning input to SVD-XT. The model cannot be controlled through text. The UI therefore treats notes as metadata rather than a generation prompt.

A future job workflow therefore needs to:
1. Validate and store the user source image.
2. Transfer it to the approved Kaggle input path using a controlled, access-scoped artifact mechanism.
3. Run the SVD-XT Diffusers pipeline only after the quota and approval gates pass.
4. Export frames into MP4.
5. Validate the MP4 container and decodeability (for example with ffprobe) before setting job status to succeeded.
6. Retrieve the validated file and make the browser preview/download endpoints available.

No user image has been uploaded to Kaggle in this milestone.

## Credential handling

Kaggle CLI credentials belong on the backend/worker only. Current CLI authentication supports a server-side `KAGGLE_API_TOKEN`; newer OAuth-based `kaggle auth login` and legacy `KAGGLE_USERNAME` / `KAGGLE_KEY` configurations may also exist depending on the installed CLI version. The CLI documentation describes Kaggle Secrets as the way to expose secrets inside notebook execution; Kaggle Secrets are configured in the Kaggle Notebook Editor. Do not paste tokens into chat, put them in the browser, client environment variables, notebook source, logs, or Git. No credential is configured or used in this milestone.

## References

- Kaggle API documentation: https://www.kaggle.com/docs/api
- Official Kaggle CLI kernel commands: https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
- Kaggle GPU quota guidance: https://www.kaggle.com/docs/efficient-gpu-usage
- Kaggle GPU quota discussion: https://www.kaggle.com/discussions/product-feedback/173129
- Diffusers SVD guide: https://huggingface.co/docs/diffusers/main/en/using-diffusers/svd
- SVD-XT checkpoint: https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt

No Kaggle account was authenticated, no account-specific quota was checked, no notebook was submitted, and no GPU inference was started during this research.
