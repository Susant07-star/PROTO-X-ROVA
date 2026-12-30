"""HybridHardwareRouter orchestrating simulation, live ESP32 bridges, gestures, and E-STOP."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import inspect
import logging
import time
from typing import Literal

from app.core.config import RuntimeMode
from app.core.safety import (
    DEFAULT_AUTONOMOUS_MAX_MS,
    DriveCommand,
    DriveSource,
    GestureName,
    JointCode,
    clamp_drive_duration,
    clamp_joint_angle,
    degrees_to_turn_ms,
    get_gesture_steps,
    validate_drive_command,
)
from app.core.state import RobotStateStore
from app.hardware.base import HardwareNotConnectedError
from app.hardware.esp32_arms import ESP32ArmBridge
from app.hardware.esp32_chassis import ESP32ChassisBridge
from app.hardware.simulator import SimulatedRobot

logger = logging.getLogger(__name__)

EStopHook = Callable[[], Awaitable[None] | None]
MotionHook = Callable[[float], None]


class HybridHardwareRouter:
    """Single safety-enforced entry point for all chassis and 8-DOF arm commands."""

    def __init__(
        self,
        state: RobotStateStore,
        simulator: SimulatedRobot,
        chassis: ESP32ChassisBridge,
        arms: ESP32ArmBridge,
        *,
        mode: RuntimeMode = "hybrid",
        autonomous_max_step_ms: int = DEFAULT_AUTONOMOUS_MAX_MS,
        rotation_360_ms: int = 3200,
    ) -> None:
        self._state = state
        self._simulator = simulator
        self._chassis = chassis
        self._arms = arms
        self._mode = mode
        self._autonomous_max_step_ms = autonomous_max_step_ms
        self._rotation_360_ms = rotation_360_ms

        self._gesture_task: asyncio.Task[None] | None = None
        self._estop_hooks: list[EStopHook] = []
        self._motion_hooks: list[MotionHook] = []

        self._chassis.set_blocked_callback(self._handle_obstacle_blocked)

    @property
    def mode(self) -> RuntimeMode:
        return self._mode

    @property
    def simulator(self) -> SimulatedRobot:
        return self._simulator

    @property
    def chassis(self) -> ESP32ChassisBridge:
        return self._chassis

    @property
    def arms(self) -> ESP32ArmBridge:
        return self._arms

    def register_estop_hook(self, hook: EStopHook) -> None:
        """Register an auxiliary callback (e.g. Phase 2 audio flush) invoked on E-STOP."""
        self._estop_hooks.append(hook)

    def register_motion_hook(self, hook: MotionHook) -> None:
        """Register a callback notified whenever chassis or arm motion starts."""
        self._motion_hooks.append(hook)

    def _notify_motion(self, duration_s: float = 0.0) -> None:
        for hook in tuple(self._motion_hooks):
            try:
                hook(duration_s)
            except Exception:
                logger.exception("Motion hook raised an error")

    async def start(self) -> None:
        """Start simulator and (in hybrid/hardware modes) both ESP32 TCP bridges."""
        await self._simulator.start()
        if self._mode != "simulation":
            await self._chassis.start()
            await self._arms.start()

    async def stop(self) -> None:
        """Cancel active gestures and shut down all hardware bridges cleanly."""
        await self._cancel_gesture()
        await self._chassis.stop()
        await self._arms.stop()
        await self._simulator.stop()

    async def move(
        self,
        cmd: str,
        duration_ms: int = 0,
        *,
        source: DriveSource = "manual",
    ) -> tuple[DriveCommand, int]:
        """Validate, clamp, and dispatch a chassis drive command."""
        normalized = validate_drive_command(cmd)
        effective_source: DriveSource = (
            "autonomous"
            if source == "ai" and self._state.snapshot.autonomous_mode
            else source
        )
        clamped_ms = clamp_drive_duration(
            normalized,
            duration_ms,
            source=effective_source,
            autonomous_max_ms=self._autonomous_max_step_ms,
        )

        # Respect obstacle flag: block forward drive, clear flag on reverse/turn/stop
        if normalized == "F" and self._state.snapshot.obstacle_blocked:
            logger.warning("Forward drive blocked by obstacle sensor; issuing stop")
            normalized = "S"
            clamped_ms = 0
        elif normalized in ("B", "L", "R") and self._state.snapshot.obstacle_blocked:
            self._state.update(obstacle_blocked=False)

        if normalized not in ("S", "X"):
            self._chassis.flush_audio()
            self._notify_motion(clamped_ms / 1000.0 if clamped_ms > 0 else 0.0)

        if self._mode == "hardware":
            if not self._chassis.is_connected:
                raise HardwareNotConnectedError("ESP32 Chassis (:4000) is not connected")
            await self._chassis.send_drive(normalized, clamped_ms)
            until_ts = (
                time.time() + clamped_ms / 1000.0
                if clamped_ms > 0 and normalized not in ("S", "X")
                else 0.0
            )
            self._state.set_drive("S" if normalized == "X" else normalized, until_ts)
        else:
            await self._simulator.send_drive(normalized, clamped_ms)
            if self._mode == "hybrid" and self._chassis.is_connected:
                await self._chassis.send_drive(normalized, clamped_ms)

        return normalized, clamped_ms

    async def turn(
        self,
        direction: Literal["left", "right"],
        degrees: int,
        *,
        source: Literal["ai", "autonomous"] = "ai",
    ) -> tuple[DriveCommand, int]:
        """Turn left or right by a clamped degree amount using calibrated 360-deg timing."""
        autonomous = source == "autonomous" or self._state.snapshot.autonomous_mode
        duration_ms = degrees_to_turn_ms(
            degrees,
            rotation_360_ms=self._rotation_360_ms,
            autonomous=autonomous,
            autonomous_max_ms=self._autonomous_max_step_ms,
        )
        cmd: DriveCommand = "L" if direction == "left" else "R"
        return await self.move(cmd, duration_ms, source="autonomous" if autonomous else "ai")

    async def set_arm_joint(
        self,
        joint: str,
        angle: int,
        *,
        cancel_gesture: bool = True,
    ) -> tuple[JointCode, int]:
        """Validate, clamp (LG/RG <= 45 deg), and dispatch a single 8-DOF arm joint target."""
        code, clamped = clamp_joint_angle(joint, angle)
        if cancel_gesture:
            await self._cancel_gesture()
            self._notify_motion(1.2)

        if self._mode == "hardware":
            if not self._arms.is_connected:
                raise HardwareNotConnectedError("ESP32 Arm controller (:4001) is not connected")
            await self._arms.send_arm_joint(code, clamped)
            self._state.set_joints({code: clamped})
        else:
            await self._simulator.send_arm_joint(code, clamped)
            if self._mode == "hybrid" and self._arms.is_connected:
                await self._arms.send_arm_joint(code, clamped)

        return code, clamped

    async def perform_gesture(self, gesture: str, *, wait: bool = False) -> GestureName:
        """Start a validated multi-joint gesture macro (cancelling any prior gesture)."""
        gesture_name, steps = get_gesture_steps(gesture)
        if self._mode == "hardware" and not self._arms.is_connected:
            raise HardwareNotConnectedError("ESP32 Arm controller (:4001) is not connected")

        await self._cancel_gesture()
        total_gesture_s = sum(step.hold_ms for step in steps) / 1000.0 + 0.5
        self._notify_motion(total_gesture_s)

        async def _runner() -> None:
            for step in steps:
                for joint_code, angle in step.joints.items():
                    await self.set_arm_joint(joint_code, angle, cancel_gesture=False)
                await asyncio.sleep(step.hold_ms / 1000.0)

        self._gesture_task = asyncio.create_task(_runner(), name=f"gesture-{gesture_name}")
        if wait:
            await self._gesture_task
        return gesture_name

    async def emergency_stop(self) -> None:
        """Global E-STOP: disable autonomous mode, drain queue & audio, send CMD:S immediately."""
        # Synchronously drain motor queue & flush audio BEFORE any await so no queued
        # command can be dispatched by the chassis worker during an event-loop yield.
        self._state.update(autonomous_mode=False, autonomous_goal="")
        self._chassis.drain_command_queue()
        self._chassis.flush_audio()

        await self._chassis.emergency_stop()
        await self._simulator.emergency_stop()
        await self._cancel_gesture()
        self._state.set_drive("S", 0.0)

        for hook in tuple(self._estop_hooks):
            try:
                res = hook()
                if inspect.isawaitable(res):
                    await res
            except Exception:
                logger.exception("E-STOP hook raised an error")

    async def _handle_obstacle_blocked(self) -> None:
        """Immediately halt forward motion when ESP32 #1 reports an IR obstacle."""
        if self._state.snapshot.drive.command == "F":
            logger.warning("Obstacle reported while driving forward; halting chassis")
            await self._simulator.send_drive("S", 0)
            await self._chassis.emergency_stop()

    async def _cancel_gesture(self) -> None:
        task = self._gesture_task
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._gesture_task = None
