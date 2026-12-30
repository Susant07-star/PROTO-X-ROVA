"""Phase 2 tests for Gemini NON_BLOCKING tool declarations, prompts, and ToolDispatcher."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from google.genai import types
import pytest

from app.core.config import Settings
from app.core.reminders import ReminderManager
from app.core.state import RobotStateStore
from app.gemini.prompts import build_system_instruction, load_robot_profile
from app.gemini.tools import ToolDispatcher, build_gemini_tools
from app.hardware.esp32_arms import ESP32ArmBridge
from app.hardware.esp32_chassis import ESP32ChassisBridge
from app.hardware.router import HybridHardwareRouter
from app.hardware.simulator import SimulatedRobot


def test_build_gemini_tools_declares_all_seven_non_blocking_tools() -> None:
    tools = build_gemini_tools()
    assert len(tools) == 1
    decls = tools[0].function_declarations
    assert decls is not None

    names = [d.name for d in decls]
    assert names == [
        "move_robot",
        "turn_robot",
        "stop_robot",
        "set_arm_joint",
        "perform_gesture",
        "get_robot_status",
        "manage_reminder",
    ]
    for decl in decls:
        assert decl.behavior == types.Behavior.NON_BLOCKING


def test_system_instruction_includes_bilingual_profile_and_autonomous_rules() -> None:
    profile = load_robot_profile(Path("nonexistent_profile_fallback.txt"))
    assert "ROVA" in profile

    voice_only = build_system_instruction(
        profile,
        autonomous_mode=False,
        vision_enabled=False,
    )
    assert "Nepali" in voice_only
    assert "Voice-Only Mode" in voice_only
    assert "Autonomous Mode (ACTIVE)" not in voice_only
    assert "STRICT MAX 45 deg" in voice_only

    auto_prompt = build_system_instruction(
        profile,
        autonomous_mode=True,
        autonomous_goal="Greet visitors near the entrance",
        vision_enabled=True,
        autonomous_max_step_ms=2000,
    )
    assert "Autonomous Mode (ACTIVE)" in auto_prompt
    assert "Greet visitors near the entrance" in auto_prompt
    assert "duration_ms <= 2000 ms" in auto_prompt


@pytest.mark.asyncio
async def test_tool_dispatcher_safety_clamps_and_autonomous_cap(tmp_path: Path) -> None:
    settings = Settings(
        rova_mode="simulation",
        autonomous_max_step_ms=2200,
        reminders_file=str(tmp_path / "reminders.json"),
    )
    state = RobotStateStore(settings)
    reminders = ReminderManager(tmp_path / "reminders.json")
    simulator = SimulatedRobot(state)
    chassis = ESP32ChassisBridge(state, host="127.0.0.1", port=0)
    arms = ESP32ArmBridge(state, host="127.0.0.1", port=0)
    hardware = HybridHardwareRouter(
        state=state,
        simulator=simulator,
        chassis=chassis,
        arms=arms,
        mode="simulation",
        autonomous_max_step_ms=settings.autonomous_max_step_ms,
        rotation_360_ms=3200,
    )
    dispatcher = ToolDispatcher(hardware=hardware, state=state, reminders=reminders)

    await hardware.start()
    try:
        # Normal AI move clamps up to 5000 ms
        res_ai = await dispatcher.execute("move_robot", {"direction": "forward", "duration_ms": 9000})
        assert res_ai["ok"] is True
        assert res_ai["cmd"] == "F"
        assert res_ai["duration_ms"] == 5000

        # Autonomous mode clamps strictly to AUTONOMOUS_MAX_STEP_MS (2200 ms)
        state.update(autonomous_mode=True, autonomous_goal="Explore")
        res_auto = await dispatcher.execute("move_robot", {"direction": "forward", "duration_ms": 4500})
        assert res_auto["ok"] is True
        assert res_auto["duration_ms"] == 2200

        # Autonomous turn also respects AUTONOMOUS_MAX_STEP_MS
        res_turn = await dispatcher.execute("turn_robot", {"direction": "left", "degrees": 360})
        assert res_turn["ok"] is True
        assert res_turn["cmd"] == "L"
        assert res_turn["duration_ms"] == 2200

        # Arm joint strictly clamps LG and RG to 45 deg
        res_lg = await dispatcher.execute("set_arm_joint", {"joint": "LG", "angle": 120})
        assert res_lg == {"ok": True, "joint": "LG", "angle": 45}
        res_rg = await dispatcher.execute("set_arm_joint", {"joint": "RG", "angle": 95})
        assert res_rg == {"ok": True, "joint": "RG", "angle": 45}

        # Gesture macro
        res_gest = await dispatcher.execute("perform_gesture", {"gesture": "wave"})
        assert res_gest == {"ok": True, "gesture": "wave"}

        # Stop robot triggers E-STOP and clears autonomous_mode
        res_stop = await dispatcher.execute("stop_robot", {})
        assert res_stop == {"ok": True, "stopped": True}
        assert state.snapshot.autonomous_mode is False
        assert state.snapshot.drive.command == "S"

        # Status read
        res_status = await dispatcher.execute("get_robot_status", {})
        assert res_status["ok"] is True
        assert res_status["status"]["mode"] == "simulation"

        # Reminders add / list / dismiss
        future_hhmm = (datetime.now() + timedelta(hours=2)).strftime("%H:%M")
        res_add = await dispatcher.execute(
            "manage_reminder",
            {"action": "add", "time_24h": future_hhmm, "message": "Demo starts soon"},
        )
        assert res_add["ok"] is True
        rem_id = res_add["reminder"]["id"]

        res_list = await dispatcher.execute("manage_reminder", {"action": "list"})
        assert res_list["ok"] is True
        assert any(r["id"] == rem_id for r in res_list["reminders"])

        res_dismiss = await dispatcher.execute(
            "manage_reminder",
            {"action": "dismiss", "reminder_id": rem_id},
        )
        assert res_dismiss["ok"] is True

        # Invalid arguments return clean ok=False without raising
        bad_dir = await dispatcher.execute("move_robot", {"direction": "fly", "duration_ms": 500})
        assert bad_dir["ok"] is False
        bad_tool = await dispatcher.execute("self_destruct", {})
        assert bad_tool["ok"] is False
    finally:
        await hardware.stop()
