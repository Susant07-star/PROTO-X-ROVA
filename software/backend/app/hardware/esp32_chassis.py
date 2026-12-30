"""Async TCP server bridge for ESP32 #1 (Chassis Motors + I2S Audio on port 4000)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import inspect
import logging

from app.core.safety import DriveCommand, validate_drive_command
from app.core.state import RobotStateStore

logger = logging.getLogger(__name__)

MicAudioCallback = Callable[[bytes], Awaitable[None] | None]
BlockedCallback = Callable[[], Awaitable[None] | None]

_AUDIO_CHUNK_BYTES = 1024
_TEMP_MARKER = b"TEMP:"
_BLOCKED_MARKER = b"BLOCKED:"
_MAX_TELEMETRY_LINE = 32


def _trailing_marker_prefix_len(buf: bytes) -> int:
    """Return length of any trailing incomplete marker prefix to preserve across reads."""
    for marker in (_BLOCKED_MARKER, _TEMP_MARKER):
        max_k = min(len(buf), len(marker) - 1)
        for k in range(max_k, 0, -1):
            if buf.endswith(marker[:k]):
                return k
    return 0


def extract_telemetry_and_audio(buf: bytearray) -> tuple[list[str], bytes]:
    """Separate ASCII TEMP:/BLOCKED: lines from interleaved raw 16 kHz PCM bytes."""
    lines: list[str] = []
    audio = bytearray()

    while buf:
        temp_idx = buf.find(_TEMP_MARKER)
        blocked_idx = buf.find(_BLOCKED_MARKER)
        candidates = [i for i in (temp_idx, blocked_idx) if i != -1]

        if not candidates:
            keep = _trailing_marker_prefix_len(buf)
            emit_len = len(buf) - keep
            if emit_len > 0:
                audio.extend(buf[:emit_len])
                del buf[:emit_len]
            break

        idx = min(candidates)
        if idx > 0:
            audio.extend(buf[:idx])
            del buf[:idx]

        nl = buf.find(b"\n", 0, _MAX_TELEMETRY_LINE)
        if nl != -1:
            line = buf[:nl].decode("ascii", errors="ignore").strip()
            del buf[: nl + 1]
            if line:
                lines.append(line)
        elif len(buf) < _MAX_TELEMETRY_LINE:
            # Wait for remaining bytes of the telemetry line on next TCP read
            break
        else:
            # False positive inside binary PCM stream; emit one byte and continue
            audio.append(buf[0])
            del buf[:1]

    return lines, bytes(audio)


async def _invoke(callback: Callable[..., Awaitable[None] | None], *args: object) -> None:
    result = callback(*args)
    if inspect.isawaitable(result):
        await result


class ESP32ChassisBridge:
    """TCP server on :4000 speaking CMD:/TEMP:/BLOCKED: and 16 kHz PCM to ESP32 #1."""

    def __init__(
        self,
        state: RobotStateStore,
        host: str = "0.0.0.0",
        port: int = 4000,
        *,
        on_mic_audio: MicAudioCallback | None = None,
        on_blocked: BlockedCallback | None = None,
    ) -> None:
        self._state = state
        self._host = host
        self._port = port
        self._on_mic_audio = on_mic_audio
        self._on_blocked = on_blocked

        self._server: asyncio.AbstractServer | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._write_lock = asyncio.Lock()
        self._cmd_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._worker_task: asyncio.Task[None] | None = None
        self._audio_stream_token: int = 0

    @property
    def is_connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    @property
    def bound_port(self) -> int:
        if self._server and self._server.sockets:
            return int(self._server.sockets[0].getsockname()[1])
        return self._port

    @property
    def audio_stream_token(self) -> int:
        return self._audio_stream_token

    @property
    def pending_commands(self) -> int:
        return self._cmd_queue.qsize()

    def set_mic_audio_callback(self, callback: MicAudioCallback | None) -> None:
        self._on_mic_audio = callback

    def set_blocked_callback(self, callback: BlockedCallback | None) -> None:
        self._on_blocked = callback

    async def start(self) -> None:
        """Start TCP listener and queued drive command worker."""
        if self._server is not None:
            return
        self._server = await asyncio.start_server(self._handle_client, self._host, self._port)
        self._worker_task = asyncio.create_task(self._cmd_worker(), name="esp32-chassis-worker")
        logger.info("ESP32 Chassis TCP server listening on %s:%s", self._host, self.bound_port)

    async def stop(self) -> None:
        """Shutdown worker, active client connection, and TCP server."""
        if self._worker_task is not None:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None

        await self._close_writer(self._writer)
        self._writer = None

        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

        self._state.update(
            esp32_chassis_connected=False,
            temp_legs_c=None,
            obstacle_blocked=False,
        )

    @staticmethod
    def format_drive_command(cmd: DriveCommand, duration_ms: int = 0) -> bytes:
        normalized = validate_drive_command(cmd)
        if normalized in ("S", "X") or duration_ms <= 0:
            return f"CMD:{normalized}\n".encode("ascii")
        return f"CMD:{normalized}:{int(duration_ms)}\n".encode("ascii")

    async def send_drive(self, cmd: DriveCommand, duration_ms: int = 0) -> None:
        """Queue a validated drive command for ordered transmission to ESP32 #1."""
        payload = self.format_drive_command(cmd, duration_ms)
        if self.is_connected:
            await self._cmd_queue.put(payload)

    def drain_command_queue(self) -> int:
        """Immediately discard all pending queued motor commands."""
        drained = 0
        while not self._cmd_queue.empty():
            try:
                self._cmd_queue.get_nowait()
                self._cmd_queue.task_done()
                drained += 1
            except asyncio.QueueEmpty:
                break
        return drained

    def flush_audio(self) -> int:
        """Invalidate any in-flight speaker PCM writes by advancing the stream token."""
        self._audio_stream_token += 1
        return self._audio_stream_token

    async def emergency_stop(self) -> None:
        """Drain pending motor queue, flush speaker audio, and write CMD:S immediately."""
        self.drain_command_queue()
        self.flush_audio()
        await self._write_raw(b"CMD:S\n")

    async def send_audio_pcm(self, pcm_16k: bytes, stream_token: int | None = None) -> bool:
        """Stream raw 16 kHz Int16 mono PCM in 1024-byte chunks to ESP32 #1."""
        if not pcm_16k or not self.is_connected:
            return False

        expected_token = self._audio_stream_token if stream_token is None else stream_token
        for offset in range(0, len(pcm_16k), _AUDIO_CHUNK_BYTES):
            if self._audio_stream_token != expected_token or not self.is_connected:
                return False
            chunk = pcm_16k[offset : offset + _AUDIO_CHUNK_BYTES]
            if not await self._write_raw(chunk):
                return False
        return True

    async def _cmd_worker(self) -> None:
        while True:
            payload = await self._cmd_queue.get()
            try:
                await self._write_raw(payload)
            finally:
                self._cmd_queue.task_done()

    async def _write_raw(self, data: bytes) -> bool:
        async with self._write_lock:
            writer = self._writer
            if writer is None or writer.is_closing():
                return False
            try:
                writer.write(data)
                await writer.drain()
                return True
            except (ConnectionError, OSError):
                logger.warning("ESP32 Chassis write failed; closing stale socket")
                await self._close_writer(writer)
                if self._writer is writer:
                    self._writer = None
                    self._state.update(esp32_chassis_connected=False, temp_legs_c=None)
                return False

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        logger.info("ESP32 Chassis connected from %s", peer)

        previous = self._writer
        self._writer = writer
        if previous is not None and previous is not writer:
            await self._close_writer(previous)

        self._state.update(esp32_chassis_connected=True, obstacle_blocked=False)
        buf = bytearray()

        try:
            while True:
                chunk = await reader.read(1024)
                if not chunk:
                    break
                buf.extend(chunk)
                lines, audio = extract_telemetry_and_audio(buf)
                for line in lines:
                    await self._handle_telemetry_line(line)
                if audio and self._on_mic_audio is not None:
                    await _invoke(self._on_mic_audio, audio)
        except (ConnectionError, OSError, asyncio.CancelledError):
            pass
        finally:
            await self._close_writer(writer)
            if self._writer is writer:
                self._writer = None
                self.drain_command_queue()
                self._state.update(
                    esp32_chassis_connected=False,
                    temp_legs_c=None,
                    obstacle_blocked=False,
                )
            logger.info("ESP32 Chassis disconnected from %s", peer)

    async def _handle_telemetry_line(self, line: str) -> None:
        if line.startswith("TEMP:"):
            try:
                temp_c = round(float(line.split(":", 1)[1].strip()), 2)
                self._state.update(temp_legs_c=temp_c)
            except ValueError:
                logger.debug("Ignoring malformed chassis TEMP line: %r", line)
        elif line.startswith("BLOCKED:"):
            self._state.update(obstacle_blocked=True)
            if self._on_blocked is not None:
                await _invoke(self._on_blocked)

    @staticmethod
    async def _close_writer(writer: asyncio.StreamWriter | None) -> None:
        if writer is None:
            return
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
