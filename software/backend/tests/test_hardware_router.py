"""Async integration tests for Simulator, ESP32 TCP bridges (:4000/:4001), HybridRouter, E-STOP, Reminders & VisionHub."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

from PIL import Image
import pytest

from app.core.config import Settings
from app.core.reminders import ReminderManager
from app.core.state import RobotStateStore
from app.hardware.base import HardwareNotConnectedError
from app.hardware.esp32_arms import ESP32ArmBridge
from app.hardware.esp32_chassis import ESP32ChassisBridge, extract_telemetry_and_audio
from app.hardware.router import HybridHardwareRouter
from app.hardware.simulator import SimulatedRobot
from app.vision.hub import VisionHub


async def _wait_until(predicate, timeout: float = 2.0, step: float = 0.02) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return
        await asyncio.sleep(step)
    raise AssertionError("Condition was not met within timeout")


@pytest.mark.asyncio
async def test_simulated_robot_timed_drive_and_smooth_joints() -> None:
    state = RobotStateStore(Settings(rova_mode="simulation"))
    sim = SimulatedRobot(state, tick_interval_s=0.02, step_deg_per_tick=15)
    await sim.start()
    try:
        # Timed drive auto-stops after duration expires
        await sim.send_drive("F", duration_ms=120)
        assert state.snapshot.drive.command == "F"
        assert state.snapshot.drive.until_ts > 0

        await _wait_until(lambda: state.snapshot.drive.command == "S", timeout=1.0)
        assert state.snapshot.drive.until_ts == 0.0

        # Smooth joint interpolation + gripper cap at 45 deg
        await sim.send_arm_joint("LS", 135)
        await sim.send_arm_joint("LG", 150)  # must clamp to 45 (already 45)
        await sim.send_arm_joint("RG", 0)

        await _wait_until(
            lambda: state.snapshot.joints["LS"] == 135 and state.snapshot.joints["RG"] == 0,
            timeout=1.0,
        )
        assert state.snapshot.joints["LG"] == 45
    finally:
        await sim.stop()


@pytest.mark.asyncio
async def test_loopback_esp32_tcp_bridges_and_hybrid_promotion() -> None:
    state = RobotStateStore(Settings(rova_mode="hybrid"))
    sim = SimulatedRobot(state, tick_interval_s=0.02, step_deg_per_tick=30)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    arms = ESP32ArmBridge(state, host="127.0.0.1", port=0)
    router = HybridHardwareRouter(state, sim, chassis, arms, mode="hybrid")

    await router.start()
    chassis_writer = None
    arm_writer = None
    try:
        assert state.snapshot.active_backend == "simulation"

        # Connect mock ESP32 #1 (Chassis & Audio)
        c_reader, chassis_writer = await asyncio.open_connection("127.0.0.1", chassis.bound_port)
        await _wait_until(lambda: state.snapshot.esp32_chassis_connected)
        assert state.snapshot.active_backend == "hybrid"

        # Send drive command -> verify wire protocol CMD:F:1000\n
        await router.move("F", 1000, source="manual")
        received_cmd = await asyncio.wait_for(c_reader.readline(), timeout=1.0)
        assert received_cmd == b"CMD:F:1000\n"

        # ESP32 #1 sends TEMP: and BLOCKED: telemetry
        chassis_writer.write(b"TEMP:42.50\n")
        await chassis_writer.drain()
        await _wait_until(lambda: state.snapshot.temp_legs_c == 42.5)

        chassis_writer.write(b"BLOCKED:\n")
        await chassis_writer.drain()
        await _wait_until(lambda: state.snapshot.obstacle_blocked is True)
        # Because robot was driving forward when BLOCKED arrived, chassis receives immediate CMD:S\n
        auto_stop_cmd = await asyncio.wait_for(c_reader.readline(), timeout=1.0)
        assert auto_stop_cmd == b"CMD:S\n"

        # Connect mock ESP32 #2 (8-DOF Arms)
        a_reader, arm_writer = await asyncio.open_connection("127.0.0.1", arms.bound_port)
        arm_writer.write(b"ARMS_V2_READY\nTEMP:38.75\n")
        await arm_writer.drain()
        await _wait_until(
            lambda: state.snapshot.esp32_arm_connected
            and arms.is_ready
            and state.snapshot.temp_arms_c == 38.75
        )
        assert state.snapshot.active_backend == "hardware"

        # Send arm joint commands -> verify LS:90\n and strict LG:45\n clamp
        await router.set_arm_joint("LS", 90)
        assert await asyncio.wait_for(a_reader.readline(), timeout=1.0) == b"LS:90\n"

        await router.set_arm_joint("LG", 140)
        assert await asyncio.wait_for(a_reader.readline(), timeout=1.0) == b"LG:45\n"

        # Disconnect ESP32 #2 -> gracefully falls back to hybrid
        arm_writer.close()
        await arm_writer.wait_closed()
        arm_writer = None
        await _wait_until(lambda: not state.snapshot.esp32_arm_connected)
        assert state.snapshot.active_backend == "hybrid"
        assert state.snapshot.temp_arms_c is None
    finally:
        for w in (chassis_writer, arm_writer):
            if w is not None:
                w.close()
                await w.wait_closed()
        await router.stop()


@pytest.mark.asyncio
async def test_estop_drains_queue_resets_autonomous_and_sends_immediate_stop() -> None:
    state = RobotStateStore(Settings(rova_mode="hybrid"))
    sim = SimulatedRobot(state, tick_interval_s=0.05)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    arms = ESP32ArmBridge(state, host="127.0.0.1", port=0)
    router = HybridHardwareRouter(state, sim, chassis, arms, mode="hybrid")

    hook_called = False

    async def _estop_hook() -> None:
        nonlocal hook_called
        hook_called = True

    router.register_estop_hook(_estop_hook)

    await router.start()
    c_writer = None
    try:
        c_reader, c_writer = await asyncio.open_connection("127.0.0.1", chassis.bound_port)
        await _wait_until(lambda: state.snapshot.esp32_chassis_connected)

        # Put robot into autonomous mode + active gesture + backlog of queued drive commands
        state.update(autonomous_mode=True, autonomous_goal="Patrol room")
        await router.perform_gesture("wave")
        initial_token = chassis.audio_stream_token

        # Pause worker briefly by filling queue synchronously before yielding to event loop
        chassis._cmd_queue.put_nowait(b"CMD:F:2000\n")
        chassis._cmd_queue.put_nowait(b"CMD:L:1500\n")
        chassis._cmd_queue.put_nowait(b"CMD:R:1500\n")
        assert chassis.pending_commands == 3

        await router.emergency_stop()

        # Verify all E-STOP invariants
        assert chassis.pending_commands == 0
        assert chassis.audio_stream_token > initial_token
        assert state.snapshot.autonomous_mode is False
        assert state.snapshot.autonomous_goal == ""
        assert state.snapshot.drive.command == "S"
        assert hook_called is True

        # Only CMD:S\n should arrive on the wire — queued commands were drained!
        line = await asyncio.wait_for(c_reader.readline(), timeout=1.0)
        assert line == b"CMD:S\n"
    finally:
        if c_writer is not None:
            c_writer.close()
            await c_writer.wait_closed()
        await router.stop()


@pytest.mark.asyncio
async def test_hardware_mode_rejects_when_esp32_offline() -> None:
    state = RobotStateStore(Settings(rova_mode="hardware"))
    sim = SimulatedRobot(state)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    arms = ESP32ArmBridge(state, host="127.0.0.1", port=0)
    router = HybridHardwareRouter(state, sim, chassis, arms, mode="hardware")

    await router.start()
    try:
        with pytest.raises(HardwareNotConnectedError):
            await router.move("F", 500)
        with pytest.raises(HardwareNotConnectedError):
            await router.set_arm_joint("LS", 90)
    finally:
        await router.stop()


def test_chassis_telemetry_parser_separates_interleaved_pcm() -> None:
    buf = bytearray(b"\x01\x02TEMP:41.25\r\n\x03\x04BLO")
    lines1, audio1 = extract_telemetry_and_audio(buf)
    assert lines1 == ["TEMP:41.25"]
    assert audio1 == b"\x01\x02\x03\x04"
    assert bytes(buf) == b"BLO"

    buf.extend(b"CKED:\n\x05\x06")
    lines2, audio2 = extract_telemetry_and_audio(buf)
    assert lines2 == ["BLOCKED:"]
    assert audio2 == b"\x05\x06"
    assert len(buf) == 0


@pytest.mark.asyncio
async def test_reminder_manager_persistence_and_due_trigger(tmp_path: Path) -> None:
    reminders_file = tmp_path / "reminders.json"
    triggered: list[str] = []

    async def on_due(item) -> None:
        triggered.append(item.id)

    mgr = ReminderManager(reminders_file, poll_interval_s=60.0, on_due=on_due)
    await mgr.start()
    try:
        base_now = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        item = await mgr.add("10:30", "Demo check", now=base_now)
        assert item.time_str == "10:30"
        assert len(await mgr.list_active()) == 1

        with pytest.raises(ValueError):
            await mgr.add("25:99", "Invalid time")

        # Trigger due check past 10:30
        due = await mgr.check_due_now(now_ts=(base_now + timedelta(minutes=35)).timestamp())
        assert [d.id for d in due] == [item.id]
        assert triggered == [item.id]

        # Dismiss and confirm persistence on reload
        assert await mgr.dismiss(item.id) is True
        assert await mgr.dismiss("missing_id") is False
        assert await mgr.list_active() == []
    finally:
        await mgr.stop()

    # Verify persistence across restarts
    reloaded = ReminderManager(reminders_file, poll_interval_s=60.0)
    await reloaded.start()
    try:
        assert await reloaded.list_active() == []
    finally:
        await reloaded.stop()


@pytest.mark.asyncio
async def test_vision_hub_frame_update_and_mjpeg_stream() -> None:
    state = RobotStateStore(Settings(rova_mode="simulation"))
    hub = VisionHub(state, source="browser", max_width=320)
    await hub.start()
    try:
        assert state.snapshot.camera_connected is False

        # Create oversized PNG (800x400) -> VisionHub normalizes to <=320px JPEG
        raw_buf = BytesIO()
        Image.new("RGB", (800, 400), color=(20, 120, 220)).save(raw_buf, format="PNG")
        stored = await hub.update_frame(raw_buf.getvalue())

        assert state.snapshot.camera_connected is True
        assert hub.get_latest_frame() == stored
        with Image.open(BytesIO(stored)) as decoded:
            assert decoded.format == "JPEG"
            assert decoded.width == 320
            assert decoded.height == 160

        stream = hub.mjpeg_stream(max_fps=10.0)
        chunk = await stream.__anext__()
        await stream.aclose()
        assert chunk.startswith(b"--frame\r\nContent-Type: image/jpeg\r\n")
        assert stored in chunk
    finally:
        await hub.stop()
