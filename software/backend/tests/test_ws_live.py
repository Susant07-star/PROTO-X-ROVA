"""Phase 2 tests for GeminiLiveManager, Phase 2 REST controls, and WS /ws/live."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from starlette.websockets import WebSocketDisconnect

from app.api.main import app
from app.core.config import Settings
from app.core.reminders import ReminderManager
from app.core.state import RobotStateStore
from app.gemini.audio import DualAudioRouter
from app.gemini.live_session import GeminiLiveManager
from app.gemini.tools import ToolDispatcher
from app.hardware.esp32_arms import ESP32ArmBridge
from app.hardware.esp32_chassis import ESP32ChassisBridge
from app.hardware.router import HybridHardwareRouter
from app.hardware.simulator import SimulatedRobot
from app.vision.hub import VisionHub


def _make_jpeg_bytes(color: tuple[int, int, int] = (20, 120, 220)) -> bytes:
    img = Image.new("RGB", (64, 48), color=color)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


class FakeLiveSession:
    """In-memory fake matching google-genai AsyncSession for deterministic tests."""

    def __init__(self) -> None:
        self.realtime_inputs: list[dict[str, Any]] = []
        self.tool_responses: list[Any] = []
        self._incoming: asyncio.Queue[Any] = asyncio.Queue()

    async def send_realtime_input(self, **kwargs: Any) -> None:
        # Enforce non-negotiable rule: never pass deprecated `media=` key
        assert "media" not in kwargs
        self.realtime_inputs.append(kwargs)

    async def send_tool_response(self, *, function_responses: Any) -> None:
        self.tool_responses.append(function_responses)

    def push_server_message(self, message: Any) -> None:
        self._incoming.put_nowait(message)

    def close_stream(self) -> None:
        self._incoming.put_nowait(None)

    async def receive(self) -> AsyncIterator[Any]:
        while True:
            item = await self._incoming.get()
            if item is None:
                return
            yield item
            # Mirror real google-genai AsyncSession.receive(): stop generator on turn_complete
            sc = getattr(item, "server_content", None)
            if sc is not None and getattr(sc, "turn_complete", False):
                return


class FakeLiveConnector:
    def __init__(self, sessions: list[FakeLiveSession]) -> None:
        self._sessions = sessions
        self.connect_calls: list[dict[str, Any]] = []

    @asynccontextmanager
    async def connect(self, *, model: str, config: Any) -> AsyncIterator[FakeLiveSession]:
        idx = min(len(self.connect_calls), len(self._sessions) - 1)
        session = self._sessions[idx]
        self.connect_calls.append({"model": model, "config": config, "session": session})
        yield session


class FakeGenAIClient:
    def __init__(self, sessions: list[FakeLiveSession] | None = None) -> None:
        self.sessions = sessions or [FakeLiveSession()]
        self.live = FakeLiveConnector(self.sessions)
        self.aio = SimpleNamespace(live=self.live)


def _configure_app(
    tmp_path: Path,
    *,
    token: str = "",
    client: FakeGenAIClient | None = None,
) -> FakeGenAIClient:
    fake_client = client or FakeGenAIClient()
    app.state.settings_override = Settings(
        rova_mode="simulation",
        rova_api_token=token,
        gemini_api_key="test-key",
        gemini_live_model="gemini-4-live",
        gemini_voice_name="Fola",
        vision_frame_fps=10.0,
        reminders_file=str(tmp_path / "reminders.json"),
    )
    app.state.gemini_client_factory = lambda _settings: fake_client
    return fake_client


@pytest.mark.asyncio
async def test_live_manager_multipart_interruption_tools_vision_and_resumption(tmp_path: Path) -> None:
    settings = Settings(
        rova_mode="simulation",
        gemini_api_key="test-key",
        gemini_live_model="gemini-live-1",
        gemini_voice_name="Fola",
        vision_frame_fps=20.0,
        autonomous_max_step_ms=2000,
        reminders_file=str(tmp_path / "reminders.json"),
    )
    state = RobotStateStore(settings)
    reminders = ReminderManager(tmp_path / "reminders.json")
    simulator = SimulatedRobot(state)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    arms = ESP32ArmBridge(state, host="127.0.0.1", port=0)
    hardware = HybridHardwareRouter(
        state=state,
        simulator=simulator,
        chassis=chassis,
        arms=arms,
        mode="simulation",
        autonomous_max_step_ms=2000,
    )
    vision = VisionHub(state, source="browser")
    audio = DualAudioRouter(state, chassis)
    tools = ToolDispatcher(hardware=hardware, state=state, reminders=reminders)

    session_1 = FakeLiveSession()
    session_2 = FakeLiveSession()
    fake_client = FakeGenAIClient([session_1, session_2])
    manager = GeminiLiveManager(
        settings=settings,
        state=state,
        audio=audio,
        tools=tools,
        vision=vision,
        client_factory=lambda _s: fake_client,
        autonomous_interval_s=0.05,
    )
    hardware.register_estop_hook(manager.handle_estop)

    browser_audio: list[bytes] = []
    browser_events: list[dict[str, Any]] = []
    manager.register_ws_client(browser_audio.append, browser_events.append)

    await hardware.start()
    try:
        # Config checks: UPPERCASE thinking_level, Fola voice, proactive_video only in autonomous+vision
        cfg_default = manager.build_live_config()
        assert cfg_default.thinking_config is not None
        assert str(cfg_default.thinking_config.thinking_level).upper().endswith("MINIMAL")
        assert cfg_default.proactivity is None
        assert cfg_default.context_window_compression is not None
        assert cfg_default.session_resumption is not None

        await manager.start_session(vision_enabled=True, autonomous_mode=False)
        assert await manager.wait_connected(timeout=2.0) is True
        assert state.snapshot.gemini_connected is True

        # 1. Multi-part model_turn.parts: BOTH parts must be processed (after stripping leading 4-byte zeros)
        part_zero = SimpleNamespace(inline_data=SimpleNamespace(data=b"\x00\x00\x00\x00"))
        part_a = SimpleNamespace(inline_data=SimpleNamespace(data=b"\x01\x02\x03\x04\x05\x06"))
        part_b = SimpleNamespace(inline_data=SimpleNamespace(data=b"\x07\x08\x09\x0a\x0b\x0c"))
        session_1.push_server_message(
            SimpleNamespace(
                server_content=SimpleNamespace(
                    model_turn=SimpleNamespace(parts=[part_zero, part_a, part_b]),
                    input_transcription=SimpleNamespace(text="Wave hello"),
                    output_transcription=SimpleNamespace(text="Waving now!"),
                    interrupted=False,
                    turn_complete=True,
                    generation_complete=True,
                    interaction_status="IDLE",
                )
            )
        )
        await asyncio.sleep(0.05)
        assert browser_audio == [b"\x01\x02\x03\x04\x05\x06", b"\x07\x08\x09\x0a\x0b\x0c"]
        assert any(
            e.get("type") == "transcript" and e.get("role") == "user" and e.get("text") == "Wave hello"
            for e in browser_events
        )
        assert any(
            e.get("type") == "transcript" and e.get("role") == "model" and e.get("text") == "Waving now!"
            for e in browser_events
        )

        # 2. Barge-in interrupted=True flushes ESP32 token and broadcasts interrupted event
        token_before = chassis.audio_stream_token
        session_1.push_server_message(
            SimpleNamespace(
                server_content=SimpleNamespace(
                    interrupted=True,
                    model_turn=None,
                    input_transcription=None,
                    output_transcription=None,
                    turn_complete=False,
                    generation_complete=False,
                    interaction_status=None,
                )
            )
        )
        await asyncio.sleep(0.05)
        assert chassis.audio_stream_token == token_before + 1
        assert {"type": "interrupted"} in browser_events

        # 3. Tool call executes through ToolDispatcher and sends FunctionResponse
        session_1.push_server_message(
            SimpleNamespace(
                tool_call=SimpleNamespace(
                    function_calls=[
                        SimpleNamespace(
                            id="call-1",
                            name="set_arm_joint",
                            args={"joint": "LG", "angle": 90},
                        )
                    ]
                )
            )
        )
        await asyncio.sleep(0.05)
        assert len(session_1.tool_responses) == 1
        fn_resp = session_1.tool_responses[0][0]
        assert fn_resp.id == "call-1"
        assert fn_resp.name == "set_arm_joint"
        assert fn_resp.response == {"ok": True, "joint": "LG", "angle": 45}
        assert str(fn_resp.scheduling).endswith("WHEN_IDLE")
        assert manager.is_connected is True
        assert any(
            e.get("type") == "tool_call" and e.get("name") == "set_arm_joint" and e.get("result") == "ok"
            for e in browser_events
        )

        # 4. Voice-Only vs Live Vision gating + on-demand snapshot override
        jpeg = _make_jpeg_bytes()
        assert await manager.send_video_frame(jpeg) is True
        assert any("video" in call for call in session_1.realtime_inputs)

        await manager.set_vision_enabled(False)
        video_count_before = sum(1 for call in session_1.realtime_inputs if "video" in call)
        assert await manager.send_video_frame(jpeg) is False
        assert sum(1 for call in session_1.realtime_inputs if "video" in call) == video_count_before

        # Snapshot still sends 1 frame when continuous vision is OFF
        assert await manager.send_vision_snapshot(jpeg, prompt="What is this?") is True
        assert sum(1 for call in session_1.realtime_inputs if "video" in call) == video_count_before + 1
        assert any(call.get("text") == "What is this?" for call in session_1.realtime_inputs)

        # 5. Session resumption handle + GoAway triggers automatic reconnect with handle
        session_1.push_server_message(
            SimpleNamespace(
                session_resumption_update=SimpleNamespace(resumable=True, new_handle="resume-tok-42"),
                go_away=SimpleNamespace(time_left="5s"),
            )
        )
        await asyncio.sleep(0.1)
        assert len(fake_client.live.connect_calls) >= 2
        resumed_cfg = fake_client.live.connect_calls[1]["config"]
        assert resumed_cfg.session_resumption.handle == "resume-tok-42"

        # 6. Autonomous Mode enables vision + proactive_video config; E-STOP cancels it
        await manager.set_autonomous_mode(True, goal="Look around safely")
        assert state.snapshot.autonomous_mode is True
        assert state.snapshot.vision_enabled is True
        cfg_auto = manager.build_live_config()
        assert cfg_auto.proactivity is not None
        assert cfg_auto.proactivity.proactive_video is True

        await hardware.emergency_stop()
        assert state.snapshot.autonomous_mode is False
    finally:
        await manager.stop_session()
        await hardware.stop()


def test_phase2_rest_endpoints_and_ws_live_framing(tmp_path: Path) -> None:
    fake_client = _configure_app(tmp_path, token="")
    jpeg_b64 = base64.b64encode(_make_jpeg_bytes()).decode("ascii")

    try:
        with TestClient(app) as client:
            # Audio routing REST
            r_audio = client.post(
                "/api/audio-routing",
                json={"input": "browser", "output": "browser"},
            )
            assert r_audio.status_code == 200
            assert r_audio.json()["output"] == "browser"

            r_bad_audio = client.post("/api/audio-routing", json={"output": "invalid"})
            assert r_bad_audio.status_code == 422

            # Vision toggle REST
            r_vis = client.post("/api/vision/toggle", json={"enabled": False})
            assert r_vis.status_code == 200
            assert r_vis.json()["vision_enabled"] is False

            # Snapshot fails cleanly with 409 before any frame exists
            r_snap_empty = client.post("/api/vision/snapshot", json={})
            assert r_snap_empty.status_code == 409

            # Autonomous mode forces vision ON
            r_auto = client.post(
                "/api/autonomous",
                json={"enabled": True, "goal": "Greet guests"},
            )
            assert r_auto.status_code == 200
            assert r_auto.json()["autonomous_mode"] is True
            assert r_auto.json()["state"]["vision_enabled"] is True

            # WS /ws/live end-to-end binary PCM + JSON control frames
            with client.websocket_connect("/ws/live") as ws:
                initial = ws.receive_json()
                assert initial["type"] == "session_status"
                assert initial["connected"] is False
                assert initial["model"] == "gemini-4-live"

                ws.send_json(
                    {
                        "type": "session_start",
                        "vision_enabled": False,
                        "autonomous_mode": False,
                    }
                )
                connected_evt = ws.receive_json()
                assert connected_evt == {
                    "type": "session_status",
                    "connected": True,
                    "model": "gemini-4-live",
                }

                session = fake_client.sessions[0]

                # Binary 16 kHz PCM from browser reaches Gemini via send_realtime_input(audio=...)
                ws.send_bytes(b"\x11\x00\x22\x00\x33\x00\x44\x00")
                ws.send_json({"type": "audio_end"})
                ws.send_json({"type": "text", "text": "Namaste ROVA"})

                # video_frame is gated OFF while vision_enabled=False, snapshot overrides it
                ws.send_json({"type": "video_frame", "jpeg_b64": jpeg_b64})
                ws.send_json({"type": "vision_snapshot", "jpeg_b64": jpeg_b64})

                # Switch audio routing + push Gemini 24 kHz PCM back as WS binary frame
                ws.send_json({"type": "set_audio_routing", "input": "browser", "output": "browser"})
                session.push_server_message(
                    SimpleNamespace(
                        server_content=SimpleNamespace(
                            model_turn=SimpleNamespace(
                                parts=[
                                    SimpleNamespace(
                                        inline_data=SimpleNamespace(data=b"\x05\x00\x06\x00\x07\x00")
                                    )
                                ]
                            ),
                            input_transcription=None,
                            output_transcription=None,
                            interrupted=False,
                            turn_complete=True,
                            generation_complete=False,
                            interaction_status=None,
                        )
                    )
                )
                out_pcm = ws.receive_bytes()
                assert out_pcm == b"\x05\x00\x06\x00\x07\x00"

                # Manual interrupt broadcasts interrupted event
                ws.send_json({"type": "interrupt"})
                assert ws.receive_json() == {"type": "interrupted"}

                # Verify inputs sent to Gemini
                assert any("audio" in call for call in session.realtime_inputs)
                assert any(call.get("audio_stream_end") is True for call in session.realtime_inputs)
                assert any(call.get("text") == "Namaste ROVA" for call in session.realtime_inputs)
                # Only 1 video frame sent (from snapshot, NOT from gated video_frame)
                assert sum(1 for call in session.realtime_inputs if "video" in call) == 1

                # REST snapshot now succeeds because VisionHub has the frame
                r_snap_ok = client.post("/api/vision/snapshot", json={})
                assert r_snap_ok.status_code == 200
                assert r_snap_ok.json()["sent_to_gemini"] is True

                ws.send_json({"type": "session_stop"})
                stopped_evt = ws.receive_json()
                assert stopped_evt["type"] == "session_status"
                assert stopped_evt["connected"] is False
    finally:
        app.state.settings_override = None
        app.state.gemini_client_factory = None


def test_ws_live_and_phase2_rest_require_token_when_enabled(tmp_path: Path) -> None:
    _configure_app(tmp_path, token="rova-secret-token")

    try:
        with TestClient(app) as client:
            assert client.post("/api/vision/toggle", json={"enabled": False}).status_code == 401
            assert client.post("/api/autonomous", json={"enabled": False}).status_code == 401
            assert client.post("/api/audio-routing", json={"output": "both"}).status_code == 401

            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect("/ws/live") as ws:
                    ws.receive_json()

            with client.websocket_connect("/ws/live?token=rova-secret-token") as ws:
                msg = ws.receive_json()
                assert msg["type"] == "session_status"
    finally:
        app.state.settings_override = None
        app.state.gemini_client_factory = None
