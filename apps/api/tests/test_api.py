import sqlite3
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.kaggle_runner import MAX_RUN_HOURS, parse_kaggle_quota, parse_kernel_status, validate_run_confirmation


def valid_png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (32, 24), color=(30, 60, 90)).save(buffer, format="PNG")
    return buffer.getvalue()


PNG_BYTES = valid_png()


def make_client(tmp_path):
    return TestClient(create_app(tmp_path))


def test_health_and_public_config_are_local_safe(tmp_path):
    client = make_client(tmp_path)

    health = client.get("/api/v1/health")
    config = client.get("/api/v1/config")

    assert health.status_code == 200
    assert health.json()["execution_enabled"] is True
    assert health.json()["automatic_execution"] is False
    assert health.json()["manual_approval_required"] is True
    assert health.json()["provider"] == "kaggle-gated"
    assert config.status_code == 200
    assert config.json()["source_image_required"] is True
    assert config.json()["execution_enabled"] is True
    assert config.json()["automatic_execution"] is False
    assert config.json()["manual_approval_required"] is True
    assert config.json()["max_run_hours"] == MAX_RUN_HOURS


def test_create_job_persists_valid_image_job_and_log(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/v1/jobs",
        data={
            "prompt": "A quiet lake with subtle ripples",
            "seed": "42",
            "motion_bucket_id": "127",
            "fps": "7",
        },
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 201
    job = response.json()
    assert job["status"] == "awaiting_approval"
    assert job["output_available"] is False
    assert job["progress"] == 0
    assert job["video_url"] is None
    assert len(list((tmp_path / "uploads").iterdir())) == 1

    history = client.get("/api/v1/jobs")
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert history.json()["items"][0]["id"] == job["id"]

    detail = client.get("/api/v1/jobs/" + job["id"])
    assert detail.status_code == 200
    assert detail.json()["model"] == "stabilityai/stable-video-diffusion-img2vid-xt"

    logs = client.get("/api/v1/jobs/" + job["id"] + "/logs")
    assert logs.status_code == 200
    assert "No Kaggle run was submitted" in logs.json()["items"][0]["message"]
    assert "separate quota and privacy approval" in logs.json()["items"][0]["message"]


def test_rejects_invalid_image_bytes_even_with_png_extension(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        data={"prompt": "Test image"},
        files={"source_image": ("fake.png", b"not-an-image", "image/png")},
    )
    assert response.status_code == 415


def test_rejects_mismatched_image_content_type(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        data={"prompt": "Test image"},
        files={"source_image": ("scene.png", PNG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 415


def test_allows_empty_optional_job_notes(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        data={"prompt": "   "},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    assert response.status_code == 201
    assert response.json()["prompt"] == ""


def test_job_and_video_routes_handle_missing_resources(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/api/v1/jobs/does-not-exist").status_code == 404
    assert client.get("/api/v1/jobs/does-not-exist/video").status_code == 404
    assert client.get("/api/v1/jobs/does-not-exist/download").status_code == 404



def test_adds_progress_column_to_existing_database(tmp_path):
    database = tmp_path / "jobs.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                prompt TEXT NOT NULL,
                status TEXT NOT NULL,
                model TEXT NOT NULL,
                source_image_path TEXT NOT NULL,
                output_path TEXT,
                seed INTEGER NOT NULL,
                motion_bucket_id INTEGER NOT NULL,
                fps INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                error_message TEXT
            )
            """
        )
    client = make_client(tmp_path)
    assert client.get("/api/v1/jobs").status_code == 200
    with sqlite3.connect(database) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
    assert "progress" in columns
    assert "provider" in columns
    assert "kaggle_kernel_ref" in columns
    assert "kaggle_dataset_ref" in columns
    assert "quota_remaining_hours" in columns



def test_rejects_untrusted_browser_origin(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        headers={"Origin": "https://untrusted.example"},
        data={"prompt": ""},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    assert response.status_code == 403



def test_kaggle_status_does_not_expose_credentials_when_cli_is_missing(tmp_path):
    client = make_client(tmp_path)
    client.app.state.kaggle_runner.cli = "kaggle-cli-that-does-not-exist-for-test"

    response = client.get("/api/v1/providers/kaggle/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "kaggle"
    assert payload["ready"] is False
    assert payload["quota_check"] == "live_cli"
    assert payload["quota_available"] is False
    assert payload["gpu_quota_remaining_hours"] is None
    assert "token" not in payload
    assert "secret" not in payload


def test_kaggle_run_rejects_insufficient_live_quota(tmp_path):
    client = make_client(tmp_path)
    created = client.post(
        "/api/v1/jobs",
        data={"prompt": "smoke"},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    job_id = created.json()["id"]

    class LowQuotaRunner:
        def status(self):
            return {"ready": True, "gpu_quota_remaining_hours": MAX_RUN_HOURS - 0.1}

        def start(self, job, quota_remaining_hours):
            raise AssertionError("A job must not start with insufficient live quota.")

    client.app.state.kaggle_runner = LowQuotaRunner()
    response = client.post(
        f"/api/v1/jobs/{job_id}/run",
        json={
            "quota_confirmed": True,
            "private_upload_confirmed": True,
            "model_terms_confirmed": True,
        },
    )

    assert response.status_code == 422
    assert "At least" in response.json()["detail"]
    assert client.get(f"/api/v1/jobs/{job_id}").json()["status"] == "awaiting_approval"


def test_kaggle_run_requires_all_explicit_confirmations(tmp_path):
    client = make_client(tmp_path)
    created = client.post(
        "/api/v1/jobs",
        data={"prompt": ""},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    job_id = created.json()["id"]

    class ReadyQuotaRunner:
        def status(self):
            return {"ready": True, "gpu_quota_remaining_hours": MAX_RUN_HOURS}

        def start(self, job, quota_remaining_hours):
            raise AssertionError("A job must not start without explicit consent.")

    client.app.state.kaggle_runner = ReadyQuotaRunner()
    response = client.post(
        f"/api/v1/jobs/{job_id}/run",
        json={
            "quota_confirmed": True,
            "private_upload_confirmed": False,
            "model_terms_confirmed": True,
        },
    )

    assert response.status_code == 422
    assert "private Kaggle dataset" in response.json()["detail"]
    assert client.get(f"/api/v1/jobs/{job_id}").json()["status"] == "awaiting_approval"


def test_kaggle_run_needs_authenticated_cli_before_submission(tmp_path):
    client = make_client(tmp_path)
    client.app.state.kaggle_runner.cli = "kaggle-cli-that-does-not-exist-for-test"
    created = client.post(
        "/api/v1/jobs",
        data={"prompt": ""},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    job_id = created.json()["id"]

    response = client.post(
        f"/api/v1/jobs/{job_id}/run",
        json={
            "quota_remaining_hours": MAX_RUN_HOURS,
            "quota_confirmed": True,
            "private_upload_confirmed": True,
            "model_terms_confirmed": True,
        },
    )

    assert response.status_code == 503
    assert client.get(f"/api/v1/jobs/{job_id}").json()["status"] == "awaiting_approval"


def test_kaggle_status_parser_handles_supported_states():
    assert parse_kernel_status("KernelWorkerStatus.RUNNING") == "running"
    assert parse_kernel_status("KernelWorkerStatus.QUEUED") == "running"
    assert parse_kernel_status("KernelWorkerStatus.COMPLETE") == "succeeded"
    assert parse_kernel_status("KernelWorkerStatus.ERROR") == "failed"
    assert parse_kernel_status("unrecognized output") is None


def test_run_confirmation_helper_requires_three_hours_and_three_consents():
    assert validate_run_confirmation(2.99, True, True, True) is not None
    assert validate_run_confirmation(3.0, False, True, True) is not None
    assert validate_run_confirmation(3.0, True, False, True) is not None
    assert validate_run_confirmation(3.0, True, True, False) is not None
    assert validate_run_confirmation(3.0, True, True, True) is None



def test_private_kaggle_job_resources_are_scoped_to_one_job(tmp_path, monkeypatch):
    import json

    from app.kaggle_runner import KaggleRunner

    monkeypatch.setenv("KAGGLE_USERNAME_SLUG", "test-owner")
    client = make_client(tmp_path)
    created = client.post(
        "/api/v1/jobs",
        data={"prompt": "private input test"},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    assert created.status_code == 201

    runner = KaggleRunner(client.app.state.store, tmp_path)
    dataset_dir, kernel_dir, dataset_ref, kernel_ref = runner._prepare_resources(created.json())

    dataset_meta = json.loads((dataset_dir / "dataset-metadata.json").read_text(encoding="utf-8"))
    kernel_meta = json.loads((kernel_dir / "kernel-metadata.json").read_text(encoding="utf-8"))
    job_meta = json.loads((dataset_dir / "job.json").read_text(encoding="utf-8"))

    assert dataset_meta["id"] == dataset_ref
    assert dataset_meta["licenses"][0]["name"] == "other"
    assert kernel_meta["id"] == kernel_ref
    assert kernel_meta["is_private"] == "true"
    assert kernel_meta["enable_gpu"] == "true"
    assert kernel_meta["enable_internet"] == "true"
    assert kernel_meta["dataset_sources"] == [dataset_ref]
    assert job_meta["job_id"] == created.json()["id"]
    assert (dataset_dir / job_meta["image_file"]).is_file()


def test_mp4_output_validation_requires_manifest_hash_and_container(tmp_path):
    import hashlib
    import json

    from app.kaggle_runner import KaggleRunner

    client = make_client(tmp_path)
    runner = KaggleRunner(client.app.state.store, tmp_path)
    job_id = "12345678-1234-1234-1234-123456789abc"
    output_dir = tmp_path / "fake-kaggle-output"
    output_dir.mkdir()

    fake_mp4 = output_dir / f"{job_id}.mp4"
    data = b"\x00\x00\x00\x18ftypisom" + b"fake-mp4-payload"
    fake_mp4.write_bytes(data)
    manifest = {
        "job_id": job_id,
        "status": "succeeded",
        "num_frames": 25,
        "fps": 7,
        "width": 1024,
        "height": 576,
        "video_size_bytes": len(data),
        "video_sha256": hashlib.sha256(data).hexdigest(),
    }
    (output_dir / "job_result.json").write_text(json.dumps(manifest), encoding="utf-8")

    video, result = runner._find_and_validate_output(job_id, output_dir, 7)
    assert video == fake_mp4
    assert result["num_frames"] == 25

    manifest["video_sha256"] = "0" * 64
    (output_dir / "job_result.json").write_text(json.dumps(manifest), encoding="utf-8")
    try:
        runner._find_and_validate_output(job_id, output_dir, 7)
    except RuntimeError as exc:
        assert "SHA-256" in str(exc)
    else:
        raise AssertionError("A mismatched MP4 manifest hash must be rejected.")



def test_registered_successful_mp4_is_streamed_and_downloaded(tmp_path):
    client = make_client(tmp_path)
    created = client.post(
        "/api/v1/jobs",
        data={"prompt": "video endpoint test"},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    video_path = tmp_path / "outputs" / f"{job_id}.mp4"
    fake_mp4 = b"\x00\x00\x00\x18ftypisom" + b"test-video-payload"
    video_path.write_bytes(fake_mp4)
    client.app.state.store.update_job(
        job_id,
        status="succeeded",
        progress=100,
        output_path=str(video_path),
    )

    streamed = client.get(f"/api/v1/jobs/{job_id}/video")
    assert streamed.status_code == 200
    assert streamed.headers["content-type"].startswith("video/mp4")
    assert "inline" in streamed.headers["content-disposition"]
    assert streamed.content == fake_mp4

    downloaded = client.get(f"/api/v1/jobs/{job_id}/download")
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"].startswith("video/mp4")
    assert "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.content == fake_mp4


def test_run_route_submits_only_after_account_live_quota_and_consent_gates(tmp_path):
    client = make_client(tmp_path)
    created = client.post(
        "/api/v1/jobs",
        data={"prompt": ""},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    job_id = created.json()["id"]
    started: list[tuple[str, float]] = []

    class ReadyFakeRunner:
        def status(self):
            return {
                "ready": True,
                "provider": "kaggle",
                "gpu_quota_remaining_hours": 4.25,
            }

        def start(self, job, quota_remaining_hours):
            started.append((job["id"], quota_remaining_hours))
            return True, "fake accepted; no remote compute is used in this test"

    client.app.state.kaggle_runner = ReadyFakeRunner()
    response = client.post(
        f"/api/v1/jobs/{job_id}/run",
        json={
            "quota_confirmed": True,
            "private_upload_confirmed": True,
            "model_terms_confirmed": True,
        },
    )

    assert response.status_code == 202
    assert started == [(job_id, 4.25)]
    assert response.json()["provider"] == "kaggle"
    assert response.json()["status"] == "submitting"
    assert response.json()["quota_remaining_hours"] == 4.25


def test_kaggle_quota_parser_reads_live_gpu_hours_and_ignores_tpu():
    output = '''
    [
      {"resource": "GPU", "used": "12.50h", "remaining": "17.50h", "total": "30.00h", "refreshAt": "2026-12-26T00:00:00+00:00"},
      {"resource": "TPU", "used": "0.00h", "remaining": "20.00h", "total": "20.00h", "refreshAt": "2026-12-26T00:00:00+00:00"}
    ]
    '''
    quota = parse_kaggle_quota(output)

    assert quota is not None
    assert quota["gpu_quota_remaining_hours"] == 17.5
    assert quota["gpu_quota_used_hours"] == 12.5
    assert quota["gpu_quota_total_hours"] == 30.0
    assert quota["quota_refresh_at"] == "2026-12-26T00:00:00+00:00"


def test_kaggle_quota_parser_rejects_missing_or_malformed_gpu_quota():
    assert parse_kaggle_quota("not json") is None
    assert parse_kaggle_quota('[{"resource":"TPU","used":"0.00h","remaining":"10.00h","total":"10.00h"}]') is None
    assert parse_kaggle_quota('[{"resource":"GPU","used":"0.00h","remaining":"unknown","total":"10.00h"}]') is None
