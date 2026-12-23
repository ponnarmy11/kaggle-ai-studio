from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

MODEL_ID = "stabilityai/stable-video-diffusion-img2vid-xt"
MAX_RUN_HOURS = 3.0
MAX_RUN_SECONDS = int(MAX_RUN_HOURS * 3600)
POLL_SECONDS = 20


def parse_kernel_status(output: str) -> str | None:
    value = output.upper()
    if any(x in value for x in ("KERNELWORKERSTATUS.COMPLETE", "STATUS.COMPLETE", "SUCCEEDED")):
        return "succeeded"
    if any(x in value for x in ("KERNELWORKERSTATUS.ERROR", "STATUS.ERROR", "FAILED", "ERRORED")):
        return "failed"
    if any(x in value for x in ("RUNNING", "QUEUED", "SCHEDULED", "SUBMITTED")):
        return "running"
    return None


def _hours(value: Any) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*h\s*", value, re.IGNORECASE)
    if not match:
        return None
    result = float(match.group(1))
    return result if math.isfinite(result) else None


def parse_kaggle_quota(output: str) -> dict[str, Any] | None:
    """Parse structured output from the Kaggle quota command."""
    try:
        payload = json.loads(output)
    except (json.JSONDecodeError, TypeError):
        return None
    if isinstance(payload, dict):
        rows = payload.get("items") or payload.get("data") or [payload]
    elif isinstance(payload, list):
        rows = payload
    else:
        return None
    if not isinstance(rows, list):
        return None
    gpu = next(
        (row for row in rows if isinstance(row, dict) and str(row.get("resource", "")).upper() == "GPU"),
        None,
    )
    if gpu is None:
        return None
    remaining = _hours(gpu.get("remaining"))
    used = _hours(gpu.get("used"))
    total = _hours(gpu.get("total"))
    if remaining is None or used is None or total is None:
        return None
    return {
        "gpu_quota_remaining_hours": remaining,
        "gpu_quota_used_hours": used,
        "gpu_quota_total_hours": total,
        "quota_refresh_at": gpu.get("refreshAt") or gpu.get("refresh_at"),
    }


def validate_run_confirmation(
    quota_remaining_hours: float,
    quota_confirmed: bool,
    private_upload_confirmed: bool,
    model_terms_confirmed: bool,
) -> str | None:
    if not math.isfinite(quota_remaining_hours) or quota_remaining_hours < MAX_RUN_HOURS:
        return f"At least {MAX_RUN_HOURS:.0f} hours of remaining Kaggle GPU quota must be confirmed."
    if not quota_confirmed:
        return "Confirm that the current account quota was checked in Kaggle."
    if not private_upload_confirmed:
        return "Confirm that the source image may be uploaded to a private Kaggle dataset."
    if not model_terms_confirmed:
        return "Confirm acceptance of the SVD-XT model terms."
    return None


class KaggleRunner:
    """Single-job worker backed by the official Kaggle CLI.

    Kaggle credentials are inherited from the backend environment only.
    They are never written into notebook files, job metadata or browser JSON.
    """

    def __init__(self, store: Any, data_dir: Path):
        self.store = store
        self.data_dir = data_dir.resolve()
        self.work_dir = self.data_dir / "kaggle-runs"
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.cli = os.getenv("KAS_KAGGLE_CLI", "kaggle")
        self.username = (
            os.getenv("KAGGLE_USERNAME_SLUG") or os.getenv("KAGGLE_USERNAME") or ""
        ).strip().lower()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kaggle-svd")
        self._guard = threading.Lock()
        self._active_job_id: str | None = None

    def status(self) -> dict[str, Any]:
        cli_path = shutil.which(self.cli)
        if not cli_path and Path(self.cli).is_file():
            cli_path = str(Path(self.cli).resolve())
        if not cli_path:
            return self._status_result(False, False, "Kaggle CLI was not found in the backend environment.")
        if not self.username:
            return self._status_result(False, True, "Set KAGGLE_USERNAME_SLUG in the backend .env file.")
        if not re.fullmatch(r"[a-z0-9_-]{1,39}", self.username):
            return self._status_result(False, True, "KAGGLE_USERNAME_SLUG must be a valid Kaggle username slug.")

        try:
            version = subprocess.run(
                [cli_path, "--version"], capture_output=True, text=True,
                timeout=20, check=False, env=os.environ.copy(),
            )
            auth = subprocess.run(
                [cli_path, "kernels", "list", "--mine", "--page-size", "1", "--csv"],
                capture_output=True, text=True, timeout=45, check=False,
                env=os.environ.copy(),
            )
            quota_result = subprocess.run(
                [cli_path, "quota", "--format", "json"],
                capture_output=True, text=True, timeout=45, check=False,
                env=os.environ.copy(),
            )
        except (OSError, subprocess.TimeoutExpired):
            return self._status_result(False, True, "Kaggle CLI could not complete the account/quota check.")

        authenticated = auth.returncode == 0
        quota = parse_kaggle_quota(quota_result.stdout) if quota_result.returncode == 0 else None
        ready = authenticated and quota is not None
        message = (
            "Kaggle account and live GPU quota verified."
            if ready else
            "Kaggle account authentication or live GPU quota lookup failed. Check Kaggle CLI credentials and run kaggle quota --format json in the backend terminal."
        )
        result = self._status_result(ready, True, message)
        result["authenticated"] = authenticated
        result["username"] = self.username
        result["cli_version"] = (version.stdout or version.stderr).strip()[:80] if version.returncode == 0 else "unknown"
        result["quota_available"] = quota is not None
        if quota:
            result.update(quota)
        return result

    @staticmethod
    def _status_result(ready: bool, cli_available: bool, message: str) -> dict[str, Any]:
        return {
            "provider": "kaggle",
            "ready": ready,
            "authenticated": ready,
            "cli_available": cli_available,
            "username": None,
            "quota_check": "live_cli",
            "quota_available": False,
            "gpu_quota_remaining_hours": None,
            "gpu_quota_used_hours": None,
            "gpu_quota_total_hours": None,
            "quota_refresh_at": None,
            "max_run_hours": MAX_RUN_HOURS,
            "message": message,
        }

    def start(self, job: dict[str, Any], quota_remaining_hours: float) -> tuple[bool, str]:
        job_id = str(job["id"])
        with self._guard:
            if self._active_job_id is not None:
                return False, f"Another Kaggle job ({self._active_job_id[:8]}) is already active."
            self._active_job_id = job_id
            future = self._executor.submit(self._execute, job, quota_remaining_hours)
            future.add_done_callback(lambda _: self._release(job_id))
        return True, "Kaggle job accepted by the local worker."

    def _release(self, job_id: str) -> None:
        with self._guard:
            if self._active_job_id == job_id:
                self._active_job_id = None

    def _safe_output(self, text: str) -> str:
        value = text or ""
        for name in ("KAGGLE_API_TOKEN", "KAGGLE_KEY"):
            secret = os.getenv(name)
            if secret:
                value = value.replace(secret, "[redacted]")
        value = re.sub(
            r"(?i)(token|password|secret|api[_-]?key)\s*([=:])\s*\S+",
            r"\1\2[redacted]",
            value,
        )
        return value[-2500:].strip()

    def _command(self, args: list[str], *, cwd: Path | None = None, timeout: int = 300):
        return subprocess.run(
            [self.cli, *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=os.environ.copy(),
        )

    def _log_command(self, job_id: str, label: str, result: Any) -> None:
        output = self._safe_output((result.stdout or "") + "\n" + (result.stderr or ""))
        if output:
            self.store.add_log(
                job_id,
                "info" if result.returncode == 0 else "warning",
                f"{label}: {output}",
            )

    def _execute(self, job: dict[str, Any], quota_remaining_hours: float) -> None:
        job_id = str(job["id"])
        dataset_ref = ""
        dataset_dir: Path | None = None
        dataset_create_attempted = False
        kernel_push_attempted = False
        kernel_ref = ""
        try:
            self.store.add_log(job_id, "info", "Preparing a private Kaggle input dataset.")
            self.store.update_job(
                job_id,
                status="submitting",
                progress=3,
                quota_remaining_hours=quota_remaining_hours,
                provider="kaggle",
            )
            dataset_dir, kernel_dir, dataset_ref, kernel_ref = self._prepare_resources(job)
            self.store.update_job(
                job_id,
                kaggle_dataset_ref=dataset_ref,
                kaggle_kernel_ref=kernel_ref,
                progress=10,
            )

            dataset_create_attempted = True
            created = self._command(
                ["datasets", "create", "--path", str(dataset_dir), "--quiet", "--dir-mode", "zip"],
                cwd=dataset_dir,
                timeout=900,
            )
            self._log_command(job_id, "Private dataset upload", created)
            if created.returncode != 0:
                raise RuntimeError("Kaggle private input dataset upload failed.")
            self.store.add_log(job_id, "info", f"Private input dataset uploaded: {dataset_ref}")
            self._wait_for_dataset(dataset_ref)

            self.store.update_job(job_id, status="queued", progress=18)
            self.store.add_log(job_id, "info", "Submitting the SVD-XT notebook to the Kaggle T4 GPU.")
            self.store.update_job(job_id, status="running", progress=25)
            kernel_push_attempted = True
            pushed = self._command(
                [
                    "kernels", "push", "--path", str(kernel_dir),
                    "--accelerator", "NvidiaTeslaT4",
                    "--timeout", str(MAX_RUN_SECONDS),
                ],
                cwd=kernel_dir,
                timeout=MAX_RUN_SECONDS + 900,
            )
            self._log_command(job_id, "Kaggle notebook run", pushed)
            if pushed.returncode != 0:
                raise RuntimeError("Kaggle rejected the notebook submission or the run failed.")
            self._wait_for_kernel(kernel_ref, job_id)
            self.store.update_job(job_id, status="downloading", progress=88)

            output_dir = self.work_dir / job_id / "download"
            output_dir.mkdir(parents=True, exist_ok=True)
            downloaded = self._command(
                ["kernels", "output", kernel_ref, "--path", str(output_dir), "--force"],
                cwd=output_dir,
                timeout=900,
            )
            self._log_command(job_id, "Kaggle output download", downloaded)
            if downloaded.returncode != 0:
                raise RuntimeError("Kaggle run finished, but output download failed.")

            video, manifest = self._find_and_validate_output(job_id, output_dir, int(job["fps"]))
            destination = self.data_dir / "outputs" / f"{job_id}.mp4"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(video, destination)
            self._decode_video(destination)

            self.store.update_job(
                job_id,
                status="succeeded",
                progress=100,
                output_path=str(destination),
                error_message=None,
            )
            self.store.add_log(
                job_id,
                "info",
                f"MP4 verified: 25 frames, {manifest['fps']} FPS, {destination.stat().st_size} bytes, SHA-256 matched.",
            )
        except Exception as exc:
            message = self._safe_output(str(exc)) or "Kaggle execution failed."
            self.store.update_job(job_id, status="failed", error_message=message[:1000])
            self.store.add_log(job_id, "error", message[:1000])
            logging.getLogger("kaggle_ai_studio").exception("Kaggle job %s failed.", job_id)
        finally:
            remote_cleanup_safe = not kernel_push_attempted
            if kernel_push_attempted and kernel_ref:
                try:
                    remote_status = self._command(["kernels", "status", kernel_ref], timeout=60)
                    remote_state = parse_kernel_status(
                        self._safe_output((remote_status.stdout or "") + "\n" + (remote_status.stderr or ""))
                    )
                    remote_cleanup_safe = (
                        remote_status.returncode == 0 and remote_state in {"succeeded", "failed"}
                    )
                    if not remote_cleanup_safe:
                        self.store.add_log(
                            job_id,
                            "warning",
                            "Kaggle kernel termination could not be verified. The private kernel and its input dataset were left in Kaggle; review and delete them manually after the run stops.",
                        )
                    else:
                        deleted_kernel = self._command(["kernels", "delete", kernel_ref, "--yes"], timeout=180)
                        self._log_command(job_id, "Private kernel cleanup", deleted_kernel)
                        if deleted_kernel.returncode == 0:
                            self.store.add_log(job_id, "info", "Private Kaggle kernel and remote output deleted after processing.")
                        else:
                            remote_cleanup_safe = False
                            self.store.add_log(job_id, "warning", "Kaggle could not confirm deletion of the private kernel/output. Review Kaggle Notebooks; the input dataset was retained.")
                except Exception:
                    remote_cleanup_safe = False
                    self.store.add_log(
                        job_id,
                        "warning",
                        "Private Kaggle kernel cleanup could not be verified. The input dataset was retained; review Kaggle Notebooks and Datasets manually.",
                    )

            if dataset_create_attempted and dataset_ref and remote_cleanup_safe:
                try:
                    deleted = self._command(["datasets", "delete", dataset_ref, "--yes"], timeout=180)
                    self._log_command(job_id, "Private input cleanup", deleted)
                    if deleted.returncode == 0:
                        self.store.add_log(job_id, "info", "Private Kaggle input dataset deleted after processing.")
                    else:
                        self.store.add_log(job_id, "warning", "Kaggle could not confirm deletion of the private input dataset. Review Kaggle Datasets.")
                except Exception:
                    self.store.add_log(job_id, "warning", "Private Kaggle dataset cleanup could not be verified.")
            if dataset_dir and dataset_dir.exists():
                shutil.rmtree(dataset_dir, ignore_errors=True)
            job_work_dir = self.work_dir / job_id
            completed = self.store.get_job(job_id)
            if completed and completed["status"] == "succeeded" and job_work_dir.exists():
                shutil.rmtree(job_work_dir, ignore_errors=True)

    def _prepare_resources(self, job: dict[str, Any]) -> tuple[Path, Path, str, str]:
        job_id = str(job["id"])
        short_id = job_id.replace("-", "")[:12]
        dataset_ref = f"{self.username}/kas-input-{short_id}"
        kernel_ref = f"{self.username}/kas-svd-xt-{short_id}"
        job_dir = self.work_dir / job_id
        dataset_dir = job_dir / "dataset"
        kernel_dir = job_dir / "kernel"
        dataset_dir.mkdir(parents=True, exist_ok=True)
        kernel_dir.mkdir(parents=True, exist_ok=True)

        source = self.store.get_source_image_path(job_id)
        if source is None:
            raise RuntimeError("The original local source image is missing.")
        image_name = f"source{source.suffix.lower()}"
        shutil.copy2(source, dataset_dir / image_name)
        (dataset_dir / "job.json").write_text(
            json.dumps(
                {
                    "job_id": job_id,
                    "image_file": image_name,
                    "seed": int(job["seed"]),
                    "motion_bucket_id": int(job["motion_bucket_id"]),
                    "fps": int(job["fps"]),
                    "noise_aug_strength": 0.1,
                    "model_id": MODEL_ID,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (dataset_dir / "dataset-metadata.json").write_text(
            json.dumps(
                {
                    "title": f"Kaggle AI Studio Private Input {short_id}",
                    "id": dataset_ref,
                    "licenses": [{"name": "other"}],
                    "description": "Private one-job source image and settings uploaded by the Kaggle AI Studio owner. Not public.",
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        notebook_source = Path(__file__).resolve().parents[3] / "notebooks" / "svd_xt_inference.py"
        if not notebook_source.is_file():
            raise RuntimeError("The SVD-XT notebook source is missing from the repository.")
        shutil.copy2(notebook_source, kernel_dir / "svd_xt_inference.py")
        (kernel_dir / "kernel-metadata.json").write_text(
            json.dumps(
                {
                    "id": kernel_ref,
                    "title": f"Kaggle AI Studio SVD-XT {short_id}",
                    "code_file": "svd_xt_inference.py",
                    "language": "python",
                    "kernel_type": "script",
                    "is_private": "true",
                    "enable_gpu": "true",
                    "enable_internet": "true",
                    "machine_shape": "",
                    "dataset_sources": [dataset_ref],
                    "competition_sources": [],
                    "kernel_sources": [],
                    "model_sources": [],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return dataset_dir, kernel_dir, dataset_ref, kernel_ref

    def _wait_for_dataset(self, dataset_ref: str) -> None:
        deadline = time.monotonic() + 10 * 60
        while time.monotonic() < deadline:
            result = self._command(["datasets", "status", dataset_ref], timeout=60)
            output = self._safe_output((result.stdout or "") + "\n" + (result.stderr or ""))
            upper = output.upper()
            if result.returncode == 0 and any(x in upper for x in ("READY", "COMPLETE", "SUCCESS")):
                return
            if any(x in upper for x in ("ERROR", "FAILED")):
                raise RuntimeError("Kaggle private input dataset processing failed.")
            time.sleep(10)
        raise TimeoutError("Kaggle private input dataset did not become ready in time.")

    def _wait_for_kernel(self, kernel_ref: str, job_id: str) -> None:
        deadline = time.monotonic() + MAX_RUN_SECONDS
        while time.monotonic() < deadline:
            result = self._command(["kernels", "status", kernel_ref], timeout=60)
            output = self._safe_output((result.stdout or "") + "\n" + (result.stderr or ""))
            state = parse_kernel_status(output)
            if state == "succeeded":
                return
            if state == "failed":
                self.store.add_log(job_id, "error", f"Kaggle kernel reported failure: {output[-1000:]}")
                raise RuntimeError("The SVD-XT Kaggle notebook reported a failed run.")
            if state == "running":
                self.store.update_job(job_id, status="running", progress=40)
            elif result.returncode != 0:
                raise RuntimeError("Could not read the Kaggle notebook run status.")
            time.sleep(POLL_SECONDS)
        raise TimeoutError("The Kaggle SVD-XT notebook exceeded its configured GPU time limit.")

    def _find_and_validate_output(
        self,
        job_id: str,
        output_dir: Path,
        expected_fps: int,
    ) -> tuple[Path, dict[str, Any]]:
        videos = list(output_dir.rglob(f"{job_id}.mp4"))
        manifests = list(output_dir.rglob("job_result.json"))
        if len(videos) != 1 or len(manifests) != 1:
            raise RuntimeError("Kaggle output must contain exactly one job MP4 and one job_result.json manifest.")
        video = videos[0]
        manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
        if manifest.get("job_id") != job_id or manifest.get("status") != "succeeded":
            raise RuntimeError("Kaggle output manifest does not match the requested job.")
        if manifest.get("num_frames") != 25 or manifest.get("fps") != expected_fps:
            raise RuntimeError("Generated video does not match the requested 25-frame/FPS settings.")
        if manifest.get("width") != 1024 or manifest.get("height") != 576:
            raise RuntimeError("Generated video has an unexpected resolution.")
        if manifest.get("video_size_bytes") != video.stat().st_size:
            raise RuntimeError("MP4 file size does not match the output manifest.")
        digest = hashlib.sha256(video.read_bytes()).hexdigest()
        if digest != manifest.get("video_sha256"):
            raise RuntimeError("MP4 SHA-256 checksum does not match the output manifest.")
        with video.open("rb") as stream:
            header = stream.read(12)
        if len(header) < 12 or header[4:8] != b"ftyp":
            raise RuntimeError("Downloaded output does not have a valid MP4 container signature.")
        return video, manifest

    @staticmethod
    def _decode_video(video_path: Path) -> None:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as exc:
            raise RuntimeError("Local MP4 decoder is unavailable; install imageio-ffmpeg.") from exc
        result = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(video_path), "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError("Downloaded MP4 failed a full video decode check.")
