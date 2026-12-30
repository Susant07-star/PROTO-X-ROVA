"""End-to-end FastAPI REST, ROVA_API_TOKEN auth guard, /video_feed, and /ws/telemetry tests."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from app.api.main import app
from app.core.config import Settings


def _make_client(tmp_path: Path, *, token: str = "") -> Iterator[TestClient]:
    app.state.settings_override = Settings(
        rova_mode="simulation",
        rova_api_token=token,
        reminders_file=str(tmp_path / "reminders.json"),
        chassis_tcp_port=0,
        arm_tcp_port=0,
    )
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.state.settings_override = None


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    yield from _make_client(tmp_path, token="")


@pytest.fixture
def auth_client(tmp_path: Path) -> Iterator[TestClient]:
    yield from _make_client(tmp_path, token="super-secret-rova-token")


def test_health_and_status_snapshot_schema(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "auth_required": False}

    status_resp = client.get("/api/status")
    assert status_resp.status_code == 200
    data = status_resp.json()

    expected_keys = {
        "mode",
        "active_backend",
        "esp32_chassis_connected",
        "esp32_arm_connected",
        "camera_connected",
        "camera_source",
        "gemini_connected",
        "vision_enabled",
        "autonomous_mode",
        "autonomous_goal",
        "audio_input",
        "audio_output",
        "temp_legs_c",
        "temp_arms_c",
        "obstacle_blocked",
        "drive",
        "joints",
    }
    assert set(data.keys()) == expected_keys
    assert data["mode"] == "simulation"
    assert data["active_backend"] == "simulation"
    assert data["drive"] == {"command": "S", "until_ts": 0.0}
    assert data["joints"] == {
        "LS": 90,
        "LE": 0,
        "LW": 90,
        "LG": 45,
        "RS": 90,
        "RE": 180,
        "RW": 90,
        "RG": 45,
    }


def test_move_arm_gesture_and_stop_endpoints(client: TestClient) -> None:
    # Drive with duration clamping (99999 -> 10000)
    resp = client.post("/api/move", json={"cmd": "F", "duration": 99_999})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cmd"] == "F"
    assert body["duration"] == 10_000
    assert body["state"]["drive"]["command"] == "F"

    # Invalid drive command rejected
    bad_move = client.post("/api/move", json={"cmd": "Z", "duration": 500})
    assert bad_move.status_code == 422

    # Arm gripper strictly clamped at 45 deg
    grip = client.post("/api/arm", json={"joint": "LG", "angle": 180})
    assert grip.status_code == 200
    assert grip.json()["joint"] == "LG"
    assert grip.json()["angle"] == 45

    bad_arm = client.post("/api/arm", json={"joint": "BAD", "angle": 90})
    assert bad_arm.status_code == 422

    # Valid & invalid gestures
    gest = client.post("/api/gesture", json={"gesture": "wave"})
    assert gest.status_code == 200
    assert gest.json() == {"ok": True, "gesture": "wave"}

    bad_gest = client.post("/api/gesture", json={"gesture": "backflip"})
    assert bad_gest.status_code == 422

    # Global E-STOP resets autonomous flag & halts drive immediately
    app.state.services.state.update(autonomous_mode=True, autonomous_goal="Explore")
    stop_resp = client.post("/api/stop", json={})
    assert stop_resp.status_code == 200
    stop_state = stop_resp.json()["state"]
    assert stop_state["drive"]["command"] == "S"
    assert stop_state["autonomous_mode"] is False


def test_reminders_and_video_feed_endpoints(client: TestClient) -> None:
    assert client.get("/api/reminders").json() == {"reminders": []}
    missing = client.post("/api/reminders/dismiss", json={"id": "nonexistent"})
    assert missing.status_code == 404

    with client.stream("GET", "/video_feed") as stream_resp:
        assert stream_resp.status_code == 200
        assert "multipart/x-mixed-replace" in stream_resp.headers["content-type"]
        first_chunk = next(stream_resp.iter_bytes())
        assert b"--frame" in first_chunk
        assert b"image/jpeg" in first_chunk


def test_telemetry_websocket_streams_live_updates(client: TestClient) -> None:
    with client.websocket_connect("/ws/telemetry") as ws:
        initial = ws.receive_json()
        assert initial["drive"]["command"] == "S"

        move_resp = client.post("/api/move", json={"cmd": "R", "duration": 0})
        assert move_resp.status_code == 200
        moved = ws.receive_json()
        assert moved["drive"]["command"] == "R"

        stop_resp = client.post("/api/stop")
        assert stop_resp.status_code == 200
        stopped = ws.receive_json()
        assert stopped["drive"]["command"] == "S"


def test_optional_rova_api_token_guard(auth_client: TestClient) -> None:
    # /api/health stays public and signals auth_required=True
    health = auth_client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "auth_required": True}

    # Protected REST endpoints reject missing/invalid bearer token
    assert auth_client.get("/api/status").status_code == 401
    assert auth_client.get("/api/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert auth_client.post("/api/stop").status_code == 401

    # Valid bearer token succeeds
    headers = {"Authorization": "Bearer super-secret-rova-token"}
    assert auth_client.get("/api/status", headers=headers).status_code == 200
    assert auth_client.post("/api/move", json={"cmd": "S", "duration": 0}, headers=headers).status_code == 200

    # /video_feed accepts ?token= query param for HTML <img> tags
    assert auth_client.get("/video_feed").status_code == 401
    with auth_client.stream("GET", "/video_feed?token=super-secret-rova-token") as stream_resp:
        assert stream_resp.status_code == 200
        assert b"--frame" in next(stream_resp.iter_bytes())

    # /ws/telemetry rejects unauthorized and accepts valid ?token=
    with pytest.raises(WebSocketDisconnect):
        with auth_client.websocket_connect("/ws/telemetry") as ws:
            ws.receive_json()

    with auth_client.websocket_connect("/ws/telemetry?token=super-secret-rova-token") as ws:
        snap = ws.receive_json()
        assert snap["drive"]["command"] == "S"


def test_serves_built_spa_index(client: TestClient) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "<div id=\"root\"></div>" in resp.text
    assert "ROVA v2" in resp.text
