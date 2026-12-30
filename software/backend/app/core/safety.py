"""Hardware safety invariants: drive whitelists, duration clamps, 8-DOF limits, and gestures."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

DriveCommand = Literal["F", "B", "L", "R", "S", "X"]
DriveSource = Literal["manual", "ai", "autonomous"]
JointCode = Literal["LS", "LE", "LW", "LG", "RS", "RE", "RW", "RG"]
GestureName = Literal[
    "wave",
    "hands_up",
    "hands_down",
    "open_grippers",
    "close_grippers",
    "salute",
    "handshake",
]

VALID_DRIVE_COMMANDS: frozenset[str] = frozenset({"F", "B", "L", "R", "S", "X"})
DIRECTION_TO_DRIVE_CMD: dict[str, DriveCommand] = {
    "forward": "F",
    "backward": "B",
    "left": "L",
    "right": "R",
    "stop": "S",
}

MANUAL_MIN_DURATION_MS = 0
MANUAL_MAX_DURATION_MS = 10_000
AI_MIN_DURATION_MS = 200
AI_MAX_DURATION_MS = 5_000
DEFAULT_AUTONOMOUS_MAX_MS = 2_500
MIN_TURN_DEGREES = 15
MAX_TURN_DEGREES = 360


@dataclass(frozen=True, slots=True)
class JointSpec:
    """Physical and safety specification for one PCA9685 arm joint."""

    code: JointCode
    channel: int
    home: int
    min_angle: int
    max_angle: int
    label: str


# Exact hardware mapping synchronized with firmware/arm_controller/arm_controller.ino.
# CRITICAL: RE is on PCA9685 channel 9; LG and RG MUST NEVER exceed 45 degrees.
JOINT_SPECS: dict[JointCode, JointSpec] = {
    "LS": JointSpec("LS", channel=0, home=90, min_angle=0, max_angle=180, label="Left Shoulder"),
    "LE": JointSpec("LE", channel=1, home=0, min_angle=0, max_angle=180, label="Left Elbow"),
    "LW": JointSpec("LW", channel=4, home=90, min_angle=0, max_angle=180, label="Left Wrist"),
    "LG": JointSpec("LG", channel=5, home=45, min_angle=0, max_angle=45, label="Left Gripper"),
    "RS": JointSpec("RS", channel=2, home=90, min_angle=0, max_angle=180, label="Right Shoulder"),
    "RE": JointSpec("RE", channel=9, home=180, min_angle=0, max_angle=180, label="Right Elbow"),
    "RW": JointSpec("RW", channel=6, home=90, min_angle=0, max_angle=180, label="Right Wrist"),
    "RG": JointSpec("RG", channel=7, home=45, min_angle=0, max_angle=45, label="Right Gripper"),
}


def default_joint_positions() -> dict[JointCode, int]:
    """Return a fresh copy of the 8-DOF neutral home angles."""
    return {code: spec.home for code, spec in JOINT_SPECS.items()}


def validate_drive_command(cmd: str) -> DriveCommand:
    """Validate and normalize a chassis drive command against the strict whitelist."""
    normalized = cmd.strip().upper()
    if normalized not in VALID_DRIVE_COMMANDS:
        allowed = ", ".join(sorted(VALID_DRIVE_COMMANDS))
        raise ValueError(f"Invalid drive command {cmd!r}; expected one of: {allowed}")
    return normalized  # type: ignore[return-value]


def clamp_drive_duration(
    cmd: str,
    duration_ms: int,
    *,
    source: DriveSource = "manual",
    autonomous_max_ms: int = DEFAULT_AUTONOMOUS_MAX_MS,
) -> int:
    """Clamp motor drive duration according to command type and caller authority."""
    normalized = validate_drive_command(cmd)
    if normalized in ("S", "X"):
        return 0

    ms = int(duration_ms)
    if source == "manual":
        return max(MANUAL_MIN_DURATION_MS, min(MANUAL_MAX_DURATION_MS, ms))

    if source == "autonomous":
        auto_cap = max(AI_MIN_DURATION_MS, min(AI_MAX_DURATION_MS, int(autonomous_max_ms)))
        return max(AI_MIN_DURATION_MS, min(auto_cap, ms))

    return max(AI_MIN_DURATION_MS, min(AI_MAX_DURATION_MS, ms))


def degrees_to_turn_ms(
    degrees: int,
    rotation_360_ms: int = 3200,
    *,
    autonomous: bool = False,
    autonomous_max_ms: int = DEFAULT_AUTONOMOUS_MAX_MS,
) -> int:
    """Convert a clamped turn angle (15-360 deg) into a safe motor duration in ms."""
    clamped_deg = max(MIN_TURN_DEGREES, min(MAX_TURN_DEGREES, int(degrees)))
    raw_ms = round((clamped_deg / 360.0) * rotation_360_ms)
    source: DriveSource = "autonomous" if autonomous else "ai"
    return clamp_drive_duration("L", raw_ms, source=source, autonomous_max_ms=autonomous_max_ms)


def validate_joint(joint: str) -> JointCode:
    """Validate and normalize an 8-DOF arm joint code."""
    normalized = joint.strip().upper()
    if normalized not in JOINT_SPECS:
        allowed = ", ".join(JOINT_SPECS.keys())
        raise ValueError(f"Unknown arm joint {joint!r}; expected one of: {allowed}")
    return normalized  # type: ignore[return-value]


def clamp_joint_angle(joint: str, angle: int | float) -> tuple[JointCode, int]:
    """Validate joint code and clamp angle to safe physical bounds (LG/RG strictly 0-45)."""
    code = validate_joint(joint)
    spec = JOINT_SPECS[code]
    clamped = max(spec.min_angle, min(spec.max_angle, int(round(angle))))
    return code, clamped


@dataclass(frozen=True, slots=True)
class GestureStep:
    """One timed pose keyframe inside a multi-joint gesture macro."""

    joints: dict[JointCode, int]
    hold_ms: int


GESTURE_MACROS: dict[GestureName, tuple[GestureStep, ...]] = {
    "wave": (
        GestureStep({"RS": 170, "RE": 110, "RW": 90, "RG": 45}, hold_ms=450),
        GestureStep({"RW": 50, "RE": 95}, hold_ms=280),
        GestureStep({"RW": 130, "RE": 125}, hold_ms=280),
        GestureStep({"RW": 50, "RE": 95}, hold_ms=280),
        GestureStep({"RW": 130, "RE": 125}, hold_ms=280),
        GestureStep({"RS": 90, "RE": 180, "RW": 90, "RG": 45}, hold_ms=400),
    ),
    "hands_up": (
        GestureStep(
            {"LS": 10, "LE": 20, "LW": 90, "LG": 45, "RS": 170, "RE": 160, "RW": 90, "RG": 45},
            hold_ms=500,
        ),
    ),
    "hands_down": (
        GestureStep(default_joint_positions(), hold_ms=450),
    ),
    "open_grippers": (
        GestureStep({"LG": 45, "RG": 45}, hold_ms=300),
    ),
    "close_grippers": (
        GestureStep({"LG": 0, "RG": 0}, hold_ms=300),
    ),
    "salute": (
        GestureStep({"RS": 165, "RE": 75, "RW": 90, "RG": 0}, hold_ms=900),
        GestureStep({"RS": 90, "RE": 180, "RW": 90, "RG": 45}, hold_ms=400),
    ),
    "handshake": (
        GestureStep({"RS": 135, "RE": 135, "RW": 90, "RG": 40}, hold_ms=450),
        GestureStep({"RG": 10}, hold_ms=300),
        GestureStep({"RE": 120}, hold_ms=250),
        GestureStep({"RE": 145}, hold_ms=250),
        GestureStep({"RE": 120}, hold_ms=250),
        GestureStep({"RG": 45}, hold_ms=250),
        GestureStep({"RS": 90, "RE": 180, "RW": 90, "RG": 45}, hold_ms=400),
    ),
}


def get_gesture_steps(name: str) -> tuple[GestureName, tuple[GestureStep, ...]]:
    """Return validated, clamped pose steps for a named gesture macro."""
    normalized = name.strip().lower()
    if normalized not in GESTURE_MACROS:
        allowed = ", ".join(GESTURE_MACROS.keys())
        raise ValueError(f"Unknown gesture {name!r}; expected one of: {allowed}")

    gesture_key: GestureName = normalized  # type: ignore[assignment]
    safe_steps = tuple(
        GestureStep(
            joints={
                code: clamped
                for j, raw_angle in step.joints.items()
                for code, clamped in (clamp_joint_angle(j, raw_angle),)
            },
            hold_ms=max(50, step.hold_ms),
        )
        for step in GESTURE_MACROS[gesture_key]
    )
    return gesture_key, safe_steps
