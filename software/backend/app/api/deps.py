"""FastAPI service container, dependency aliases, and optional ROVA_API_TOKEN auth guards."""

from __future__ import annotations

from dataclasses import dataclass
import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, Request, WebSocket, status

from app.core.config import Settings
from app.core.reminders import ReminderManager
from app.core.state import RobotStateStore
from app.gemini.audio import DualAudioRouter
from app.gemini.live_session import ClientFactory, GeminiLiveManager
from app.gemini.tools import ToolDispatcher
from app.hardware.esp32_arms import ESP32ArmBridge
from app.hardware.esp32_chassis import ESP32ChassisBridge
from app.hardware.router import HybridHardwareRouter
from app.hardware.simulator import SimulatedRobot
from app.vision.hub import VisionHub


@dataclass(slots=True)
class AppServices:
    """Shared singleton services initialized during FastAPI lifespan."""

    settings: Settings
    state: RobotStateStore
    reminders: ReminderManager
    simulator: SimulatedRobot
    chassis: ESP32ChassisBridge
    arms: ESP32ArmBridge
    hardware: HybridHardwareRouter
    vision: VisionHub
    audio: DualAudioRouter
    tools: ToolDispatcher
    live: GeminiLiveManager


def create_services(
    settings: Settings,
    *,
    gemini_client_factory: ClientFactory | None = None,
) -> AppServices:
    """Construct and wire all Phase 1 + Phase 2 services from typed settings."""
    state = RobotStateStore(settings)
    reminders = ReminderManager(settings.resolve_path(settings.reminders_file))
    simulator = SimulatedRobot(state)
    chassis = ESP32ChassisBridge(
        state,
        host=settings.chassis_tcp_host,
        port=settings.chassis_tcp_port,
    )
    arms = ESP32ArmBridge(
        state,
        host=settings.arm_tcp_host,
        port=settings.arm_tcp_port,
    )
    hardware = HybridHardwareRouter(
        state=state,
        simulator=simulator,
        chassis=chassis,
        arms=arms,
        mode=settings.rova_mode,
        autonomous_max_step_ms=settings.autonomous_max_step_ms,
        rotation_360_ms=settings.rotation_360_ms,
    )
    vision = VisionHub(
        state,
        source=settings.camera_source,
        camera_index=settings.camera_index,
        max_width=settings.vision_max_width,
        target_fps=settings.vision_frame_fps,
    )
    audio = DualAudioRouter(state, chassis)
    tools = ToolDispatcher(hardware=hardware, state=state, reminders=reminders)
    live = GeminiLiveManager(
        settings=settings,
        state=state,
        audio=audio,
        tools=tools,
        vision=vision,
        client_factory=gemini_client_factory,
    )

    # Cross-service Phase 2 hooks
    chassis.set_mic_audio_callback(audio.route_esp32_mic)
    hardware.register_estop_hook(live.handle_estop)
    hardware.register_motion_hook(audio.suppress_esp32_speaker)
    reminders.set_due_callback(live.handle_due_reminder)

    return AppServices(
        settings=settings,
        state=state,
        reminders=reminders,
        simulator=simulator,
        chassis=chassis,
        arms=arms,
        hardware=hardware,
        vision=vision,
        audio=audio,
        tools=tools,
        live=live,
    )


def get_services(request: Request) -> AppServices:
    return request.app.state.services  # type: ignore[no-any-return]


def get_settings(services: Annotated[AppServices, Depends(get_services)]) -> Settings:
    return services.settings


def get_state(services: Annotated[AppServices, Depends(get_services)]) -> RobotStateStore:
    return services.state


def get_hardware(services: Annotated[AppServices, Depends(get_services)]) -> HybridHardwareRouter:
    return services.hardware


def get_reminders(services: Annotated[AppServices, Depends(get_services)]) -> ReminderManager:
    return services.reminders


def get_vision(services: Annotated[AppServices, Depends(get_services)]) -> VisionHub:
    return services.vision


def get_audio(services: Annotated[AppServices, Depends(get_services)]) -> DualAudioRouter:
    return services.audio


def get_live(services: Annotated[AppServices, Depends(get_services)]) -> GeminiLiveManager:
    return services.live


ServicesDep = Annotated[AppServices, Depends(get_services)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StateDep = Annotated[RobotStateStore, Depends(get_state)]
HardwareDep = Annotated[HybridHardwareRouter, Depends(get_hardware)]
RemindersDep = Annotated[ReminderManager, Depends(get_reminders)]
VisionDep = Annotated[VisionHub, Depends(get_vision)]
AudioDep = Annotated[DualAudioRouter, Depends(get_audio)]
LiveDep = Annotated[GeminiLiveManager, Depends(get_live)]


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def is_valid_token(expected: str, provided: str | None) -> bool:
    """Constant-time token check; returns True automatically when auth is disabled."""
    clean_expected = expected.strip()
    if not clean_expected:
        return True
    if not provided:
        return False
    return secrets.compare_digest(clean_expected, provided.strip())


def require_bearer_token(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Protect /api/* endpoints with `Authorization: Bearer <token>` when ROVA_API_TOKEN is set."""
    if not settings.auth_required:
        return
    provided = _extract_bearer(authorization)
    if not is_valid_token(settings.rova_api_token, provided):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_media_token(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
    token: Annotated[str | None, Query()] = None,
) -> None:
    """Protect /video_feed via Bearer header or ?token= query param (for HTML <img> tags)."""
    if not settings.auth_required:
        return
    provided = _extract_bearer(authorization) or token
    if not is_valid_token(settings.rova_api_token, provided):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def verify_ws_token(websocket: WebSocket, settings: Settings) -> bool:
    """Verify ?token= query param or Bearer header on WebSocket handshakes."""
    if not settings.auth_required:
        return True
    provided = websocket.query_params.get("token") or _extract_bearer(
        websocket.headers.get("authorization")
    )
    if is_valid_token(settings.rova_api_token, provided):
        return True
    await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
    return False
