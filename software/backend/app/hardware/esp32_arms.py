"""Async TCP server bridge for ESP32 #2 (PCA9685 8-DOF Arm Controller on port 4001)."""

from __future__ import annotations

import asyncio
import logging

from app.core.safety import JointCode, clamp_joint_angle
from app.core.state import RobotStateStore

logger = logging.getLogger(__name__)


class ESP32ArmBridge:
    """TCP server on :4001 sending `<JOINT>:<ANGLE>\\n` commands to ESP32 #2."""

    def __init__(
        self,
        state: RobotStateStore,
        host: str = "0.0.0.0",
        port: int = 4001,
    ) -> None:
        self._state = state
        self._host = host
        self._port = port

        self._server: asyncio.AbstractServer | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._write_lock = asyncio.Lock()
        self._ready = False

    @property
    def is_connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    @property
    def is_ready(self) -> bool:
        return self.is_connected and self._ready

    @property
    def bound_port(self) -> int:
        if self._server and self._server.sockets:
            return int(self._server.sockets[0].getsockname()[1])
        return self._port

    async def start(self) -> None:
        """Start TCP listener for the arm ESP32."""
        if self._server is not None:
            return
        self._server = await asyncio.start_server(self._handle_client, self._host, self._port)
        logger.info("ESP32 Arm TCP server listening on %s:%s", self._host, self.bound_port)

    async def stop(self) -> None:
        """Close active arm connection and shut down TCP server."""
        await self._close_writer(self._writer)
        self._writer = None
        self._ready = False

        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

        self._state.update(esp32_arm_connected=False, temp_arms_c=None)

    async def send_arm_joint(self, joint: JointCode, angle: int) -> None:
        """Clamp and transmit `<JOINT>:<ANGLE>\\n` to ESP32 #2 if connected."""
        code, clamped = clamp_joint_angle(joint, angle)
        payload = f"{code}:{clamped}\n".encode("ascii")

        async with self._write_lock:
            writer = self._writer
            if writer is None or writer.is_closing():
                return
            try:
                writer.write(payload)
                await writer.drain()
            except (ConnectionError, OSError):
                logger.warning("ESP32 Arm write failed; closing stale socket")
                await self._close_writer(writer)
                if self._writer is writer:
                    self._writer = None
                    self._ready = False
                    self._state.update(esp32_arm_connected=False, temp_arms_c=None)

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        logger.info("ESP32 Arm controller connected from %s", peer)

        previous = self._writer
        self._writer = writer
        self._ready = False
        if previous is not None and previous is not writer:
            await self._close_writer(previous)

        self._state.update(esp32_arm_connected=True)

        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                line = raw.decode("ascii", errors="ignore").strip()
                if not line:
                    continue
                if line == "ARMS_V2_READY":
                    self._ready = True
                    logger.info("ESP32 Arm controller reported ARMS_V2_READY")
                elif line.startswith("TEMP:"):
                    try:
                        temp_c = round(float(line.split(":", 1)[1].strip()), 2)
                        self._state.update(temp_arms_c=temp_c)
                    except ValueError:
                        logger.debug("Ignoring malformed arm TEMP line: %r", line)
        except (ConnectionError, OSError, asyncio.CancelledError):
            pass
        finally:
            await self._close_writer(writer)
            if self._writer is writer:
                self._writer = None
                self._ready = False
                self._state.update(esp32_arm_connected=False, temp_arms_c=None)
            logger.info("ESP32 Arm controller disconnected from %s", peer)

    @staticmethod
    async def _close_writer(writer: asyncio.StreamWriter | None) -> None:
        if writer is None:
            return
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
