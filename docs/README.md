# 📚 PROTO-X-ROVA Documentation Hub

Welcome to the documentation for **PROTO-X-ROVA (v2 — Online Gemini Edition)**. Everything needed for future coding agents, software developers, hardware builders, and demo operators is organized here.

---

## 🧭 Recommended Reading Order

### 0. For Developers & AI Coding Agents (Read First!)
- **[`AGENTS.md`](../AGENTS.md)** — Locked tech stack (**FastAPI + Gemini Live + React/TS/Vite/Tailwind + Dual ESP32**), directory boundaries, non-negotiable API/safety invariants, and dev/test commands.

### 1. Software-First Track (Build & Test on Laptop/Phone First)
1. **[System Architecture](architecture.md)** — Gemini Live voice + vision + autonomous modes, dual-speaker routing (`Phone/Laptop`, `Robot`, `Both`), and the Simulation ↔ ESP32 HAL.
2. **[Networking & Remote Access](networking-and-remote-access.md)** — How React+Vite is served by FastAPI on one port (`:8080`), local HTTPS for phone mic/webcam, and remote HTTPS tunneling when collaborating from afar.
3. **[API & Protocols](api-and-protocols.md)** — Complete Gemini tool schemas, FastAPI REST & WebSocket contracts, and ESP32 TCP wire protocols (`:4000` & `:4001`).
4. **[Setup & Quickstart](setup-and-quickstart.md)** — Python + Node/Vite setup, `.env` config, and hardware connection walkthrough.
5. **[Implementation Roadmap](roadmap.md)** — Exact phased coding milestones for the v2 build.

### 2. Hardware Bring-Up Track (When Connecting the Physical Robot)
1. **[Field Bring-Up, Servo Mounting, 2-Phone & Cloudflare Guide](brother-bringup-and-testing-guide.md)** — **All-in-one brother-ready checklist:** pre-mount servo homing (`home`), motor test, 2-phone camera/mic setup, and Cloudflare Tunnel remote access.
2. **[Bill of Materials (BOM)](hardware/bom.md)** — Consolidated electronics, power, drive, arm, and 3D-printed CAD parts list.
3. **[Hardware Wiring Guide](hardware/wiring-guide.md)** — Verified pinouts for **ESP32 #1** (BTS7960 + I2S speaker) and **ESP32 #2** (PCA9685 8-DOF arms, Right Elbow on Ch 9), power distribution, and audio troubleshooting.
4. **[Firmware Flashing & Calibration](hardware/firmware-flashing.md)** — Arduino IDE 2.x setup, ESP32 Core v3.x flashing steps, motor test, and safe servo calibration.

### 3. Demo Day Track
- **[Demo Day Playbook](demo-guide.md)** — Pre-demo checklist, 5-minute live presentation script (English & Nepali, Voice-Only vs. Live Vision vs. Autonomous Mode), and emergency fallback steps.

---

## 🗂️ Directory Map

| Folder | Contents |
|--------|----------|
| [`AGENTS.md`](../AGENTS.md) | Canonical engineering contract for AI coding agents & developers |
| [`docs/`](.) | All architecture, networking, API, setup, demo, and hardware documentation + `docs/assets/` |
| [`software/`](../software/) | Python FastAPI backend (`backend/`), React+TS+Vite+Tailwind dashboard (`frontend/`), configs (`config/`), and utilities (`tools/`) |
| [`firmware/`](../firmware/) | ESP32 Arduino C++ sketches (`chassis_audio`, `arm_controller`, `camera_webserver`, `tests/motor_test`) |
| [`hardware/`](../hardware/) | Mechanical 3D CAD assets (`hardware/cad/servo-gripper/`) |
