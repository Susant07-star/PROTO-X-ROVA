"""Minimal Hardware Abstraction Layer (HAL) protocols and errors."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.core.safety import DriveCommand, JointCode


class HardwareNotConnectedError(RuntimeError):
    """Raised in strict 'hardware' mode when a required ESP32 controller is offline."""


@runtime_checkable
class DriveBackend(Protocol):
    """Actuator interface for the 4WD chassis."""

    @property
    def is_connected(self) -> bool: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def send_drive(self, cmd: DriveCommand, duration_ms: int = 0) -> None: ...

    async def emergency_stop(self) -> None: ...


@runtime_checkable
class ArmBackend(Protocol):
    """Actuator interface for the 8-DOF dual-arm controller."""

    @property
    def is_connected(self) -> bool: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def send_arm_joint(self, joint: JointCode, angle: int) -> None: ...


@runtime_checkable
class HardwareBackend(DriveBackend, ArmBackend, Protocol):
    """Combined 4WD chassis + 8-DOF arm backend interface."""
