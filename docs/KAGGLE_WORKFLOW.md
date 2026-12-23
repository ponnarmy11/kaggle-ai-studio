# Kaggle Workflow Research

Reviewed against Kaggle's official API documentation and the official Kaggle CLI kernel command reference on 2026-12-23.

## Verified CLI operations

The official Kaggle CLI documents these kernel operations:

- kernels init: creates a kernel metadata file.
- kernels push: uploads notebook/script and metadata, then runs the notebook by default.
- kernels push --no-run: saves a new version without executing notebook cells.
- kernels status: reports the latest run as running, successful, or failed.
- kernels output: downloads files produced by the latest run or a selected version.
- kernels files: lists output files for a kernel.

The default push command is execution-triggering. A future safe save/update action must use --no-run. A remote run action must be separate, visibly confirmed, audited, and never invoked by normal job creation.

## Credential handling

Kaggle CLI credentials belong on the backend/worker only. Kaggle's CLI documentation describes Kaggle Secrets as the way to expose secrets inside Kaggle notebook execution; it also notes that Kaggle Secrets are configured in the Kaggle Notebook Editor rather than through the CLI. Do not put Kaggle tokens in the browser, client environment variables, notebook source, logs, or Git.

## Quota gate

This repository has not authenticated to the user's Kaggle account and has not verified its available GPU quota. Do not infer account quota from a generic accelerator list. The integration remains disabled until a reliable account-specific quota check is established and tested.

## References

- Kaggle API entry point: https://www.kaggle.com/docs/api
- Official CLI kernel commands: https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
- Diffusers SVD guide: https://huggingface.co/docs/diffusers/main/en/using-diffusers/svd
- SVD-XT checkpoint: https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt

No notebook was submitted, no Kaggle account was accessed, and no GPU inference was started during this research.
