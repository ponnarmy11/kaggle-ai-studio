import sqlite3
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app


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
    assert health.json()["execution_enabled"] is False
    assert health.json()["provider"] == "disabled"
    assert config.status_code == 200
    assert config.json()["source_image_required"] is True
    assert config.json()["execution_enabled"] is False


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
    assert "no remote job was submitted" in logs.json()["items"][0]["message"]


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



def test_rejects_untrusted_browser_origin(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        headers={"Origin": "https://untrusted.example"},
        data={"prompt": ""},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    assert response.status_code == 403
