"""Centralized RobotState schema and async pub/sub broadcaster for /ws/telemetry."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.config import AudioInputMode, AudioOutputMode, RuntimeMode, Settings
from app.core.safety import DriveCommand, JointCode, default_joint_positions

ActiveBackend = Literal["simulation", "hybrid", "hardware"]


class DriveState(BaseModel):
    """Current chassis drive command and timed auto-stop deadline (epoch seconds)."""

    command: DriveCommand = "S"
    until_ts: float = 0.0


class RobotStateSnapshot(BaseModel):
    """Canonical RobotState snapshot returned by GET /api/status and WS /ws/telemetry."""

    mode: RuntimeMode = "hybrid"
    active_backend: ActiveBackend = "simulation"
    esp32_chassis_connected: bool = False
    esp32_arm_connected: bool = False
    camera_connected: bool = False
    camera_source: str = "browser"
    gemini_connected: bool = False
    vision_enabled: bool = True
    autonomous_mode: bool = False
    autonomous_goal: str = ""
    audio_input: AudioInputMode = "browser"
    audio_output: AudioOutputMode = "both"
    temp_legs_c: float | None = None
    temp_arms_c: float | None = None
    obstacle_blocked: bool = False
    drive: DriveState = Field(default_factory=DriveState)
    joints: dict[JointCode, int] = Field(default_factory=default_joint_positions)


def compute_active_backend(
    mode: RuntimeMode,
    chassis_connected: bool,
    arm_connected: bool,
) -> ActiveBackend:
    """Resolve effective active backend from configured mode and live ESP32 links."""
    if mode == "simulation":
        return "simulation"
    if mode == "hardware":
        return "hardware"
    if chassis_connected and arm_connected:
        return "hardware"
    if chassis_connected or arm_connected:
        return "hybrid"
    return "simulation"


class RobotStateStore:
    """In-memory single source of truth for robot telemetry with non-blocking pub/sub."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or Settings()
        self._state = RobotStateSnapshot(
            mode=cfg.rova_mode,
            active_backend=compute_active_backend(cfg.rova_mode, False, False),
            camera_source=cfg.camera_source,
            vision_enabled=cfg.vision_enabled_default,
            audio_input=cfg.audio_input,
            audio_output=cfg.audio_output,
        )
        self._subscribers: set[asyncio.Queue[RobotStateSnapshot]] = set()

    @property
    def snapshot(self) -> RobotStateSnapshot:
        """Return an immutable copy of the current robot state."""
        return self._state.model_copy(deep=True)

    def _publish(self) -> None:
        snap = self.snapshot
        for queue in tuple(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(snap)
            except asyncio.QueueFull:
                pass

    def update(self, **changes: Any) -> RobotStateSnapshot:
        """Apply field updates, recompute active_backend, and notify subscribers if changed."""
        data = self._state.model_dump()
        data.update(changes)
        data["active_backend"] = compute_active_backend(
            data["mode"],
            data["esp32_chassis_connected"],
            data["esp32_arm_connected"],
        )
        updated = RobotStateSnapshot.model_validate(data)
        if updated != self._state:
            self._state = updated
            self._publish()
        return self.snapshot

    def set_drive(self, command: DriveCommand, until_ts: float = 0.0) -> RobotStateSnapshot:
        """Update active drive command and stop deadline."""
        return self.update(drive=DriveState(command=command, until_ts=until_ts))

    def set_joints(self, updates: dict[JointCode, int]) -> RobotStateSnapshot:
        """Update one or more 8-DOF arm joint angles."""
        merged = dict(self._state.joints)
        merged.update(updates)
        return self.update(joints=merged)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[RobotStateSnapshot]]:
        """Register a latest-wins telemetry queue for a WebSocket client."""
        queue: asyncio.Queue[RobotStateSnapshot] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        try:
            yield queue
        finally:
            self._subscribers.discard(queue)
