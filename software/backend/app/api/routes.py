"""REST control endpoints, /video_feed MJPEG stream, /ws/telemetry, and /ws/live."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import (
    AppServices,
    AudioDep,
    HardwareDep,
    LiveDep,
    RemindersDep,
    SettingsDep,
    StateDep,
    VisionDep,
    require_bearer_token,
    require_media_token,
    verify_ws_token,
)
from app.core.config import AudioInputMode, AudioOutputMode
from app.core.reminders import ReminderItem
from app.core.safety import DriveCommand, GestureName, JointCode
from app.core.state import RobotStateSnapshot
from app.hardware.base import HardwareNotConnectedError

router = APIRouter()
api_router = APIRouter(prefix="/api", dependencies=[Depends(require_bearer_token)])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    auth_required: bool


class MoveRequest(BaseModel):
    cmd: str
    duration: int = 0


class MoveResponse(BaseModel):
    ok: bool = True
    cmd: DriveCommand
    duration: int
    state: RobotStateSnapshot


class ArmRequest(BaseModel):
    joint: str
    angle: int


class ArmResponse(BaseModel):
    ok: bool = True
    joint: JointCode
    angle: int
    state: RobotStateSnapshot


class GestureRequest(BaseModel):
    gesture: str


class GestureResponse(BaseModel):
    ok: bool = True
    gesture: GestureName


class StopResponse(BaseModel):
    ok: bool = True
    stopped: bool = True
    state: RobotStateSnapshot


class AudioRoutingRequest(BaseModel):
    input: str | None = None
    output: str | None = None


class AudioRoutingResponse(BaseModel):
    ok: bool = True
    input: AudioInputMode
    output: AudioOutputMode
    state: RobotStateSnapshot


class VisionToggleRequest(BaseModel):
    enabled: bool


class VisionToggleResponse(BaseModel):
    ok: bool = True
    vision_enabled: bool
    state: RobotStateSnapshot


class VisionSnapshotRequest(BaseModel):
    jpeg_b64: str | None = None
    prompt: str | None = None


class VisionSnapshotResponse(BaseModel):
    ok: bool = True
    sent_to_gemini: bool
    has_frame: bool = True


class AutonomousRequest(BaseModel):
    enabled: bool
    goal: str = ""


class AutonomousResponse(BaseModel):
    ok: bool = True
    autonomous_mode: bool
    autonomous_goal: str
    state: RobotStateSnapshot


class RemindersResponse(BaseModel):
    reminders: list[ReminderItem]


class DismissReminderRequest(BaseModel):
    id: str


class DismissReminderResponse(BaseModel):
    ok: bool = True
    id: str


@router.get("/api/health", response_model=HealthResponse, tags=["system"])
async def health_check(settings: SettingsDep) -> HealthResponse:
    """Public health check reporting server readiness and whether ROVA_API_TOKEN is enabled."""
    return HealthResponse(status="ok", auth_required=settings.auth_required)


@api_router.get("/status", response_model=RobotStateSnapshot, tags=["telemetry"])
async def get_robot_status(state: StateDep) -> RobotStateSnapshot:
    """Return the full current RobotState snapshot."""
    return state.snapshot


@api_router.post("/move", response_model=MoveResponse, tags=["control"])
async def move_robot(
    payload: MoveRequest,
    hardware: HardwareDep,
    state: StateDep,
) -> MoveResponse:
    """Manual chassis drive command (duration clamped to 0-10,000 ms; 0 = hold until S)."""
    try:
        cmd, duration = await hardware.move(payload.cmd, payload.duration, source="manual")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except HardwareNotConnectedError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return MoveResponse(cmd=cmd, duration=duration, state=state.snapshot)


@api_router.post("/arm", response_model=ArmResponse, tags=["control"])
async def set_arm_joint(
    payload: ArmRequest,
    hardware: HardwareDep,
    state: StateDep,
) -> ArmResponse:
    """Set a single 8-DOF arm servo target (LG/RG strictly clamped to 0-45 deg)."""
    try:
        joint, angle = await hardware.set_arm_joint(payload.joint, payload.angle)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except HardwareNotConnectedError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return ArmResponse(joint=joint, angle=angle, state=state.snapshot)


@api_router.post("/gesture", response_model=GestureResponse, tags=["control"])
async def trigger_gesture(
    payload: GestureRequest,
    hardware: HardwareDep,
) -> GestureResponse:
    """Trigger a validated multi-joint arm gesture macro asynchronously."""
    try:
        gesture = await hardware.perform_gesture(payload.gesture)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except HardwareNotConnectedError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return GestureResponse(gesture=gesture)


@api_router.post("/stop", response_model=StopResponse, tags=["control"])
async def emergency_stop(hardware: HardwareDep, state: StateDep) -> StopResponse:
    """Global E-STOP: halts motors, clears queue, cancels gestures, autonomous mode, & audio."""
    await hardware.emergency_stop()
    return StopResponse(state=state.snapshot)


@api_router.post("/audio-routing", response_model=AudioRoutingResponse, tags=["gemini"])
async def set_audio_routing(
    payload: AudioRoutingRequest,
    audio: AudioDep,
    state: StateDep,
) -> AudioRoutingResponse:
    """Switch mic input (browser|esp32) and speaker output (browser|esp32|both) live."""
    try:
        audio_in, audio_out = audio.set_routing(payload.input, payload.output)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return AudioRoutingResponse(input=audio_in, output=audio_out, state=state.snapshot)


@api_router.post("/vision/toggle", response_model=VisionToggleResponse, tags=["gemini"])
async def toggle_vision(
    payload: VisionToggleRequest,
    live: LiveDep,
    state: StateDep,
) -> VisionToggleResponse:
    """Switch between Continuous Live Vision and Voice-Only Mode live."""
    enabled = await live.set_vision_enabled(payload.enabled)
    return VisionToggleResponse(vision_enabled=enabled, state=state.snapshot)


@api_router.post("/vision/snapshot", response_model=VisionSnapshotResponse, tags=["gemini"])
async def vision_snapshot(
    vision: VisionDep,
    live: LiveDep,
    payload: VisionSnapshotRequest | None = None,
) -> VisionSnapshotResponse:
    """Send a single JPEG frame to Gemini on demand (works even when continuous vision is OFF)."""
    req = payload or VisionSnapshotRequest()
    try:
        if req.jpeg_b64:
            await vision.update_frame_b64(req.jpeg_b64)
        sent = await live.send_vision_snapshot(
            prompt=req.prompt or "Briefly describe what you see in this snapshot."
        )
    except ValueError as exc:
        detail = str(exc)
        code = (
            status.HTTP_409_CONFLICT
            if "No camera frame available" in detail
            else status.HTTP_422_UNPROCESSABLE_CONTENT
        )
        raise HTTPException(status_code=code, detail=detail) from exc
    return VisionSnapshotResponse(sent_to_gemini=sent)


@api_router.post("/autonomous", response_model=AutonomousResponse, tags=["gemini"])
async def set_autonomous_mode(
    payload: AutonomousRequest,
    live: LiveDep,
    state: StateDep,
) -> AutonomousResponse:
    """Start or stop True Autonomous Mode (forces continuous vision ON when enabled)."""
    enabled, goal = await live.set_autonomous_mode(payload.enabled, payload.goal)
    return AutonomousResponse(
        autonomous_mode=enabled,
        autonomous_goal=goal,
        state=state.snapshot,
    )


@api_router.get("/reminders", response_model=RemindersResponse, tags=["reminders"])
async def list_reminders(reminders: RemindersDep) -> RemindersResponse:
    """List all active (non-dismissed) reminders."""
    return RemindersResponse(reminders=await reminders.list_active())


@api_router.post("/reminders/dismiss", response_model=DismissReminderResponse, tags=["reminders"])
async def dismiss_reminder(
    payload: DismissReminderRequest,
    reminders: RemindersDep,
) -> DismissReminderResponse:
    """Dismiss a reminder by ID."""
    dismissed = await reminders.dismiss(payload.id)
    if not dismissed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
    return DismissReminderResponse(id=payload.id)


@router.get(
    "/video_feed",
    dependencies=[Depends(require_media_token)],
    tags=["vision"],
)
async def video_feed(vision: VisionDep) -> StreamingResponse:
    """Live MJPEG stream (`multipart/x-mixed-replace; boundary=frame`)."""
    return StreamingResponse(
        vision.mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.websocket("/ws/telemetry")
async def telemetry_websocket(websocket: WebSocket) -> None:
    """Push live RobotState snapshots over WebSocket on every state change."""
    services: AppServices = websocket.app.state.services
    if not await verify_ws_token(websocket, services.settings):
        return

    await websocket.accept()
    await websocket.send_json(services.state.snapshot.model_dump(mode="json"))

    async def _watch_disconnect() -> None:
        try:
            while True:
                msg = await websocket.receive()
                if msg.get("type") == "websocket.disconnect":
                    return
        except (WebSocketDisconnect, RuntimeError):
            return

    disconnect_task = asyncio.create_task(_watch_disconnect())
    try:
        async with services.state.subscribe() as queue:
            while not disconnect_task.done():
                get_task = asyncio.create_task(queue.get())
                done, _ = await asyncio.wait(
                    {get_task, disconnect_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if disconnect_task in done:
                    get_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await get_task
                    break
                snapshot = get_task.result()
                await websocket.send_json(snapshot.model_dump(mode="json"))
    except WebSocketDisconnect:
        pass
    finally:
        if not disconnect_task.done():
            disconnect_task.cancel()
            with suppress(asyncio.CancelledError):
                await disconnect_task


async def _handle_live_ws_json(
    services: AppServices,
    data: dict[str, Any],
    send_json: Any,
) -> None:
    msg_type = str(data.get("type", "")).strip()
    if msg_type == "session_start":
        await services.live.start_session(
            vision_enabled=data.get("vision_enabled"),
            autonomous_mode=data.get("autonomous_mode"),
            autonomous_goal=data.get("goal"),
        )
    elif msg_type == "session_stop":
        await services.live.stop_session()
    elif msg_type == "text":
        await services.live.send_text(str(data.get("text", "")))
    elif msg_type == "video_frame":
        jpeg_b64 = str(data.get("jpeg_b64", ""))
        frame = await services.vision.update_frame_b64(jpeg_b64)
        await services.live.send_video_frame(frame, force=False)
    elif msg_type == "camera_stop":
        if services.vision.source == "browser":
            services.state.update(camera_connected=False)
    elif msg_type == "vision_snapshot":
        jpeg_b64 = data.get("jpeg_b64")
        if jpeg_b64:
            await services.vision.update_frame_b64(str(jpeg_b64))
        prompt = data.get("prompt")
        await services.live.send_vision_snapshot(prompt=str(prompt) if prompt else None)
    elif msg_type == "set_vision_enabled":
        await services.live.set_vision_enabled(bool(data.get("enabled", True)))
    elif msg_type == "set_autonomous_mode":
        await services.live.set_autonomous_mode(
            bool(data.get("enabled", False)),
            str(data.get("goal", "")),
        )
    elif msg_type == "set_audio_routing":
        services.audio.set_routing(data.get("input"), data.get("output"))
    elif msg_type == "audio_end":
        await services.live.send_audio_end()
    elif msg_type == "interrupt":
        await services.live.handle_manual_interrupt()
    else:
        await send_json({"type": "error", "message": f"Unknown message type: {msg_type!r}"})


@router.websocket("/ws/live")
async def live_websocket(websocket: WebSocket) -> None:
    """Bidirectional Gemini Live audio (binary PCM), vision, text, and control events."""
    services: AppServices = websocket.app.state.services
    if not await verify_ws_token(websocket, services.settings):
        return

    await websocket.accept()
    send_lock = asyncio.Lock()

    async def send_bytes(pcm_24k: bytes) -> None:
        async with send_lock:
            await websocket.send_bytes(pcm_24k)

    async def send_json(event: dict[str, Any]) -> None:
        async with send_lock:
            await websocket.send_json(event)

    services.live.register_ws_client(send_bytes, send_json)
    try:
        await send_json(
            {
                "type": "session_status",
                "connected": services.live.is_connected,
                "model": services.settings.gemini_live_model,
            }
        )
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            raw_bytes = msg.get("bytes")
            if raw_bytes:
                await services.audio.route_browser_mic(raw_bytes)
                continue
            raw_text = msg.get("text")
            if raw_text is not None:
                try:
                    data = json.loads(raw_text)
                    if not isinstance(data, dict):
                        raise ValueError("JSON frame must be an object")
                    await _handle_live_ws_json(services, data, send_json)
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    await send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        pass
    finally:
        services.live.unregister_ws_client(send_bytes, send_json)


router.include_router(api_router)
