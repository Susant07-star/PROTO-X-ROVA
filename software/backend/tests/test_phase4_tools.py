"""Phase 4 verification tests: arm calibration guardrails, TLS cert generation, firmware checks, & 2-phone vision."""

from __future__ import annotations

import base64
from io import BytesIO
import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app.api.main import app
from app.core.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_tool_module(rel_path: str, name: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_arm_calibration_safety_clamps():
    mod = _load_tool_module("software/tools/arm_calibration.py", "arm_calibration")

    # Valid normal joint
    joint, angle, warn = mod.validate_arm_command("ls:90")
    assert (joint, angle, warn) == ("LS", 90, None)

    # Strict gripper 0-45 clamp
    joint, angle, warn = mod.validate_arm_command("LG:120")
    assert joint == "LG"
    assert angle == 45
    assert warn is not None and "45" in warn

    joint, angle, warn = mod.validate_arm_command("RG:90")
    assert joint == "RG"
    assert angle == 45
    assert warn is not None

    # Negative angle clamps to 0
    joint, angle, warn = mod.validate_arm_command("RE:-15")
    assert joint == "RE"
    assert angle == 0
    assert warn is not None

    # Rejects unknown joint & malformed syntax
    with pytest.raises(ValueError):
        mod.validate_arm_command("XX:90")
    with pytest.raises(ValueError):
        mod.validate_arm_command("LS90")


def test_generate_cert_creates_valid_san_certificate(tmp_path: Path):
    from cryptography import x509

    mod = _load_tool_module("software/tools/generate_cert.py", "generate_cert")
    cert_path, key_path = mod.generate_self_signed_cert(
        tmp_path, extra_ips=["192.168.137.1"], days=30
    )
    assert cert_path.is_file()
    assert key_path.is_file()

    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    dns_names = san.get_values_for_type(x509.DNSName)
    ip_addrs = [str(ip) for ip in san.get_values_for_type(x509.IPAddress)]
    assert "localhost" in dns_names
    assert "127.0.0.1" in ip_addrs
    assert "192.168.137.1" in ip_addrs


def test_firmware_folder_rules_and_safety_invariants():
    firmware_root = REPO_ROOT / "firmware"
    ino_files = list(firmware_root.rglob("*.ino"))
    assert len(ino_files) >= 4
    for ino in ino_files:
        assert ino.stem == ino.parent.name, f"Arduino folder mismatch: {ino}"

    chassis = (firmware_root / "chassis_audio" / "chassis_audio.ino").read_text(encoding="utf-8")
    assert "ledcAttach(" in chassis
    assert "ledcSetup(" not in chassis
    assert "I2S_MODE_RX" not in chassis
    assert "I2S_MODE_TX" in chassis
    assert 'secrets.h' in chassis
    assert "ENABLE_IR_OBSTACLE_SENSOR" in chassis
    assert "MOTOR_HOLD_WATCHDOG_MS" in chassis
    assert (firmware_root / "chassis_audio" / "secrets.example.h").is_file()

    arms = (firmware_root / "arm_controller" / "arm_controller.ino").read_text(encoding="utf-8")
    assert "#define PORT_RE 9" in arms
    assert "#define GRIPPER_SAFE_LIMIT 45" in arms
    assert 'secrets.h' in arms
    assert (firmware_root / "arm_controller" / "secrets.example.h").is_file()

    cam = (firmware_root / "camera_webserver" / "camera_webserver.ino").read_text(encoding="utf-8")
    assert "config.pixel_format = PIXFORMAT_JPEG;" in cam
    assert "PIXFORMAT_RGB565" not in cam
    assert 'secrets.h' in cam
    assert (firmware_root / "camera_webserver" / "secrets.example.h").is_file()


def test_two_phone_camera_sharing_over_ws_live(tmp_path: Path):
    """Phone A streams camera over /ws/live while Phone B views /video_feed & controls."""
    settings = Settings(
        rova_mode="simulation",
        enable_esp32_tcp=False,
        reminders_path=tmp_path / "reminders.json",
    )

    img = Image.new("RGB", (160, 120), color=(34, 211, 238))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=80)
    jpeg_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    app.state.settings_override = settings
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/ws/live") as phone_a:
                _ = phone_a.receive_json()  # initial session_status
                # Vision is OFF (Voice-Only), yet Phone A still feeds VisionHub for Phone B preview/Look!
                phone_a.send_json({"type": "video_frame", "jpeg_b64": jpeg_b64})

                status_resp = client.get("/api/status").json()
                assert status_resp["camera_connected"] is True
                assert status_resp["camera_source"] == "browser"

                # Phone A stops camera -> camera_connected clears cleanly
                phone_a.send_json({"type": "camera_stop"})
                phone_a.send_json({"type": "set_vision_enabled", "enabled": False})
                status_after = client.get("/api/status").json()
                assert status_after["camera_connected"] is False
    finally:
        app.state.settings_override = None
