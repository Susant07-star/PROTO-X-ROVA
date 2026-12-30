"""Interactive 8-DOF arm calibration & pre-mount homing server for ESP32 #2 (:4001).

Use this tool BEFORE bolting the arm links onto the servo shafts:
  1. Connect all 8 servos to PCA9685 with the mechanical arm links DETACHED.
  2. Stop the main ROVA server (so TCP port 4001 is free), then run:
       python software/tools/arm_calibration.py
  3. Power on ESP32 #2 and wait for it to connect.
  4. Type `home` to move every servo shaft to its exact neutral mounting degree.
  5. Bolt the arm brackets/horns onto the shafts in the neutral pose, then test
     small +/-10 degree steps before running full gestures.
"""

from __future__ import annotations

import socket
import time

HOST = "0.0.0.0"
PORT = 4001

JOINT_INFO: dict[str, tuple[int, int, int, str]] = {
    # Joint: (pca9685_channel, home_angle, max_safe_angle, label)
    "LS": (0, 90, 180, "Left Shoulder"),
    "LE": (1, 0, 180, "Left Elbow"),
    "RS": (2, 90, 180, "Right Shoulder"),
    "RE": (9, 180, 180, "Right Elbow (Ch 9!)"),
    "LW": (4, 90, 180, "Left Wrist"),
    "LG": (5, 45, 45, "Left Gripper [MAX 45 deg]"),
    "RW": (6, 90, 180, "Right Wrist"),
    "RG": (7, 45, 45, "Right Gripper [MAX 45 deg]"),
}

HOME_SEQUENCE: tuple[tuple[str, int], ...] = tuple(
    (joint, meta[1]) for joint, meta in JOINT_INFO.items()
)


def detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "192.168.137.1"


def validate_arm_command(raw: str) -> tuple[str, int, str | None]:
    """Parse and clamp a `<JOINT>:<ANGLE>` command safely.

    Returns (joint, clamped_angle, warning_message_or_none).
    Raises ValueError on malformed syntax or unknown joint code.
    """
    text = raw.strip().upper()
    if ":" not in text:
        raise ValueError("Invalid format. Use PART:ANGLE (e.g. LS:90, LG:30) or type 'home'.")

    joint_part, angle_part = text.split(":", 1)
    joint = joint_part.strip()
    if joint not in JOINT_INFO:
        valid = ", ".join(JOINT_INFO.keys())
        raise ValueError(f"Unknown joint '{joint}'. Valid joints: {valid}")

    try:
        requested = int(angle_part.strip())
    except ValueError as exc:
        raise ValueError(f"Angle must be a whole number (got '{angle_part.strip()}').") from exc

    _, _, max_safe, label = JOINT_INFO[joint]
    warning: str | None = None
    clamped = requested
    if requested < 0:
        clamped = 0
        warning = f"[SAFETY CLAMP] {joint} ({label}) clamped {requested} -> 0 deg."
    elif requested > max_safe:
        clamped = max_safe
        if joint in {"LG", "RG"}:
            warning = (
                f"[SAFETY CLAMP] {joint} ({label}) capped at {max_safe} deg "
                f"(requested {requested}) to protect the 3D-printed SG90 gripper!"
            )
        else:
            warning = f"[SAFETY CLAMP] {joint} ({label}) clamped {requested} -> {max_safe} deg."

    return joint, clamped, warning


def print_help() -> None:
    print("\n--- 8-DOF ARM CHANNEL MAP & HOME ANGLES ---")
    for joint, (ch, home, max_safe, label) in JOINT_INFO.items():
        print(f"  {joint:2s} | PCA9685 Ch {ch:2d} | Home: {home:3d} deg | Safe: 0-{max_safe:3d} deg | {label}")
    print("\nCOMMANDS:")
    print("  home          -> Move ALL 8 servos one-by-one to exact mounting home degrees")
    print("  <JOINT>:<DEG> -> Move one joint (e.g. LS:90, LE:20, RE:160, LG:30)")
    print("  help          -> Show this table again")
    print("  exit          -> Close calibration server")
    print("\nSAFETY WARNING:")
    print("  * Mount servo horns AFTER running 'home' with arms detached!")
    print("  * Grippers (LG/RG) are strictly clamped to 0-45 deg.")
    print("  * Stop immediately if any servo buzzes or strains against plastic!\n")


def start_server() -> None:
    local_ip = detect_local_ip()
    print("=============================================")
    print("  PROTO-X-ROVA 8-DOF Arm Calibration Server")
    print("=============================================")
    print(f"Listening on TCP {HOST}:{PORT}")
    print(f"Detected Laptop IP : {local_ip} (Hotspot default: 192.168.137.1)")
    print("Ensure ROVA_SERVER_IP in firmware/arm_controller/secrets.h matches your laptop IP.\n")

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(1)

    print("Waiting for ESP32 #2 (arm_controller.ino) to connect...")
    conn: socket.socket | None = None
    try:
        conn, addr = server.accept()
        print(f"[OK] ESP32 #2 connected from {addr[0]}:{addr[1]}")
        print_help()

        while True:
            raw = input("Command > ").strip()
            if not raw:
                continue
            low = raw.lower()
            if low in {"exit", "quit", "q"}:
                break
            if low == "help":
                print_help()
                continue
            if low in {"home", "center"}:
                print("Moving all 8 joints to mounting HOME pose (staggered 250 ms to avoid current spike)...")
                for joint, angle in HOME_SEQUENCE:
                    wire = f"{joint}:{angle}\n"
                    conn.sendall(wire.encode("ascii"))
                    print(f"  Sent {joint}:{angle}")
                    time.sleep(0.25)
                print("[OK] All 8 joints commanded to HOME. You may now bolt on the arm brackets in neutral pose!\n")
                continue

            try:
                joint, angle, warning = validate_arm_command(raw)
            except ValueError as exc:
                print(f"[ERR] {exc}")
                continue

            if warning:
                print(warning)
            conn.sendall(f"{joint}:{angle}\n".encode("ascii"))
            print(f"Sent: {joint}:{angle}")
    except KeyboardInterrupt:
        print("\nCalibration stopped by user.")
    except OSError as exc:
        print(f"[ERR] Socket error: {exc}")
    finally:
        if conn is not None:
            conn.close()
        server.close()


if __name__ == "__main__":
    start_server()
