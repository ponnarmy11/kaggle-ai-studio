from __future__ import annotations

import logging
import os
import sqlite3
import uuid
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel

from .kaggle_runner import KaggleRunner, validate_run_confirmation, MAX_RUN_HOURS

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger("kaggle_ai_studio")

MODEL_ID = "stabilityai/stable-video-diffusion-img2vid-xt"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
DEFAULT_CORS = ("http://127.0.0.1:5173", "http://localhost:5173")
IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def identify_image(data: bytes) -> tuple[str, str] | None:
    """Decode and verify an image; never trust the supplied filename or MIME type."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                image_format = image.format
                width, height = image.size
                if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
                    return None
                image.verify()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        return None
    return IMAGE_FORMATS.get(image_format)


class JobStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.upload_dir = data_dir / "uploads"
        self.output_dir = data_dir / "outputs"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = data_dir / "jobs.sqlite3"
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL,
                    model TEXT NOT NULL,
                    source_image_path TEXT NOT NULL,
                    output_path TEXT,
                    seed INTEGER NOT NULL,
                    motion_bucket_id INTEGER NOT NULL,
                    fps INTEGER NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    provider TEXT NOT NULL DEFAULT 'local',
                    kaggle_kernel_ref TEXT,
                    kaggle_dataset_ref TEXT,
                    quota_remaining_hours REAL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error_message TEXT
                )
                """
            )
            job_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(jobs)").fetchall()
            }
            migrations = {
                "progress": "ALTER TABLE jobs ADD COLUMN progress INTEGER NOT NULL DEFAULT 0",
                "provider": "ALTER TABLE jobs ADD COLUMN provider TEXT NOT NULL DEFAULT 'local'",
                "kaggle_kernel_ref": "ALTER TABLE jobs ADD COLUMN kaggle_kernel_ref TEXT",
                "kaggle_dataset_ref": "ALTER TABLE jobs ADD COLUMN kaggle_dataset_ref TEXT",
                "quota_remaining_hours": "ALTER TABLE jobs ADD COLUMN quota_remaining_hours REAL",
            }
            for column, sql in migrations.items():
                if column not in job_columns:
                    connection.execute(sql)
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS job_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id)
                )
                """
            )

    def create_job(
        self,
        prompt: str,
        image_data: bytes,
        image_extension: str,
        seed: int,
        motion_bucket_id: int,
        fps: int,
    ) -> dict[str, Any]:
        job_id = str(uuid.uuid4())
        now = utc_now()
        image_path = self.upload_dir / f"{job_id}{image_extension}"
        image_path.write_bytes(image_data)
        try:
            with self._connection() as connection:
                connection.execute(
                    """
                    INSERT INTO jobs (
                        id, prompt, status, model, source_image_path, output_path,
                        seed, motion_bucket_id, fps, created_at, updated_at, error_message
                    ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        job_id,
                        prompt,
                        "awaiting_approval",
                        MODEL_ID,
                        str(image_path),
                        seed,
                        motion_bucket_id,
                        fps,
                        now,
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO job_logs (job_id, level, message, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        "info",
                        "Saved locally. No Kaggle run was submitted; each run requires separate quota and privacy approval.",
                        now,
                    ),
                )
        except Exception:
            image_path.unlink(missing_ok=True)
            raise
        job = self.get_job(job_id)
        if job is None:
            raise RuntimeError("Newly created job could not be read back.")
        return job

    def _serialize(self, row: sqlite3.Row) -> dict[str, Any]:
        output_path = Path(row["output_path"]) if row["output_path"] else None
        output_ready = bool(
            row["status"] == "succeeded"
            and output_path
            and output_path.is_file()
            and output_path.suffix.lower() == ".mp4"
        )
        return {
            "id": row["id"],
            "prompt": row["prompt"],
            "status": row["status"],
            "model": row["model"],
            "seed": row["seed"],
            "motion_bucket_id": row["motion_bucket_id"],
            "fps": row["fps"],
            "progress": row["progress"],
            "provider": row["provider"],
            "kaggle_kernel_ref": row["kaggle_kernel_ref"],
            "kaggle_dataset_ref": row["kaggle_dataset_ref"],
            "quota_remaining_hours": row["quota_remaining_hours"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "error_message": row["error_message"],
            "output_available": output_ready,
            "video_url": f"/api/v1/jobs/{row['id']}/video" if output_ready else None,
            "download_url": f"/api/v1/jobs/{row['id']}/download" if output_ready else None,
        }

    def get_source_image_path(self, job_id: str) -> Path | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT source_image_path FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if not row:
            return None
        path = Path(row["source_image_path"]).resolve()
        if path.parent != self.upload_dir.resolve() or not path.is_file():
            return None
        return path

    def update_job(self, job_id: str, **fields: Any) -> None:
        allowed = {
            "status",
            "progress",
            "provider",
            "kaggle_kernel_ref",
            "kaggle_dataset_ref",
            "quota_remaining_hours",
            "output_path",
            "error_message",
        }
        updates = {key: value for key, value in fields.items() if key in allowed}
        if "output_path" in updates and updates["output_path"]:
            output = Path(str(updates["output_path"])).resolve()
            if output.parent != self.output_dir.resolve() or output.suffix.lower() != ".mp4":
                raise ValueError("Output path must be a managed MP4 under the outputs directory.")
            updates["output_path"] = str(output)
        if not updates:
            return
        updates["updated_at"] = utc_now()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values()) + [job_id]
        with self._connection() as connection:
            connection.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)

    def add_log(self, job_id: str, level: str, message: str) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO job_logs (job_id, level, message, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (job_id, level, message[:4000], utc_now()),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._serialize(row) if row else None

    def list_jobs(self, limit: int) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._serialize(row) for row in rows]

    def get_logs(self, job_id: str) -> list[dict[str, str]] | None:
        if not self.get_job(job_id):
            return None
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT level, message, created_at
                FROM job_logs WHERE job_id = ?
                ORDER BY id ASC
                """,
                (job_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_output_path(self, job_id: str) -> Path | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT status, output_path FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if not row or row["status"] != "succeeded" or not row["output_path"]:
            return None
        path = Path(row["output_path"]).resolve()
        if path.parent != self.output_dir.resolve() or not path.is_file() or path.suffix.lower() != ".mp4":
            return None
        return path


class RunConfirmation(BaseModel):
    quota_confirmed: bool = False
    private_upload_confirmed: bool = False
    model_terms_confirmed: bool = False


def create_app(data_dir: str | Path | None = None) -> FastAPI:
    if data_dir is None:
        default_data_dir = Path(__file__).resolve().parents[3] / "storage"
        data_dir = Path(os.getenv("KAS_DATA_DIR", str(default_data_dir))).resolve()
    else:
        data_dir = Path(data_dir).resolve()

    origins = tuple(
        item.strip()
        for item in os.getenv("CORS_ORIGINS", ",".join(DEFAULT_CORS)).split(",")
        if item.strip()
    )
    if "*" in origins:
        raise RuntimeError("Wildcard CORS origins are not allowed.")

    app = FastAPI(
        title="Kaggle AI Studio API",
        version="0.1.0",
        description="Local job management with separately approved Kaggle GPU execution.",
    )
    app.state.store = JobStore(data_dir)
    app.state.kaggle_runner = KaggleRunner(app.state.store, data_dir)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "kaggle-ai-studio-api",
            "provider": "kaggle-gated",
            "execution_enabled": True,
            "automatic_execution": False,
            "manual_approval_required": True,
        }

    @app.get("/api/v1/config")
    def public_config() -> dict[str, Any]:
        return {
            "model_id": MODEL_ID,
            "source_image_required": True,
            "accepted_image_types": ["image/jpeg", "image/png", "image/webp"],
            "max_upload_bytes": MAX_UPLOAD_BYTES,
            "execution_enabled": True,
            "automatic_execution": False,
            "manual_approval_required": True,
            "max_run_hours": MAX_RUN_HOURS,
        }

    @app.post("/api/v1/jobs", status_code=201)
    async def create_job(
        request: Request,
        source_image: Annotated[UploadFile, File()],
        prompt: Annotated[str, Form()] = "",
        seed: Annotated[int, Form()] = 42,
        motion_bucket_id: Annotated[int, Form()] = 127,
        fps: Annotated[int, Form()] = 7,
    ) -> dict[str, Any]:
        request_origin = request.headers.get("origin")
        if request_origin and request_origin not in origins:
            raise HTTPException(status_code=403, detail="Untrusted browser origin.")

        cleaned_prompt = prompt.strip()
        if len(cleaned_prompt) > 500:
            raise HTTPException(status_code=422, detail="Prompt must be 500 characters or fewer.")
        if not 0 <= seed <= 2_147_483_647:
            raise HTTPException(status_code=422, detail="Seed must be between 0 and 2147483647.")
        if not 1 <= motion_bucket_id <= 255:
            raise HTTPException(status_code=422, detail="motion_bucket_id must be between 1 and 255.")
        if not 1 <= fps <= 30:
            raise HTTPException(status_code=422, detail="fps must be between 1 and 30.")

        image_data = await source_image.read(MAX_UPLOAD_BYTES + 1)
        if len(image_data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Source image exceeds the 10 MiB limit.")
        identified = identify_image(image_data)
        if not identified:
            raise HTTPException(
                status_code=415,
                detail="Unsupported or invalid image. Upload a decodable JPEG, PNG, or WebP file.",
            )
        mime_type, extension = identified
        if source_image.content_type and source_image.content_type not in (
            mime_type,
            "application/octet-stream",
        ):
            raise HTTPException(status_code=415, detail="Image content type does not match its file format.")

        try:
            return app.state.store.create_job(
                prompt=cleaned_prompt,
                image_data=image_data,
                image_extension=extension,
                seed=seed,
                motion_bucket_id=motion_bucket_id,
                fps=fps,
            )
        except (OSError, sqlite3.Error):
            logger.exception("Could not persist a local job.")
            raise HTTPException(status_code=500, detail="Could not save the job locally.") from None

    @app.get("/api/v1/providers/kaggle/status")
    def kaggle_provider_status() -> dict[str, Any]:
        return app.state.kaggle_runner.status()

    @app.post("/api/v1/jobs/{job_id}/run", status_code=202)
    def run_job(
        job_id: str,
        confirmation: RunConfirmation,
        request: Request,
    ) -> dict[str, Any]:
        request_origin = request.headers.get("origin")
        if request_origin and request_origin not in origins:
            raise HTTPException(status_code=403, detail="Untrusted browser origin.")

        job = app.state.store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        if job["status"] != "awaiting_approval":
            raise HTTPException(status_code=409, detail="Only a newly saved local job can be submitted.")
        if not app.state.store.get_source_image_path(job_id):
            raise HTTPException(status_code=409, detail="The saved source image is missing.")

        provider = app.state.kaggle_runner.status()
        if not provider["ready"]:
            raise HTTPException(status_code=503, detail=provider["message"])

        live_quota_hours = provider.get("gpu_quota_remaining_hours")
        confirmation_error = validate_run_confirmation(
            live_quota_hours if live_quota_hours is not None else float("nan"),
            confirmation.quota_confirmed,
            confirmation.private_upload_confirmed,
            confirmation.model_terms_confirmed,
        )
        if confirmation_error:
            raise HTTPException(status_code=422, detail=confirmation_error)

        app.state.store.update_job(
            job_id,
            status="submitting",
            progress=1,
            provider="kaggle",
            quota_remaining_hours=live_quota_hours,
        )
        app.state.store.add_log(
            job_id,
            "warning",
            f"User approved run with {live_quota_hours:.2f} live GPU quota hours remaining; private image transfer and model terms also confirmed.",
        )
        started, message = app.state.kaggle_runner.start(
            app.state.store.get_job(job_id),
            live_quota_hours,
        )
        if not started:
            app.state.store.update_job(job_id, status="awaiting_approval", progress=0)
            raise HTTPException(status_code=409, detail=message)
        return app.state.store.get_job(job_id)

    @app.get("/api/v1/jobs")
    def list_jobs(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict[str, Any]:
        jobs = app.state.store.list_jobs(limit)
        return {"items": jobs, "count": len(jobs)}

    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        job = app.state.store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job

    @app.get("/api/v1/jobs/{job_id}/logs")
    def get_job_logs(job_id: str) -> dict[str, Any]:
        logs = app.state.store.get_logs(job_id)
        if logs is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"items": logs, "count": len(logs)}

    def output_response(job_id: str, as_attachment: bool) -> FileResponse:
        path = app.state.store.get_output_path(job_id)
        if not path:
            raise HTTPException(status_code=404, detail="No verified MP4 output is available for this job.")
        return FileResponse(
            path,
            media_type="video/mp4",
            filename=f"{job_id}.mp4",
            content_disposition_type="attachment" if as_attachment else "inline",
        )

    @app.get("/api/v1/jobs/{job_id}/video")
    def stream_video(job_id: str) -> FileResponse:
        return output_response(job_id, as_attachment=False)

    @app.get("/api/v1/jobs/{job_id}/download")
    def download_video(job_id: str) -> FileResponse:
        return output_response(job_id, as_attachment=True)

    return app


app = create_app()
