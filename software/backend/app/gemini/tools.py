"""NON_BLOCKING Gemini Live tool declarations and safety-enforced async dispatcher."""

from __future__ import annotations

from typing import Any, Literal

from google.genai import types

from app.core.reminders import ReminderManager
from app.core.safety import DIRECTION_TO_DRIVE_CMD, GESTURE_MACROS, JOINT_SPECS
from app.core.state import RobotStateStore
from app.hardware.base import HardwareNotConnectedError
from app.hardware.router import HybridHardwareRouter


def build_gemini_tools() -> list[types.Tool]:
    """Build all 7 NON_BLOCKING Gemini FunctionDeclarations matching api-and-protocols.md."""
    declarations = [
        types.FunctionDeclaration(
            name="move_robot",
            description="Drive the 4WD chassis forward, backward, left, right, or stop.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "direction": types.Schema(
                        type=types.Type.STRING,
                        enum=["forward", "backward", "left", "right", "stop"],
                        description="Movement direction.",
                    ),
                    "duration_ms": types.Schema(
                        type=types.Type.INTEGER,
                        description="Drive duration in ms (clamped 200-5000; 200-2500 in autonomous mode; 0 for stop).",
                    ),
                },
                required=["direction", "duration_ms"],
            ),
        ),
        types.FunctionDeclaration(
            name="turn_robot",
            description="Turn the robot left or right by an approximate angle in degrees (15-360).",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "direction": types.Schema(
                        type=types.Type.STRING,
                        enum=["left", "right"],
                        description="Turn direction.",
                    ),
                    "degrees": types.Schema(
                        type=types.Type.INTEGER,
                        description="Turn angle in degrees (clamped 15-360).",
                    ),
                },
                required=["direction", "degrees"],
            ),
        ),
        types.FunctionDeclaration(
            name="stop_robot",
            description="Immediate emergency stop: halts motors, clears queue, and stops autonomous mode.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(type=types.Type.OBJECT, properties={}),
        ),
        types.FunctionDeclaration(
            name="set_arm_joint",
            description=(
                "Move one 8-DOF arm servo joint smoothly to a safe target angle (LG/RG max 45 deg). "
                "CRITICAL MIRRORING: LS 0=up/forward, 90=neutral, 180=backward; "
                "RS is MIRRORED (180=up/forward, 90=neutral, 0=backward). "
                "LE 0=straight, 90-180=bent; RE is MIRRORED (180=straight, 90-0=bent)."
            ),
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "joint": types.Schema(
                        type=types.Type.STRING,
                        enum=list(JOINT_SPECS.keys()),
                        description="Joint code: LS, LE, LW, LG, RS, RE, RW, or RG.",
                    ),
                    "angle": types.Schema(
                        type=types.Type.INTEGER,
                        description="Target angle in degrees (0-180; LG/RG strictly clamped to 0-45).",
                    ),
                },
                required=["joint", "angle"],
            ),
        ),
        types.FunctionDeclaration(
            name="perform_gesture",
            description="Perform a coordinated multi-joint dual-arm gesture macro.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "gesture": types.Schema(
                        type=types.Type.STRING,
                        enum=list(GESTURE_MACROS.keys()),
                        description="Named gesture macro.",
                    ),
                },
                required=["gesture"],
            ),
        ),
        types.FunctionDeclaration(
            name="get_robot_status",
            description="Read live robot telemetry: mode, ESP32 connections, temperatures, audio, vision, and joint angles.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(type=types.Type.OBJECT, properties={}),
        ),
        types.FunctionDeclaration(
            name="manage_reminder",
            description="Add, list, or dismiss scheduled robot reminders.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "action": types.Schema(
                        type=types.Type.STRING,
                        enum=["add", "list", "dismiss"],
                        description="Reminder action.",
                    ),
                    "time_24h": types.Schema(
                        type=types.Type.STRING,
                        description="Trigger time in 24-hour HH:MM format (required for action='add').",
                    ),
                    "message": types.Schema(
                        type=types.Type.STRING,
                        description="Reminder message (required for action='add').",
                    ),
                    "reminder_id": types.Schema(
                        type=types.Type.STRING,
                        description="Reminder ID to dismiss (required for action='dismiss').",
                    ),
                },
                required=["action"],
            ),
        ),
    ]
    return [types.Tool(function_declarations=declarations)]


class ToolDispatcher:
    """Executes Gemini Live tool calls strictly through HybridHardwareRouter and core services."""

    def __init__(
        self,
        hardware: HybridHardwareRouter,
        state: RobotStateStore,
        reminders: ReminderManager,
    ) -> None:
        self._hardware = hardware
        self._state = state
        self._reminders = reminders

    async def execute(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Dispatch a tool call by name and return a JSON-serializable result dict."""
        payload = args or {}
        try:
            if name == "move_robot":
                return await self._move_robot(payload)
            if name == "turn_robot":
                return await self._turn_robot(payload)
            if name == "stop_robot":
                await self._hardware.emergency_stop()
                return {"ok": True, "stopped": True}
            if name == "set_arm_joint":
                return await self._set_arm_joint(payload)
            if name == "perform_gesture":
                return await self._perform_gesture(payload)
            if name == "get_robot_status":
                return {"ok": True, "status": self._state.snapshot.model_dump(mode="json")}
            if name == "manage_reminder":
                return await self._manage_reminder(payload)
            return {"ok": False, "error": f"Unknown tool: {name}"}
        except (ValueError, TypeError, HardwareNotConnectedError) as exc:
            return {"ok": False, "error": str(exc)}

    async def _move_robot(self, args: dict[str, Any]) -> dict[str, Any]:
        direction = str(args.get("direction", "")).strip().lower()
        if direction not in DIRECTION_TO_DRIVE_CMD:
            allowed = ", ".join(DIRECTION_TO_DRIVE_CMD.keys())
            raise ValueError(f"Invalid direction {direction!r}; expected one of: {allowed}")
        cmd = DIRECTION_TO_DRIVE_CMD[direction]
        raw_duration = int(args.get("duration_ms", 0 if cmd == "S" else 1000))
        source = "autonomous" if self._state.snapshot.autonomous_mode else "ai"
        applied_cmd, applied_ms = await self._hardware.move(cmd, raw_duration, source=source)
        return {
            "ok": True,
            "direction": direction,
            "cmd": applied_cmd,
            "duration_ms": applied_ms,
            "obstacle_blocked": self._state.snapshot.obstacle_blocked,
        }

    async def _turn_robot(self, args: dict[str, Any]) -> dict[str, Any]:
        direction = str(args.get("direction", "")).strip().lower()
        if direction not in ("left", "right"):
            raise ValueError(f"Invalid turn direction {direction!r}; expected left or right")
        degrees = int(args.get("degrees", 90))
        turn_dir: Literal["left", "right"] = "left" if direction == "left" else "right"
        source = "autonomous" if self._state.snapshot.autonomous_mode else "ai"
        applied_cmd, applied_ms = await self._hardware.turn(turn_dir, degrees, source=source)
        return {
            "ok": True,
            "direction": turn_dir,
            "cmd": applied_cmd,
            "duration_ms": applied_ms,
        }

    async def _set_arm_joint(self, args: dict[str, Any]) -> dict[str, Any]:
        joint = str(args.get("joint", ""))
        angle = int(args.get("angle", 0))
        code, clamped = await self._hardware.set_arm_joint(joint, angle)
        return {"ok": True, "joint": code, "angle": clamped}

    async def _perform_gesture(self, args: dict[str, Any]) -> dict[str, Any]:
        gesture = str(args.get("gesture", ""))
        applied = await self._hardware.perform_gesture(gesture)
        return {"ok": True, "gesture": applied}

    async def _manage_reminder(self, args: dict[str, Any]) -> dict[str, Any]:
        action = str(args.get("action", "")).strip().lower()
        if action == "add":
            time_24h = str(args.get("time_24h", "")).strip()
            message = str(args.get("message", "")).strip()
            item = await self._reminders.add(time_24h, message)
            return {"ok": True, "action": "add", "reminder": item.model_dump(mode="json")}
        if action == "list":
            items = await self._reminders.list_active()
            return {
                "ok": True,
                "action": "list",
                "reminders": [item.model_dump(mode="json") for item in items],
            }
        if action == "dismiss":
            reminder_id = str(args.get("reminder_id", "")).strip()
            if not reminder_id:
                raise ValueError("reminder_id is required when action='dismiss'")
            dismissed = await self._reminders.dismiss(reminder_id)
            if not dismissed:
                return {"ok": False, "error": f"Reminder {reminder_id!r} not found"}
            return {"ok": True, "action": "dismiss", "reminder_id": reminder_id}
        raise ValueError(f"Invalid reminder action {action!r}; expected add, list, or dismiss")
