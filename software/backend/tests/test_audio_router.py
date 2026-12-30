"""Phase 2 tests for 24 kHz -> 16 kHz PCM resampler and DualAudioRouter."""

from __future__ import annotations

import asyncio
from typing import Any

import numpy as np
import pytest

from app.core.config import Settings
from app.core.state import RobotStateStore
from app.gemini.audio import (
    DualAudioRouter,
    resample_24k_to_16k,
    strip_leading_zero_pcm,
)
from app.hardware.esp32_chassis import ESP32ChassisBridge


def _make_sine_pcm(freq_hz: float, sample_rate: int, num_samples: int, amp: int = 12000) -> bytes:
    t = np.arange(num_samples, dtype=np.float64) / float(sample_rate)
    wave = np.rint(amp * np.sin(2.0 * np.pi * freq_hz * t)).astype("<i2")
    return wave.tobytes()


def test_strip_leading_zero_pcm_filters_empty_and_tiny_zero_chunks() -> None:
    assert strip_leading_zero_pcm(b"") == b""
    assert strip_leading_zero_pcm(b"\x00\x00") == b""
    assert strip_leading_zero_pcm(b"\x00\x00\x00\x00") == b""
    # Non-zero <= 4-byte PCM is preserved
    assert strip_leading_zero_pcm(b"\x01\x00\x00\x00") == b"\x01\x00\x00\x00"
    # Longer silence buffers (> 4 bytes) are preserved
    assert strip_leading_zero_pcm(b"\x00" * 6) == b"\x00" * 6


def test_resample_24k_to_16k_ratio_and_validity() -> None:
    # 0.1 seconds at 24 kHz = 2400 samples -> 1600 samples at 16 kHz (3200 bytes)
    pcm_24k = _make_sine_pcm(440.0, 24_000, 2400, amp=15000)
    pcm_16k = resample_24k_to_16k(pcm_24k, is_leading=True)

    assert len(pcm_16k) == 1600 * 2
    samples = np.frombuffer(pcm_16k, dtype="<i2")
    assert samples.dtype == np.dtype("<i2")
    assert 14000 <= int(np.max(samples)) <= 15500
    assert -15500 <= int(np.min(samples)) <= -14000

    # Leading <= 4-byte zero chunk yields empty output
    assert resample_24k_to_16k(b"\x00\x00\x00\x00", is_leading=True) == b""


@pytest.mark.asyncio
async def test_dual_audio_router_fanout_modes() -> None:
    settings = Settings(rova_mode="hybrid", audio_input="browser", audio_output="both")
    state = RobotStateStore(settings)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    await chassis.start()

    reader, writer = await asyncio.open_connection("127.0.0.1", chassis.bound_port)
    await asyncio.sleep(0.05)

    router = DualAudioRouter(state, chassis)
    browser_audio: list[bytes] = []
    browser_events: list[dict[str, Any]] = []
    router.register_browser_client(browser_audio.append, browser_events.append)

    sample_24k = _make_sine_pcm(500.0, 24_000, 300)  # 600 bytes -> 400 bytes at 16 kHz

    try:
        # Leading 4-byte zero chunk is silently discarded
        assert await router.route_gemini_output(b"\x00\x00\x00\x00") is False
        assert browser_audio == []

        # Mode: both -> browser gets 24 kHz, ESP32 gets 16 kHz
        assert await router.route_gemini_output(sample_24k) is True
        assert browser_audio == [sample_24k]
        esp_bytes = await asyncio.wait_for(reader.readexactly(400), timeout=1.0)
        assert len(esp_bytes) == 400

        # Mode: browser only -> ESP32 receives nothing
        browser_audio.clear()
        router.set_routing(audio_output="browser")
        assert await router.route_gemini_output(sample_24k) is True
        assert browser_audio == [sample_24k]
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(reader.read(16), timeout=0.08)

        # Mode: esp32 only -> browser receives nothing, ESP32 receives 16 kHz
        browser_audio.clear()
        router.set_routing(audio_output="esp32")
        assert await router.route_gemini_output(sample_24k) is True
        assert browser_audio == []
        esp_bytes_2 = await asyncio.wait_for(reader.readexactly(400), timeout=1.0)
        assert len(esp_bytes_2) == 400
    finally:
        writer.close()
        await writer.wait_closed()
        await chassis.stop()


@pytest.mark.asyncio
async def test_dual_audio_router_mic_routing_and_interruption_flush() -> None:
    settings = Settings(rova_mode="simulation", audio_input="browser", audio_output="both")
    state = RobotStateStore(settings)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)

    gemini_in: list[bytes] = []
    router = DualAudioRouter(state, chassis, on_gemini_audio_in=gemini_in.append)

    browser_audio: list[bytes] = []
    browser_events: list[dict[str, Any]] = []
    router.register_browser_client(browser_audio.append, browser_events.append)

    # Browser mic selected
    assert await router.route_browser_mic(b"\x10\x00\x20\x00") is True
    assert await router.route_esp32_mic(b"\x30\x00\x40\x00") is False
    assert gemini_in == [b"\x10\x00\x20\x00"]

    # Switch to ESP32 mic
    router.set_routing(audio_input="esp32")
    assert await router.route_browser_mic(b"\x50\x00") is False
    assert await router.route_esp32_mic(b"\x60\x00") is True
    assert gemini_in[-1] == b"\x60\x00"

    # Interruption flushes ESP32 stream token, bumps generation, notifies browser, resets turn
    prev_gen = router.stream_generation
    prev_token = chassis.audio_stream_token
    await router.handle_interruption()
    assert router.stream_generation == prev_gen + 1
    assert chassis.audio_stream_token == prev_token + 1
    assert browser_events == [{"type": "interrupted"}]

    # Invalid audio routing values are rejected
    with pytest.raises(ValueError):
        router.set_routing(audio_input="usb")
    with pytest.raises(ValueError):
        router.set_routing(audio_output="hdmi")


@pytest.mark.asyncio
async def test_esp32_speaker_ducked_to_phone_during_robot_motion() -> None:
    """During active drive or arm motion, ESP32 #1 speaker stays silent and phone plays audio."""
    settings = Settings(rova_mode="hybrid", audio_input="browser", audio_output="esp32")
    state = RobotStateStore(settings)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    await chassis.start()

    reader, writer = await asyncio.open_connection("127.0.0.1", chassis.bound_port)
    await asyncio.sleep(0.05)

    router = DualAudioRouter(state, chassis)
    browser_audio: list[bytes] = []
    router.register_browser_client(browser_audio.append, lambda _e: None)

    sample_24k = _make_sine_pcm(500.0, 24_000, 300)  # 600 bytes -> 400 bytes at 16 kHz

    try:
        # Chassis is moving forward: even though audio_output="esp32", ESP32 receives NOTHING
        # and browser/phone speaker receives the 24 kHz PCM instead.
        state.set_drive("F", 0.0)
        assert router.is_esp32_speaker_ducked() is True
        assert await router.route_gemini_output(sample_24k) is True
        assert browser_audio == [sample_24k]
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(reader.read(16), timeout=0.08)

        # Arm/gesture motion window also ducks ESP32 speaker to browser/phone
        browser_audio.clear()
        state.set_drive("S", 0.0)
        router.suppress_esp32_speaker(0.2)
        assert router.is_esp32_speaker_ducked() is True
        assert await router.route_gemini_output(sample_24k) is True
        assert browser_audio == [sample_24k]
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(reader.read(16), timeout=0.08)

        # Once motion window finishes and chassis is stopped, ESP32 resumes normal playback
        await asyncio.sleep(0.25)
        browser_audio.clear()
        assert router.is_esp32_speaker_ducked() is False
        assert await router.route_gemini_output(sample_24k) is True
        assert browser_audio == []
        esp_bytes = await asyncio.wait_for(reader.readexactly(400), timeout=1.0)
        assert len(esp_bytes) == 400
    finally:
        writer.close()
        await writer.wait_closed()
        await chassis.stop()
