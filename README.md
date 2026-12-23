# Kaggle AI Studio

A standalone web-based workspace for managing Kaggle-powered AI video workflows.

## Project boundaries

- This repository is independent of `PS-Ai-SO` and `D:\\KaggleAgent`.
- Do not copy, modify, or delete files, settings, credentials, or deployments from other projects.
- Never commit API keys, Kaggle tokens, cookies, or other secrets.
- Do not submit, push, or execute Kaggle notebooks, or start paid/GPU workloads, without explicit user approval.

## Product direction

Build a web UI with a separate backend for preparing and managing AI video jobs that use Kaggle notebook execution as an explicitly controlled compute option.

Planned capabilities:
- Project and provider configuration
- Notebook/workflow selection and validation
- Job submission only after explicit confirmation
- Job status, progress, logs, and failure reporting
- Output history and downloads

## Initial roadmap

1. Inspect and document requirements, constraints, and available Kaggle interfaces.
2. Compare maintained implementation options and choose a minimal web/backend stack.
3. Define the API contract, job lifecycle, and security model.
4. Implement the first web UI and local backend without triggering Kaggle execution.
5. Add integration tests and document manual verification steps.

## Safety defaults

- No notebook execution by default.
- No automatic Kaggle GPU usage.
- No secret values in logs or browser storage.
- Explicit confirmation before remote actions that consume compute or credits.
