"""Gemini Live API (v1beta) session manager, vision gating, and guarded Autonomous Mode."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
import inspect
import logging
import time
from typing import Any

from google import genai
from google.genai import types

from app.core.config import Settings
from app.core.reminders import ReminderItem
from app.core.state import RobotStateStore
from app.gemini.audio import DualAudioRouter, EventCallback, PCMCallback
from app.gemini.prompts import build_system_instruction, load_robot_profile
from app.gemini.tools import ToolDispatcher, build_gemini_tools
from app.vision.hub import VisionHub

logger = logging.getLogger(__name__)

ClientFactory = Callable[[Settings], Any]
_MAX_RECONNECT_ATTEMPTS = 3


def _default_client_factory(settings: Settings) -> genai.Client:
    """Create a google-genai Client strictly pinned to v1beta for Gemini Live API."""
    api_key = settings.gemini_api_key.strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is not configured in .env. Add a valid key before starting a Live session."
        )
    return genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})


async def _emit_maybe_async(callback: EventCallback, event: dict[str, Any]) -> None:
    result = callback(event)
    if inspect.isawaitable(result):
        await result


class GeminiLiveManager:
    """Manages the Gemini Live v1beta WebSocket session, tools, vision gating, and autonomous loop."""

    def __init__(
        self,
        settings: Settings,
        state: RobotStateStore,
        audio: DualAudioRouter,
        tools: ToolDispatcher,
        vision: VisionHub,
        *,
        client_factory: ClientFactory | None = None,
        autonomous_interval_s: float = 4.0,
    ) -> None:
        self._settings = settings
        self._state = state
        self._audio = audio
        self._tools = tools
        self._vision = vision
        self._client_factory = client_factory or _default_client_factory
        self._autonomous_interval_s = max(0.05, autonomous_interval_s)

        self._profile_text = load_robot_profile(settings.resolve_path(settings.robot_profile_path))
        self._event_sinks: set[EventCallback] = set()

        self._session: Any | None = None
        self._session_task: asyncio.Task[None] | None = None
        self._vision_pump_task: asyncio.Task[None] | None = None
        self._autonomous_task: asyncio.Task[None] | None = None
        self._connected_event = asyncio.Event()

        self._running = False
        self._model_idle = True
        self._resumption_handle: str | None = None
        self._last_video_sent_ts: float = 0.0
        self._send_lock = asyncio.Lock()

        # Route incoming mic audio (from browser or ESP32) directly into Gemini Live
        self._audio.set_gemini_audio_sink(self.send_audio_chunk)

    @property
    def is_connected(self) -> bool:
        return self._session is not None and self._state.snapshot.gemini_connected

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def resumption_handle(self) -> str | None:
        return self._resumption_handle

    def register_ws_client(
        self,
        on_audio_out: PCMCallback,
        on_event_out: EventCallback,
    ) -> None:
        """Attach a /ws/live client to both audio output and JSON status/transcript events."""
        self._event_sinks.add(on_event_out)
        self._audio.register_browser_client(on_audio_out, on_event_out)

    def unregister_ws_client(
        self,
        on_audio_out: PCMCallback,
        on_event_out: EventCallback,
    ) -> None:
        """Detach a /ws/live client cleanly."""
        self._event_sinks.discard(on_event_out)
        self._audio.unregister_browser_client(on_audio_out, on_event_out)

    async def broadcast_event(self, event: dict[str, Any]) -> None:
        """Emit a JSON event frame to all connected /ws/live clients."""
        if not self._event_sinks:
            return
        await asyncio.gather(
            *(_emit_maybe_async(sink, event) for sink in tuple(self._event_sinks)),
            return_exceptions=True,
        )

    def build_live_config(self, *, resumption_handle: str | None = None) -> types.LiveConnectConfig:
        """Build a spec-compliant BidiGenerateContent LiveConnectConfig for v1beta."""
        snap = self._state.snapshot
        system_text = build_system_instruction(
            self._profile_text,
            autonomous_mode=snap.autonomous_mode,
            autonomous_goal=snap.autonomous_goal,
            vision_enabled=snap.vision_enabled,
            autonomous_max_step_ms=self._settings.autonomous_max_step_ms,
        )
        proactivity = (
            types.ProactivityConfig(proactive_video=True)
            if (snap.autonomous_mode and snap.vision_enabled)
            else None
        )
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=self._settings.gemini_voice_name
                    )
                )
            ),
            system_instruction=types.Content(parts=[types.Part(text=system_text)]),
            tools=build_gemini_tools(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()
            ),
            session_resumption=types.SessionResumptionConfig(handle=resumption_handle),
            # BidiGenerateContent requires UPPERCASE thinking_level (lowercase fails with WS 1007).
            thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            proactivity=proactivity,
        )

    async def start_session(
        self,
        *,
        vision_enabled: bool | None = None,
        autonomous_mode: bool | None = None,
        autonomous_goal: str | None = None,
    ) -> None:
        """Start (or restart) the background Gemini Live session."""
        snap = self._state.snapshot
        next_auto = snap.autonomous_mode if autonomous_mode is None else bool(autonomous_mode)
        next_vision = (
            True
            if next_auto
            else (snap.vision_enabled if vision_enabled is None else bool(vision_enabled))
        )
        next_goal = (
            snap.autonomous_goal
            if autonomous_goal is None
            else autonomous_goal.strip()
        )
        if not next_auto:
            next_goal = ""

        # Validate client creation synchronously before mutating state so missing API key fails cleanly
        client = self._client_factory(self._settings)

        self._state.update(
            vision_enabled=next_vision,
            autonomous_mode=next_auto,
            autonomous_goal=next_goal,
        )

        if self._running:
            await self.stop_session()

        self._running = True
        self._model_idle = True
        self._connected_event.clear()
        self._session_task = asyncio.create_task(
            self._run_session_loop(client),
            name="gemini-live-session",
        )
        if self._vision.source.lower() != "browser":
            self._vision_pump_task = asyncio.create_task(
                self._vision_pump_loop(),
                name="gemini-vision-pump",
            )
        if next_auto:
            self._start_autonomous_task()

    async def stop_session(self) -> None:
        """Stop the Gemini Live session, autonomous loop, and vision pump cleanly."""
        self._running = False
        self._stop_autonomous_task()

        for task_attr in ("_vision_pump_task", "_session_task"):
            task: asyncio.Task[None] | None = getattr(self, task_attr)
            if task is not None and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            setattr(self, task_attr, None)

        self._session = None
        self._resumption_handle = None
        self._connected_event.clear()
        self._state.update(gemini_connected=False)
        await self.broadcast_event(
            {
                "type": "session_status",
                "connected": False,
                "model": self._settings.gemini_live_model,
            }
        )

    async def wait_connected(self, timeout: float = 5.0) -> bool:
        """Wait until the Gemini Live session finishes connecting."""
        try:
            await asyncio.wait_for(self._connected_event.wait(), timeout=timeout)
            return self.is_connected
        except asyncio.TimeoutError:
            return False

    async def send_audio_chunk(self, pcm_16k: bytes) -> bool:
        """Send 16 kHz Int16 LE mono PCM audio to Gemini via send_realtime_input(audio=...)."""
        session = self._session
        if session is None or not pcm_16k:
            return False
        async with self._send_lock:
            if self._session is not session:
                return False
            await session.send_realtime_input(
                audio=types.Blob(data=pcm_16k, mime_type="audio/pcm;rate=16000")
            )
        return True

    async def send_audio_end(self) -> bool:
        """Signal push-to-talk audio turn end via send_realtime_input(audio_stream_end=True)."""
        session = self._session
        if session is None:
            return False
        async with self._send_lock:
            if self._session is not session:
                return False
            await session.send_realtime_input(audio_stream_end=True)
        return True

    async def send_text(self, text: str) -> bool:
        """Send a user text turn to Gemini via send_realtime_input(text=...)."""
        clean = text.strip()
        session = self._session
        if session is None or not clean:
            return False
        async with self._send_lock:
            if self._session is not session:
                return False
            self._model_idle = False
            await session.send_realtime_input(text=clean)
        return True

    async def send_video_frame(self, jpeg_bytes: bytes, *, force: bool = False) -> bool:
        """Send a JPEG frame to Gemini when vision_enabled is ON (or force=True for snapshots)."""
        if not jpeg_bytes:
            return False
        if not force and not self._state.snapshot.vision_enabled:
            return False

        now = time.monotonic()
        min_interval = 1.0 / max(0.2, self._settings.vision_frame_fps)
        if not force and (now - self._last_video_sent_ts) < (min_interval * 0.85):
            return False

        session = self._session
        if session is None:
            return False
        async with self._send_lock:
            if self._session is not session:
                return False
            await session.send_realtime_input(
                video=types.Blob(data=jpeg_bytes, mime_type="image/jpeg")
            )
            self._last_video_sent_ts = now
        return True

    async def send_vision_snapshot(
        self,
        jpeg_bytes: bytes | None = None,
        *,
        prompt: str | None = None,
    ) -> bool:
        """Send a single on-demand JPEG frame to Gemini even if continuous vision is OFF."""
        frame = jpeg_bytes
        if frame is not None:
            frame = await self._vision.update_frame(frame)
        else:
            frame = self._vision.get_latest_frame()

        if frame is None:
            raise ValueError("No camera frame available for snapshot")

        sent = await self.send_video_frame(frame, force=True)
        if sent and prompt:
            await self.send_text(prompt)
        return sent

    async def set_vision_enabled(self, enabled: bool) -> bool:
        """Toggle Continuous Live Vision ON/OFF live; disabling vision also disables autonomous mode."""
        flag = bool(enabled)
        if not flag and self._state.snapshot.autonomous_mode:
            self._stop_autonomous_task()
            self._state.update(vision_enabled=False, autonomous_mode=False, autonomous_goal="")
        else:
            self._state.update(vision_enabled=flag)

        # If Vision was just enabled mid-session and a camera frame already exists, push it right away
        if flag and self.is_connected:
            frame = self._vision.get_latest_frame()
            if frame is not None:
                await self.send_video_frame(frame, force=True)
        return flag

    async def set_autonomous_mode(self, enabled: bool, goal: str = "") -> tuple[bool, str]:
        """Start or stop guarded Autonomous Mode (forcing vision ON when enabled)."""
        if enabled:
            clean_goal = goal.strip() or "Observe surroundings safely and assist nearby people."
            self._state.update(
                autonomous_mode=True,
                autonomous_goal=clean_goal,
                vision_enabled=True,
            )
            self._start_autonomous_task()
            if self.is_connected:
                await self.send_text(
                    f"[AUTONOMOUS MODE ENABLED] Goal: {clean_goal}. "
                    "Use short safe movement steps and observe camera frames before acting."
                )
            return True, clean_goal

        self._stop_autonomous_task()
        self._state.update(autonomous_mode=False, autonomous_goal="")
        return False, ""

    async def handle_manual_interrupt(self) -> None:
        """Flush browser and ESP32 speaker playback immediately on user interrupt."""
        self._model_idle = True
        await self._audio.handle_interruption()

    async def handle_estop(self) -> None:
        """E-STOP hook: cancel autonomous loop and immediately flush all active audio queues."""
        self._stop_autonomous_task()
        self._model_idle = True
        await self._audio.handle_interruption()

    async def handle_due_reminder(self, reminder: ReminderItem) -> None:
        """Announce a due reminder aloud through the active Gemini Live session."""
        if self.is_connected:
            await self.send_text(
                f"[REMINDER DUE NOW ({reminder.time_24h})] Please announce aloud: {reminder.message}"
            )

    def _start_autonomous_task(self) -> None:
        self._stop_autonomous_task()
        self._autonomous_task = asyncio.create_task(
            self._autonomous_loop(),
            name="gemini-autonomous-loop",
        )

    def _stop_autonomous_task(self) -> None:
        task = self._autonomous_task
        if task is not None and not task.done():
            task.cancel()
        self._autonomous_task = None

    async def _autonomous_loop(self) -> None:
        """Periodically prompt Gemini with fresh observations while Autonomous Mode is active."""
        try:
            while self._state.snapshot.autonomous_mode:
                await asyncio.sleep(self._autonomous_interval_s)
                snap = self._state.snapshot
                if not snap.autonomous_mode:
                    break
                if not self.is_connected or not self._model_idle:
                    continue
                frame = self._vision.get_latest_frame()
                if frame is not None:
                    await self.send_video_frame(frame, force=True)
                obstacle_note = (
                    " WARNING: Front obstacle sensor is BLOCKED; do not move forward."
                    if snap.obstacle_blocked
                    else ""
                )
                await self.send_text(
                    f"[AUTONOMOUS TICK] Goal: {snap.autonomous_goal}.{obstacle_note} "
                    "Evaluate what you see and take one brief safe step or wait if no action is needed."
                )
        except asyncio.CancelledError:
            pass

    async def _vision_pump_loop(self) -> None:
        """Forward frames pulled by VisionHub (local webcam / IP cam) to Gemini when vision is ON."""
        try:
            last_ts = 0.0
            while self._running:
                interval = 1.0 / max(0.2, self._settings.vision_frame_fps)
                await asyncio.sleep(interval)
                if not self.is_connected or not self._state.snapshot.vision_enabled:
                    continue
                frame = self._vision.get_latest_frame()
                ts = self._vision.last_frame_ts
                if frame is not None and ts > last_ts:
                    sent = await self.send_video_frame(frame, force=False)
                    if sent:
                        last_ts = ts
        except asyncio.CancelledError:
            pass

    async def _run_session_loop(self, client: Any) -> None:
        """Maintain the Gemini Live connection with Session Resumption on GoAway."""
        attempts = 0
        try:
            while self._running:
                config = self.build_live_config(resumption_handle=self._resumption_handle)
                reconnect_requested = False
                try:
                    async with client.aio.live.connect(
                        model=self._settings.gemini_live_model,
                        config=config,
                    ) as session:
                        self._session = session
                        attempts = 0
                        self._audio.reset_turn()
                        self._state.update(gemini_connected=True)
                        self._connected_event.set()
                        await self.broadcast_event(
                            {
                                "type": "session_status",
                                "connected": True,
                                "model": self._settings.gemini_live_model,
                            }
                        )

                        while self._running and not reconnect_requested:
                            received_any = False
                            async for response in session.receive():
                                received_any = True
                                attempts = 0
                                if not self._running:
                                    break
                                should_reconnect = await self.process_server_message(
                                    session, response
                                )
                                if should_reconnect:
                                    reconnect_requested = True
                                    break
                            if not received_any:
                                # Underlying WebSocket closed cleanly (e.g. idle timeout).
                                # Keep Hands-Free session alive by reconnecting until manually stopped.
                                if self._running and self._resumption_handle:
                                    attempts += 1
                                    if attempts <= _MAX_RECONNECT_ATTEMPTS:
                                        reconnect_requested = True
                                        await asyncio.sleep(0.5)
                                break
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    attempts += 1
                    logger.warning("Gemini Live session error (attempt %s): %s", attempts, exc)
                    await self.broadcast_event({"type": "error", "message": str(exc)})
                    if not self._running or attempts > _MAX_RECONNECT_ATTEMPTS:
                        break
                    await asyncio.sleep(min(2.0 * attempts, 5.0))
                    continue
                finally:
                    self._session = None
                    self._connected_event.clear()

                if not self._running or not reconnect_requested:
                    break
        finally:
            self._running = False
            self._session = None
            self._state.update(gemini_connected=False)
            await self.broadcast_event(
                {
                    "type": "session_status",
                    "connected": False,
                    "model": self._settings.gemini_live_model,
                }
            )

    async def process_server_message(self, session: Any, response: Any) -> bool:
        """Process one LiveServerMessage; returns True if GoAway requires resumption reconnect."""
        # 1. Session resumption handle updates
        resumption = getattr(response, "session_resumption_update", None)
        if resumption is not None:
            new_handle = getattr(resumption, "new_handle", None)
            resumable = getattr(resumption, "resumable", False)
            if resumable and new_handle:
                self._resumption_handle = str(new_handle)

        # 2. Server content (audio parts, transcriptions, barge-in interruption, turn state)
        sc = getattr(response, "server_content", None)
        if sc is not None:
            if getattr(sc, "interrupted", False):
                self._model_idle = True
                await self._audio.handle_interruption()

            model_turn = getattr(sc, "model_turn", None)
            if model_turn is not None:
                parts = getattr(model_turn, "parts", None) or ()
                for part in parts:
                    inline_data = getattr(part, "inline_data", None)
                    raw_audio = getattr(inline_data, "data", None) if inline_data is not None else None
                    if raw_audio:
                        self._model_idle = False
                        await self._audio.route_gemini_output(raw_audio)

            interim_in = getattr(sc, "interim_input_transcription", None)
            if interim_in is not None and getattr(interim_in, "text", None):
                await self.broadcast_event(
                    {
                        "type": "transcript",
                        "role": "user",
                        "text": interim_in.text,
                        "final": False,
                    }
                )

            input_tx = getattr(sc, "input_transcription", None)
            if input_tx is not None and getattr(input_tx, "text", None):
                await self.broadcast_event(
                    {
                        "type": "transcript",
                        "role": "user",
                        "text": input_tx.text,
                        "final": True,
                    }
                )

            turn_complete = bool(getattr(sc, "turn_complete", False))
            gen_complete = bool(getattr(sc, "generation_complete", False))
            interaction_status = getattr(sc, "interaction_status", None)
            status_str = str(interaction_status).upper() if interaction_status is not None else ""
            is_idle_status = status_str.endswith("IDLE") and bool(status_str)
            is_in_progress = status_str.endswith("IN_PROGRESS")

            output_tx = getattr(sc, "output_transcription", None)
            if output_tx is not None and getattr(output_tx, "text", None):
                await self.broadcast_event(
                    {
                        "type": "transcript",
                        "role": "model",
                        "text": output_tx.text,
                        "final": bool(turn_complete or gen_complete or is_idle_status),
                    }
                )

            if is_in_progress:
                self._model_idle = False
            if turn_complete or is_idle_status:
                self._model_idle = True
                self._audio.reset_turn()

        # 3. NON_BLOCKING Tool calls
        tool_call = getattr(response, "tool_call", None)
        if tool_call is not None:
            function_calls = getattr(tool_call, "function_calls", None) or ()
            if function_calls:
                await self._handle_tool_calls(session, function_calls)

        # 4. GoAway graceful reconnect signal
        if getattr(response, "go_away", None) is not None:
            logger.info("Received Gemini Live GoAway; reconnecting with resumption handle")
            return True

        return False

    async def _handle_tool_calls(self, session: Any, function_calls: Any) -> None:
        responses: list[types.FunctionResponse] = []
        for fc in function_calls:
            name = str(getattr(fc, "name", ""))
            call_id = getattr(fc, "id", None)
            args = dict(getattr(fc, "args", None) or {})
            result = await self._tools.execute(name, args)
            await self.broadcast_event(
                {
                    "type": "tool_call",
                    "name": name,
                    "args": args,
                    "result": "ok" if result.get("ok") else str(result.get("error", "error")),
                }
            )
            responses.append(
                types.FunctionResponse(
                    id=call_id,
                    name=name,
                    response=result,
                    scheduling=types.FunctionResponseScheduling.WHEN_IDLE,
                )
            )

        if responses:
            async with self._send_lock:
                if self._session is session:
                    await session.send_tool_response(function_responses=responses)
