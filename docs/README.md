# 📚 PROTO-X-ROVA Documentation Hub

Welcome to the documentation for **PROTO-X-ROVA (v2 — Online Gemini Edition)**. Everything needed to develop the software, test without hardware, wire and flash the physical robot, and run a live demo is organized here.

---

## 🧭 Recommended Reading Order

### 1. Software-First Track (Start Here!)
Build and test the complete AI voice, vision, and control software on a laptop before touching any wires:

1. **[System Architecture](architecture.md)** — How Gemini Live API replaces the old offline stack, and how Simulation vs. Hardware mode works.
2. **[API & Protocols](api-and-protocols.md)** — Gemini tool calls, Web Dashboard API/WebSockets, and ESP32 TCP wire commands.
3. **[Setup & Quickstart](setup-and-quickstart.md)** — Environment setup, `.env` configuration, and launching the software.
4. **[Implementation Roadmap](roadmap.md)** — Clean step-by-step coding milestones for the v2 rebuild.

### 2. Hardware Bring-Up Track (When Connecting the Robot)
Once the software demo works smoothly on a laptop, follow these guides to connect the physical robot:

1. **[Bill of Materials (BOM)](hardware/bom.md)** — Complete list of electronic, power, and mechanical components (plus 3D-printable gripper CAD links).
2. **[Hardware Wiring Guide](hardware/wiring-guide.md)** — Verified pinouts for **ESP32 #1** (BTS7960 motors + I2S audio) and **ESP32 #2** (PCA9685 8-DOF arms), power distribution, and audio troubleshooting.
3. **[Firmware Flashing & Calibration](hardware/firmware-flashing.md)** — Arduino IDE 2.x setup, flashing each sketch, motor smoke testing, and safe servo calibration.

### 3. Demo Day Track
- **[Demo Day Playbook](demo-guide.md)** — Pre-demo checklist, 5-minute live presentation script (English & Nepali), and emergency fallback steps.

---

## 🗂️ Directory Map

| Folder | Contents |
|--------|----------|
| [`docs/`](.) | All project documentation and visual assets (`docs/assets/`) |
| [`software/`](../software/) | Python v2 backend (`backend/`), Web Dashboard (`frontend/`), robot profile (`config/`), and utilities (`tools/`) |
| [`firmware/`](../firmware/) | ESP32 Arduino C++ sketches (`chassis_audio`, `arm_controller`, `camera_webserver`, `tests/motor_test`) |
| [`hardware/`](../hardware/) | Mechanical 3D CAD assets (`hardware/cad/servo-gripper/`) |
