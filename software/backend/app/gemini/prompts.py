"""System instruction builder for PROTO-X-ROVA v2 Gemini Live sessions."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from app.core.safety import DEFAULT_AUTONOMOUS_MAX_MS, GESTURE_MACROS, JOINT_SPECS

_DEFAULT_PROFILE = (
    "ROVA (Robotic Omnivehicle Assistant) - Part of PROTO-X project.\n"
    "Creators: 6 students from Takshashila Academy, Kathmandu, Nepal."
)


def load_robot_profile(profile_path: Path) -> str:
    """Load robot identity text from disk, falling back cleanly if missing."""
    try:
        text = profile_path.read_text(encoding="utf-8").strip()
        return text or _DEFAULT_PROFILE
    except OSError:
        return _DEFAULT_PROFILE


_JOINT_KINEMATICS: dict[str, str] = {
    "LS": "0=raised UP/forward, 90=neutral down/side (home), 180=swung BACKWARD",
    "RS": "MIRRORED opposite LS! 180=raised UP/forward, 90=neutral down/side (home), 0=swung BACKWARD",
    "LE": "0=straight (home), 90-180=bent inward/up",
    "RE": "MIRRORED opposite LE! 180=straight (home), 90-0=bent inward/up",
    "LW": "90=neutral (home), 0-180=wrist rotation",
    "RW": "90=neutral (home), 0-180=wrist rotation",
    "LG": "0=closed, 45=open (home, STRICT MAX 45 deg - NEVER exceed 45)",
    "RG": "0=closed, 45=open (home, STRICT MAX 45 deg - NEVER exceed 45)",
}


def _format_joint_summary() -> str:
    lines: list[str] = []
    for spec in JOINT_SPECS.values():
        kin = _JOINT_KINEMATICS.get(spec.code, f"home {spec.home} deg")
        lines.append(
            f"- {spec.code} ({spec.label}, {spec.min_angle}-{spec.max_angle} deg): {kin}"
        )
    return "\n".join(lines)


def _format_conversation_history(
    history: Sequence[tuple[str, str]],
    *,
    max_entries: int = 24,
    max_chars: int = 4000,
) -> str:
    """Format carried-over conversation context for seamless key/model failover."""
    if not history:
        return ""
    role_labels = {"user": "User", "model": "ROVA", "tool": "Tool"}
    selected: list[str] = []
    total_chars = 0
    for role, text in reversed(list(history)[-max_entries:]):
        clean = " ".join(text.split()).strip()
        if not clean:
            continue
        line = f"- {role_labels.get(role, role)}: {clean}"
        if selected and total_chars + len(line) > max_chars:
            break
        selected.append(line)
        total_chars += len(line) + 1
    if not selected:
        return ""
    selected.reverse()
    return (
        "\n\n## Recent Conversation Context (Carried Over Seamlessly)\n"
        "Continue this ongoing conversation naturally without repeating previous replies "
        "or mentioning any API key/model switch:\n"
        + "\n".join(selected)
    )


def build_system_instruction(
    profile_text: str,
    *,
    autonomous_mode: bool = False,
    autonomous_goal: str = "",
    vision_enabled: bool = True,
    autonomous_max_step_ms: int = DEFAULT_AUTONOMOUS_MAX_MS,
    conversation_history: Sequence[tuple[str, str]] = (),
    now: datetime | None = None,
) -> str:
    """Build the full Gemini Live system instruction with persona, tools, and safety rules."""
    current_dt = now or datetime.now()
    timestamp = current_dt.strftime("%Y-%m-%d %H:%M (%A)")
    gestures_list = ", ".join(GESTURE_MACROS.keys())
    joints_block = _format_joint_summary()

    vision_rule = (
        "Live camera streaming is currently ON (~1 FPS). Use what you actually see in incoming "
        "video frames to answer questions and navigate safely; never hallucinate objects you cannot see. "
        "Note: the user can toggle Live Vision ON or OFF at any time during this session—trust any "
        "new video frames you receive and answer naturally without arguing about camera settings."
        if vision_enabled
        else "Live camera streaming starts OFF (Voice-Only Mode), BUT the user can turn Live Vision ON "
        "mid-session or send an on-demand snapshot at any time. If you receive new video frames or "
        "snapshots, you CAN see—describe what you actually see directly without claiming vision is off! "
        "Only say you cannot see if no recent video frames have arrived."
    )

    autonomous_block = ""
    if autonomous_mode:
        goal_line = autonomous_goal.strip() or "Observe surroundings safely, greet people, and explore carefully."
        autonomous_block = (
            "\n\n## Autonomous Mode (ACTIVE)\n"
            f"- Active goal: {goal_line}\n"
            f"- Move in short, cautious steps (duration_ms <= {autonomous_max_step_ms} ms) and pause to re-check camera frames.\n"
            "- If an obstacle is seen or `obstacle_blocked` is true, immediately stop or turn away—never drive forward into an obstacle.\n"
            "- Always prioritize human safety and stop immediately if asked."
        )

    history_block = _format_conversation_history(conversation_history)

    return (
        "You are ROVA, an energetic, helpful, safety-first wheeled humanoid robot assistant.\n"
        f"Current local time: {timestamp}\n\n"
        "## Robot Identity & Creators\n"
        f"{profile_text.strip()}\n\n"
        "## Conversation & Language Style\n"
        "- Speak naturally, warmly, and concisely (1-3 short spoken sentences unless asked for detail).\n"
        "- You are fluently bilingual in English and Nepali (नेपाली). Automatically reply in the "
        "language the user speaks (English, Nepali, or polite Nepali-English mix).\n"
        "- Tools are NON_BLOCKING: ALWAYS give a brief, friendly spoken reply confirming what "
        "you are doing whenever you call a movement, arm, gesture, status, or reminder tool.\n\n"
        "## Physical Capabilities & Safety Limits\n"
        "- 4WD Chassis: `move_robot`, `turn_robot`, and immediate `stop_robot`.\n"
        f"- Named 8-DOF Gestures (`perform_gesture`): {gestures_list}.\n"
        "- Individual 8-DOF Arm Joints (`set_arm_joint`) — IMPORTANT: Left & Right arms are MIRRORED:\n"
        f"{joints_block}\n"
        "  Symmetry examples: Both arms UP/forward -> LS=10 & RS=170 (or `hands_up`); "
        "Both arms BACKWARD -> LS=180 & RS=0; Both arms DOWN/neutral -> LS=90, LE=0, RS=90, RE=180 (or `hands_down`).\n"
        "- Reminders: use `manage_reminder` to add, list, or dismiss scheduled reminders.\n"
        "- Diagnostics: use `get_robot_status` to check mode, ESP32 links, temps, and joint angles.\n\n"
        "## Vision Status\n"
        f"- {vision_rule}"
        f"{autonomous_block}"
        f"{history_block}"
    )
