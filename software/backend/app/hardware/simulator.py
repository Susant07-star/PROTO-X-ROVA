"""Software-first 4WD + 8-DOF robot simulator with smooth joint interpolation."""

from __future__ import annotations

import asyncio
import time

from app.core.safety import (
    DriveCommand,
    JointCode,
    clamp_joint_angle,
    default_joint_positions,
    validate_drive_command,
)
from app.core.state import RobotStateStore


class SimulatedRobot:
    """In-memory virtual ROVA updating RobotStateStore at up to 10 Hz."""

    def __init__(
        self,
        state: RobotStateStore,
        *,
        tick_interval_s: float = 0.1,
        step_deg_per_tick: int = 10,
    ) -> None:
        self._state = state
        self._tick_interval_s = tick_interval_s
        self._step_deg_per_tick = max(1, step_deg_per_tick)
        self._current_joints: dict[JointCode, int] = default_joint_positions()
        self._target_joints: dict[JointCode, int] = default_joint_positions()
        self._drive_cmd: DriveCommand = "S"
        self._drive_until: float = 0.0
        self._task: asyncio.Task[None] | None = None

    @property
    def is_connected(self) -> bool:
        return True

    @property
    def target_joints(self) -> dict[JointCode, int]:
        return dict(self._target_joints)

    async def start(self) -> None:
        """Start background tick loop for timed drive expiry and servo interpolation."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._tick_loop(), name="simulated-robot")

    async def stop(self) -> None:
        """Stop background tick loop cleanly."""
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def send_drive(self, cmd: DriveCommand, duration_ms: int = 0) -> None:
        """Apply a validated drive command with optional auto-stop deadline."""
        normalized = validate_drive_command(cmd)
        if normalized in ("S", "X"):
            self._drive_cmd = "S"
            self._drive_until = 0.0
        else:
            self._drive_cmd = normalized
            self._drive_until = (time.time() + duration_ms / 1000.0) if duration_ms > 0 else 0.0
        self._state.set_drive(self._drive_cmd, self._drive_until)

    async def send_arm_joint(self, joint: JointCode, angle: int) -> None:
        """Set a clamped target angle for smooth interpolation."""
        code, clamped = clamp_joint_angle(joint, angle)
        self._target_joints[code] = clamped
        if self._task is None or self._task.done():
            self._current_joints[code] = clamped
            self._state.set_joints({code: clamped})

    async def emergency_stop(self) -> None:
        """Immediately stop simulated wheels and freeze arm targets at current angles."""
        self._drive_cmd = "S"
        self._drive_until = 0.0
        self._target_joints = dict(self._current_joints)
        self._state.set_drive("S", 0.0)

    def step_once(self, now: float | None = None) -> None:
        """Advance drive expiry and one smooth interpolation tick for all 8 joints."""
        ts = now if now is not None else time.time()
        if self._drive_cmd != "S" and self._drive_until > 0.0 and ts >= self._drive_until:
            self._drive_cmd = "S"
            self._drive_until = 0.0
            self._state.set_drive("S", 0.0)

        changed: dict[JointCode, int] = {}
        for code, target in self._target_joints.items():
            curr = self._current_joints[code]
            if curr == target:
                continue
            delta = target - curr
            step = max(-self._step_deg_per_tick, min(self._step_deg_per_tick, delta))
            _, clamped = clamp_joint_angle(code, curr + step)
            if clamped != curr:
                self._current_joints[code] = clamped
                changed[code] = clamped

        if changed:
            self._state.set_joints(changed)

    async def _tick_loop(self) -> None:
        while True:
            self.step_once()
            await asyncio.sleep(self._tick_interval_s)
