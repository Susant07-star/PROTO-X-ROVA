"""PCM 24 kHz -> 16 kHz resampler and Dual Audio Router (Browser / ESP32 / Both)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import inspect
import logging
import time
from typing import Any

import numpy as np

from app.core.config import AudioInputMode, AudioOutputMode
from app.core.state import RobotStateStore
from app.hardware.esp32_chassis import ESP32ChassisBridge

logger = logging.getLogger(__name__)

PCMCallback = Callable[[bytes], Awaitable[None] | None]
EventCallback = Callable[[dict[str, Any]], Awaitable[None] | None]

VALID_AUDIO_INPUTS: frozenset[str] = frozenset({"browser", "esp32"})
VALID_AUDIO_OUTPUTS: frozenset[str] = frozenset({"browser", "esp32", "both"})

_IN_RATE = 24_000
_OUT_RATE = 16_000


def strip_leading_zero_pcm(pcm: bytes) -> bytes:
    """Discard empty or <= 4-byte all-zero leading PCM chunks before resampling/TTFA."""
    if not pcm:
        return b""
    if len(pcm) <= 4 and not any(pcm):
        return b""
    return pcm


def resample_24k_to_16k(pcm_24k: bytes, *, is_leading: bool = False) -> bytes:
    """Resample 16-bit signed LE mono PCM from 24,000 Hz to 16,000 Hz via NumPy."""
    data = strip_leading_zero_pcm(pcm_24k) if is_leading else pcm_24k
    even_len = len(data) - (len(data) % 2)
    if even_len <= 0:
        return b""

    samples = np.frombuffer(data[:even_len], dtype="<i2")
    src_len = samples.size
    if src_len == 0:
        return b""

    dst_len = max(1, round(src_len * _OUT_RATE / _IN_RATE))
    if dst_len == src_len:
        return samples.astype("<i2", copy=False).tobytes()

    if src_len == 1:
        return samples.astype("<i2", copy=False).tobytes()

    src_x = np.arange(src_len, dtype=np.float64)
    dst_x = np.linspace(0.0, src_len - 1, num=dst_len, dtype=np.float64)
    interpolated = np.interp(dst_x, src_x, samples.astype(np.float64))
    clipped = np.clip(np.rint(interpolated), -32768, 32767).astype("<i2")
    return clipped.tobytes()


async def _call_maybe_async(callback: Callable[..., Awaitable[None] | None], *args: Any) -> None:
    result = callback(*args)
    if inspect.isawaitable(result):
        await result


class DualAudioRouter:
    """Routes 16 kHz mic input and 24 kHz/16 kHz speaker output across Browser and ESP32."""

    def __init__(
        self,
        state: RobotStateStore,
        chassis: ESP32ChassisBridge,
        *,
        on_gemini_audio_in: PCMCallback | None = None,
    ) -> None:
        self._state = state
        self._chassis = chassis
        self._on_gemini_audio_in = on_gemini_audio_in

        self._browser_audio_sinks: set[PCMCallback] = set()
        self._browser_event_sinks: set[EventCallback] = set()
        self._stream_gen: int = 0
        self._turn_has_audio: bool = False
        self._esp32_duck_until: float = 0.0

    @property
    def stream_generation(self) -> int:
        return self._stream_gen

    def set_gemini_audio_sink(self, callback: PCMCallback | None) -> None:
        """Register the active Gemini Live input callback receiving 16 kHz PCM."""
        self._on_gemini_audio_in = callback

    def register_browser_client(
        self,
        on_audio_out: PCMCallback,
        on_event_out: EventCallback,
    ) -> None:
        """Attach a connected /ws/live browser client for 24 kHz PCM and control events."""
        self._browser_audio_sinks.add(on_audio_out)
        self._browser_event_sinks.add(on_event_out)

    def unregister_browser_client(
        self,
        on_audio_out: PCMCallback,
        on_event_out: EventCallback,
    ) -> None:
        """Detach a disconnected /ws/live browser client."""
        self._browser_audio_sinks.discard(on_audio_out)
        self._browser_event_sinks.discard(on_event_out)

    def set_routing(
        self,
        audio_input: str | None = None,
        audio_output: str | None = None,
    ) -> tuple[AudioInputMode, AudioOutputMode]:
        """Validate and switch audio_input (browser|esp32) and audio_output (browser|esp32|both)."""
        snap = self._state.snapshot
        next_in = snap.audio_input
        next_out = snap.audio_output

        if audio_input is not None:
            norm_in = audio_input.strip().lower()
            if norm_in not in VALID_AUDIO_INPUTS:
                raise ValueError(f"Invalid audio input {audio_input!r}; expected browser or esp32")
            next_in = norm_in  # type: ignore[assignment]

        if audio_output is not None:
            norm_out = audio_output.strip().lower()
            if norm_out not in VALID_AUDIO_OUTPUTS:
                raise ValueError(
                    f"Invalid audio output {audio_output!r}; expected browser, esp32, or both"
                )
            next_out = norm_out  # type: ignore[assignment]

        self._state.update(audio_input=next_in, audio_output=next_out)
        return next_in, next_out

    def suppress_esp32_speaker(self, duration_s: float = 0.0) -> None:
        """Pause ESP32 #1 speaker output during robot motion to avoid ESP32 CPU/power load."""
        self._chassis.flush_audio()
        if duration_s > 0:
            deadline = time.monotonic() + duration_s
            if deadline > self._esp32_duck_until:
                self._esp32_duck_until = deadline

    def is_esp32_speaker_ducked(self) -> bool:
        """True while chassis motors are driving or a recent robot motion window is active."""
        if self._state.snapshot.drive.command != "S":
            return True
        return time.monotonic() < self._esp32_duck_until

    def reset_turn(self) -> None:
        """Reset leading-zero-chunk filtering at the boundary of a new model turn."""
        self._turn_has_audio = False

    async def route_browser_mic(self, pcm_16k: bytes) -> bool:
        """Forward browser 16 kHz PCM mic audio to Gemini when audio_input == 'browser'."""
        if not pcm_16k or self._state.snapshot.audio_input != "browser":
            return False
        if self._on_gemini_audio_in is None:
            return False
        await _call_maybe_async(self._on_gemini_audio_in, pcm_16k)
        return True

    async def route_esp32_mic(self, pcm_16k: bytes) -> bool:
        """Forward ESP32 #1 16 kHz PCM mic audio to Gemini when audio_input == 'esp32'."""
        if not pcm_16k or self._state.snapshot.audio_input != "esp32":
            return False
        if self._on_gemini_audio_in is None:
            return False
        await _call_maybe_async(self._on_gemini_audio_in, pcm_16k)
        return True

    async def route_gemini_output(self, pcm_24k: bytes) -> bool:
        """Fan out 24 kHz Gemini PCM to browser (24 kHz) and/or ESP32 (16 kHz resampled)."""
        if not pcm_24k:
            return False

        if not self._turn_has_audio:
            cleaned = strip_leading_zero_pcm(pcm_24k)
            if not cleaned:
                return False
            pcm_24k = cleaned
            self._turn_has_audio = True

        gen = self._stream_gen
        esp32_token = self._chassis.audio_stream_token
        output_mode = self._state.snapshot.audio_output
        duck_esp32 = self.is_esp32_speaker_ducked()

        tasks: list[Awaitable[None]] = []
        # During active robot motion, always route speech to the browser/phone speaker
        # and keep ESP32 #1 speaker silent to prevent motor + WiFi + I2S overload.
        if (output_mode in ("browser", "both") or duck_esp32) and self._browser_audio_sinks:
            tasks.append(self._send_to_browsers(pcm_24k, gen))

        if output_mode in ("esp32", "both") and not duck_esp32:
            pcm_16k = resample_24k_to_16k(pcm_24k, is_leading=False)
            if pcm_16k and self._stream_gen == gen:
                tasks.append(self._send_to_esp32(pcm_16k, gen, esp32_token))

        if not tasks:
            return False

        await asyncio.gather(*tasks, return_exceptions=True)
        return self._stream_gen == gen

    async def handle_interruption(self) -> None:
        """Immediately abort in-flight audio, flush ESP32 speaker, and notify browser clients."""
        self._stream_gen += 1
        self._turn_has_audio = False
        self._chassis.flush_audio()

        if self._browser_event_sinks:
            await asyncio.gather(
                *(
                    _call_maybe_async(sink, {"type": "interrupted"})
                    for sink in tuple(self._browser_event_sinks)
                ),
                return_exceptions=True,
            )

    async def _send_to_browsers(self, pcm_24k: bytes, gen: int) -> None:
        if self._stream_gen != gen:
            return
        for sink in tuple(self._browser_audio_sinks):
            if self._stream_gen != gen:
                return
            try:
                await _call_maybe_async(sink, pcm_24k)
            except Exception:
                logger.debug("Browser audio sink failed; ignoring stale client")

    async def _send_to_esp32(self, pcm_16k: bytes, gen: int, token: int) -> None:
        if self._stream_gen != gen:
            return
        await self._chassis.send_audio_pcm(pcm_16k, stream_token=token)
