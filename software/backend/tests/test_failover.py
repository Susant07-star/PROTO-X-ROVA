"""Tests for comma-separated Gemini API key rotation, model fallback, and context carry-over."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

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


def _build_manager(
    tmp_path: Path,
    *,
    api_key: str,
    live_model: str = "gemini-4-live",
    fallback_models: str = "gemini-live-1",
    client_factory: Any,
) -> tuple[GeminiLiveManager, HybridHardwareRouter]:
    settings = Settings(
        rova_mode="simulation",
        gemini_api_key=api_key,
        gemini_live_model=live_model,
        gemini_fallback_models=fallback_models,
        gemini_voice_name="Fola",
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
    )
    vision = VisionHub(state, source="browser")
    audio = DualAudioRouter(state, chassis)
    tools = ToolDispatcher(hardware=hardware, state=state, reminders=reminders)
    manager = GeminiLiveManager(
        settings=settings,
        state=state,
        audio=audio,
        tools=tools,
        vision=vision,
        client_factory=client_factory,
        failover_delay_s=0.01,
    )
    return manager, hardware


def test_settings_parses_comma_separated_keys_and_models():
    s = Settings(
        gemini_api_key=" key-a , your_gemini_api_key_here , key-b , key-a ",
        gemini_api_keys="key-c, key-b",
        gemini_live_model="gemini-4-live",
        gemini_fallback_models="gemini-live-1, gemini-4-live, custom-live-model",
    )
    assert s.resolved_api_keys == ["key-a", "key-b", "key-c"]
    assert s.resolved_live_models == ["gemini-4-live", "gemini-live-1", "custom-live-model"]


@pytest.mark.asyncio
async def test_api_key_failover_carries_over_conversation_context(tmp_path: Path):
    """When key #1 hits a rate limit mid-session, ROVA switches to key #2 with full context."""
    attempts: list[tuple[str, str, str, Any]] = []  # (api_key, model, sys_instruction, resume_handle)

    class ScriptedSession:
        def __init__(self, items: list[Any], *, raise_after: Exception | None = None) -> None:
            self._queue: asyncio.Queue[Any] = asyncio.Queue()
            for item in items:
                self._queue.put_nowait(item)
            if raise_after is not None:
                self._queue.put_nowait(raise_after)

        async def send_realtime_input(self, **kwargs: Any) -> None:
            assert "media" not in kwargs

        async def send_tool_response(self, *, function_responses: Any) -> None:
            pass

        async def receive(self) -> AsyncIterator[Any]:
            while True:
                item = await self._queue.get()
                if isinstance(item, Exception):
                    raise item
                if item is None:
                    return
                yield item

    session_key1 = ScriptedSession(
        [
            SimpleNamespace(
                session_resumption_update=SimpleNamespace(resumable=True, new_handle="k1-handle"),
                server_content=SimpleNamespace(
                    model_turn=None,
                    input_transcription=SimpleNamespace(text="My name is Sushant"),
                    output_transcription=SimpleNamespace(text="Nice to meet you, Sushant!"),
                    interrupted=False,
                    turn_complete=True,
                    generation_complete=True,
                    interaction_status="IDLE",
                ),
            )
        ],
        raise_after=RuntimeError("429 RESOURCE_EXHAUSTED: rate limit exceeded on key 1"),
    )
    session_key2 = ScriptedSession([])

    def factory(_settings: Settings, api_key: str) -> Any:
        @asynccontextmanager
        async def connect(*, model: str, config: Any) -> AsyncIterator[Any]:
            sys_text = config.system_instruction.parts[0].text
            resume_handle = config.session_resumption.handle if config.session_resumption else None
            attempts.append((api_key, model, sys_text, resume_handle))
            if api_key == "key-1":
                yield session_key1
            else:
                yield session_key2

        return SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect)))

    manager, hardware = _build_manager(
        tmp_path,
        api_key="key-1, key-2",
        live_model="gemini-4-live",
        fallback_models="gemini-live-1",
        client_factory=factory,
    )
    await hardware.start()
    try:
        await manager.start_session(vision_enabled=False)
        for _ in range(40):
            if len(attempts) >= 2 and manager.is_connected:
                break
            await asyncio.sleep(0.02)

        assert len(attempts) >= 2
        assert attempts[0][0] == "key-1"
        assert attempts[0][1] == "gemini-4-live"

        # Key #2 takes over on same primary model, WITHOUT key #1's resumption handle, WITH full context!
        assert attempts[1][0] == "key-2"
        assert attempts[1][1] == "gemini-4-live"
        assert attempts[1][3] is None
        carried_prompt = attempts[1][2]
        assert "My name is Sushant" in carried_prompt
        assert "Nice to meet you, Sushant!" in carried_prompt
        assert manager.active_model == "gemini-4-live"
        assert manager.active_key_index == 1
    finally:
        await manager.stop_session()
        await hardware.stop()


@pytest.mark.asyncio
async def test_model_fallback_triggers_after_all_keys_fail_on_primary_model(tmp_path: Path):
    """After ALL keys fail on gemini-4-live, ROVA automatically switches to gemini-live-1."""
    attempts: list[tuple[str, str]] = []
    events: list[dict[str, Any]] = []

    class IdleSession:
        def __init__(self) -> None:
            self._queue: asyncio.Queue[Any] = asyncio.Queue()

        async def send_realtime_input(self, **kwargs: Any) -> None:
            pass

        async def send_tool_response(self, *, function_responses: Any) -> None:
            pass

        async def receive(self) -> AsyncIterator[Any]:
            await self._queue.get()
            if False:
                yield None

    def factory(_settings: Settings, api_key: str) -> Any:
        @asynccontextmanager
        async def connect(*, model: str, config: Any) -> AsyncIterator[Any]:
            attempts.append((model, api_key))
            if model == "gemini-4-live":
                raise RuntimeError(f"429 quota exceeded for {model} on {api_key}")
            yield IdleSession()

        return SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect)))

    manager, hardware = _build_manager(
        tmp_path,
        api_key="key-1, key-2",
        live_model="gemini-4-live",
        fallback_models="gemini-live-1",
        client_factory=factory,
    )
    manager.register_ws_client(lambda _b: None, events.append)
    await hardware.start()
    try:
        await manager.start_session(vision_enabled=False)
        assert await manager.wait_connected(timeout=2.0) is True

        # Exact expected order: try ALL keys on primary model first, then switch model!
        assert attempts == [
            ("gemini-4-live", "key-1"),
            ("gemini-4-live", "key-2"),
            ("gemini-live-1", "key-1"),
        ]
        assert manager.active_model == "gemini-live-1"
        assert manager.active_key_index == 0
        assert any(
            e.get("type") == "session_status"
            and e.get("connected") is True
            and e.get("model") == "gemini-live-1"
            for e in events
        )
    finally:
        await manager.stop_session()
        await hardware.stop()


@pytest.mark.asyncio
async def test_all_keys_and_models_exhausted_reports_error_cleanly(tmp_path: Path):
    """When every (model, key) fails, manager stops cleanly and emits an error without looping."""
    attempts: list[tuple[str, str]] = []
    events: list[dict[str, Any]] = []

    def factory(_settings: Settings, api_key: str) -> Any:
        @asynccontextmanager
        async def connect(*, model: str, config: Any) -> AsyncIterator[Any]:
            attempts.append((model, api_key))
            raise RuntimeError("429 rate limited")
            yield  # pragma: no cover

        return SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect)))

    manager, hardware = _build_manager(
        tmp_path,
        api_key="k1,k2",
        live_model="gemini-4-live",
        fallback_models="gemini-live-1",
        client_factory=factory,
    )
    manager.register_ws_client(lambda _b: None, events.append)
    await hardware.start()
    try:
        await manager.start_session(vision_enabled=False)
        for _ in range(50):
            if not manager.is_running:
                break
            await asyncio.sleep(0.02)

        assert manager.is_running is False
        assert attempts == [
            ("gemini-4-live", "k1"),
            ("gemini-4-live", "k2"),
            ("gemini-live-1", "k1"),
            ("gemini-live-1", "k2"),
        ]
        assert any(e.get("type") == "error" for e in events)
    finally:
        await manager.stop_session()
        await hardware.stop()
