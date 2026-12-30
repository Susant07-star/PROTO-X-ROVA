"""Unit tests for Phase 1 drive/servo safety clamps, joint mappings, and gesture macros."""

from __future__ import annotations

import pytest

from app.core.safety import (
    GESTURE_MACROS,
    JOINT_SPECS,
    clamp_drive_duration,
    clamp_joint_angle,
    default_joint_positions,
    degrees_to_turn_ms,
    get_gesture_steps,
    validate_drive_command,
    validate_joint,
)


class TestDriveSafety:
    @pytest.mark.parametrize("raw,expected", [("f", "F"), (" B ", "B"), ("l", "L"), ("R", "R"), ("s", "S"), ("x", "X")])
    def test_valid_drive_commands_normalized(self, raw: str, expected: str) -> None:
        assert validate_drive_command(raw) == expected

    @pytest.mark.parametrize("invalid", ["", " ", "Z", "FORWARD", "F:1000", "CMD:F", "1"])
    def test_invalid_drive_commands_rejected(self, invalid: str) -> None:
        with pytest.raises(ValueError):
            validate_drive_command(invalid)

    def test_manual_duration_clamps(self) -> None:
        assert clamp_drive_duration("F", -250, source="manual") == 0
        assert clamp_drive_duration("F", 0, source="manual") == 0
        assert clamp_drive_duration("F", 1500, source="manual") == 1500
        assert clamp_drive_duration("F", 99_999, source="manual") == 10_000
        assert clamp_drive_duration("S", 5000, source="manual") == 0
        assert clamp_drive_duration("X", 5000, source="manual") == 0

    def test_ai_and_autonomous_duration_clamps(self) -> None:
        assert clamp_drive_duration("F", 50, source="ai") == 200
        assert clamp_drive_duration("F", 3000, source="ai") == 3000
        assert clamp_drive_duration("F", 9000, source="ai") == 5000
        assert clamp_drive_duration("S", 1000, source="ai") == 0

        assert clamp_drive_duration("F", 50, source="autonomous") == 200
        assert clamp_drive_duration("F", 4000, source="autonomous", autonomous_max_ms=2500) == 2500
        # Even if autonomous_max_ms is misconfigured above 5000, hard AI cap holds
        assert clamp_drive_duration("F", 9000, source="autonomous", autonomous_max_ms=9999) == 5000

    def test_turn_degrees_to_ms_clamps(self) -> None:
        assert degrees_to_turn_ms(5, rotation_360_ms=3200) == 200
        assert degrees_to_turn_ms(90, rotation_360_ms=3200) == 800
        assert degrees_to_turn_ms(720, rotation_360_ms=3200) == 3200
        assert degrees_to_turn_ms(360, rotation_360_ms=3200, autonomous=True, autonomous_max_ms=2500) == 2500


class TestArmSafety:
    def test_exact_pca9685_channel_and_home_mapping(self) -> None:
        expected_channels = {
            "LS": (0, 90, 180),
            "LE": (1, 0, 180),
            "LW": (4, 90, 180),
            "LG": (5, 45, 45),
            "RS": (2, 90, 180),
            "RE": (9, 180, 180),  # RE MUST stay on channel 9!
            "RW": (6, 90, 180),
            "RG": (7, 45, 45),
        }
        assert set(JOINT_SPECS.keys()) == set(expected_channels.keys())
        for code, (channel, home, max_angle) in expected_channels.items():
            spec = JOINT_SPECS[code]  # type: ignore[index]
            assert spec.channel == channel
            assert spec.home == home
            assert spec.min_angle == 0
            assert spec.max_angle == max_angle

        assert default_joint_positions() == {
            "LS": 90,
            "LE": 0,
            "LW": 90,
            "LG": 45,
            "RS": 90,
            "RE": 180,
            "RW": 90,
            "RG": 45,
        }

    @pytest.mark.parametrize("gripper", ["LG", "RG", "lg", "rg"])
    def test_grippers_strictly_capped_at_45_degrees(self, gripper: str) -> None:
        assert clamp_joint_angle(gripper, -15) == (gripper.upper(), 0)
        assert clamp_joint_angle(gripper, 0) == (gripper.upper(), 0)
        assert clamp_joint_angle(gripper, 45) == (gripper.upper(), 45)
        assert clamp_joint_angle(gripper, 46) == (gripper.upper(), 45)
        assert clamp_joint_angle(gripper, 180) == (gripper.upper(), 45)

    def test_non_gripper_joints_clamped_0_to_180(self) -> None:
        assert clamp_joint_angle("LS", -10) == ("LS", 0)
        assert clamp_joint_angle("re", 250) == ("RE", 180)
        assert clamp_joint_angle("RW", 95) == ("RW", 95)

    @pytest.mark.parametrize("bad_joint", ["", "XX", "L1", "GRIPPER"])
    def test_unknown_joint_rejected(self, bad_joint: str) -> None:
        with pytest.raises(ValueError):
            validate_joint(bad_joint)
        with pytest.raises(ValueError):
            clamp_joint_angle(bad_joint, 90)

    def test_all_named_gestures_valid_and_within_safety_bounds(self) -> None:
        expected = {
            "wave",
            "hands_up",
            "hands_down",
            "open_grippers",
            "close_grippers",
            "salute",
            "handshake",
        }
        assert set(GESTURE_MACROS.keys()) == expected

        for name in expected:
            resolved, steps = get_gesture_steps(name.upper())
            assert resolved == name
            assert len(steps) >= 1
            for step in steps:
                for joint, angle in step.joints.items():
                    spec = JOINT_SPECS[joint]
                    assert spec.min_angle <= angle <= spec.max_angle
                    if joint in ("LG", "RG"):
                        assert angle <= 45

    def test_unknown_gesture_rejected(self) -> None:
        with pytest.raises(ValueError):
            get_gesture_steps("backflip")
