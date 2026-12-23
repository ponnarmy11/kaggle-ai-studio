from fastapi.testclient import TestClient

from app.main import create_app

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"test-image-content"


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


def test_create_job_persists_image_job_and_log(tmp_path):
    client = make_client(tmp_path)

    response = client.post(
        "/api/v1/jobs",
        data={"prompt": "A quiet lake with subtle ripples", "seed": "42", "motion_bucket_id": "127", "fps": "7"},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 201
    job = response.json()
    assert job["status"] == "awaiting_approval"
    assert job["output_available"] is False
    assert job["video_url"] is None

    history = client.get("/api/v1/jobs")
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert history.json()["items"][0]["id"] == job["id"]

    logs = client.get(f"/api/v1/jobs/{job['id']}/logs")
    assert logs.status_code == 200
    assert "no remote job was submitted" in logs.json()["items"][0]["message"]


def test_rejects_unsupported_image_signature(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        data={"prompt": "Test image"},
        files={"source_image": ("fake.png", b"not-an-image", "image/png")},
    )
    assert response.status_code == 415


def test_rejects_blank_prompt(tmp_path):
    client = make_client(tmp_path)
    response = client.post(
        "/api/v1/jobs",
        data={"prompt": "   "},
        files={"source_image": ("scene.png", PNG_BYTES, "image/png")},
    )
    assert response.status_code == 422


def test_job_and_video_routes_handle_missing_resources(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/api/v1/jobs/does-not-exist").status_code == 404
    assert client.get("/api/v1/jobs/does-not-exist/video").status_code == 404
    assert client.get("/api/v1/jobs/does-not-exist/download").status_code == 404
