<div align="center">
  <img src="docs/assets/hero-banner.png" alt="PROTO-X-ROVA AI Humanoid Robot Banner" width="100%" />

  # 🤖 PROTO-X-ROVA (v2 — Online Gemini Edition)

  **Real-Time Multimodal AI Humanoid Assistant • Gemini Live Voice & Vision • React + FastAPI • Dual-ESP32 Robotics**

  [![Python](https://img.shields.io/badge/Python-3.11+-3776AB.svg)](https://www.python.org/)
  [![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
  [![React + Vite](https://img.shields.io/badge/Frontend-React%20%2B%20TS%20%2B%20Tailwind-61DAFB.svg)](https://vitejs.dev/)
  [![Gemini Live](https://img.shields.io/badge/AI-Gemini%20Live%20API-4285F4.svg)](https://ai.google.dev/)
  [![ESP32](https://img.shields.io/badge/Firmware-ESP32%20C++-E7352C.svg)](https://www.espressif.com/)
  [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
</div>

---

## 🌟 Overview

**ROVA** (*Robotic Omni-Vehicle Assistant*) — part of **Project PROTO-X** — is an open-source, AI-powered wheeled humanoid assistant originally built by students at **Takshashila Academy, Kathmandu, Nepal** (funded with an NPR 75,000 college grant).

In **v2**, ROVA transitions from a fragmented offline stack (Faster-Whisper + Ollama + pyttsx3 + YOLOv8) to a clean, demo-ready **Online Gemini Live Multimodal** platform:

- **One Unified AI Brain (`google-genai >= 3.7.0` + `gemini-live-1` / `gemini-4-live` Free tier):** Native bidirectional voice conversation (English, Nepali & 70+ languages), continuous live camera vision (toggleable on/off for voice-only testing), instant barge-in interruption, and structured non-blocking function calling.
- **Software-First, Hardware-Ready:** Build, test, and demo everything on a laptop/phone using the built-in 2D Robot Simulator — then connect the physical dual-ESP32 robot over local WiFi with zero code changes.
- **Single-Origin Local Hosting + Remote HTTPS Support:** FastAPI runs on the local demo laptop next to the ESP32s and serves the compiled **React + TypeScript + Tailwind CSS** dashboard directly on port `8080`, with optional local HTTPS for phone mic/webcam access and one-command remote tunnel support for off-site collaboration.
- **Dual Speaker & Multi-Device Control:** Control ROVA via Phone Web Controller, Laptop Keyboard/Dashboard, or hands-free voice — and route ROVA's spoken replies to the **Robot's onboard speaker**, the **Phone/Laptop speaker**, or **Both simultaneously**.

<div align="center">
  <img src="docs/assets/rova-prototype.jpeg" alt="PROTO-X-ROVA Physical Prototype Overview" width="82%" />
  <p><i>The physical PROTO-X-ROVA prototype built at Takshashila Academy</i></p>
</div>

---

## ✨ Key Capabilities

| Capability | How ROVA v2 Works |
|------------|-------------------|
| **🗣️ Live Voice + Dual Speaker Routing** | Real-time speech-to-speech via Gemini Live (`16 kHz` PCM in, `24 kHz` PCM out) with instant barge-in, automatic English/Nepali switching, and selectable audio output (`Phone/Laptop`, `Robot ESP32 Speaker`, or `Both`). |
| **👁️ Switchable Live Vision & Autonomous Mode** | Stream live JPEG frames (`~1 FPS`) into Gemini Live for real-time scene understanding, toggle video **OFF** for fast voice-only tests, or engage **Autonomous Mode** (continuous audio + vision + guarded tool execution). |
| **🦾 Structured Robot Control** | Gemini calls typed `NON_BLOCKING` tools (`move_robot`, `turn_robot`, `set_arm_joint`, `perform_gesture`, `get_robot_status`) with strict software safety clamps. |
| **📱 Phone & Laptop Web Dashboard** | Modern **React + TypeScript + Tailwind CSS** responsive dashboard: touch D-pad + WASD/Arrows, 8-DOF arm sliders, 1-tap gestures, live camera feed, 2D robot simulator, live transcripts, tool logs, and persistent **E-STOP**. |
| **⚡ Dual-ESP32 Hardware Ready** | ESP32 #1 handles 4WD BTS7960 drive + I2S audio (`TCP :4000`); ESP32 #2 handles PCA9685 8-servo arms (`TCP :4001`); optional ESP32-CAM or Phone IP Webcam. |

---

## 🏗️ High-Level Architecture

```mermaid
graph TB
    subgraph Clients["Control Clients (Phone / Laptop / Remote Helper)"]
        UI["React + TS + Tailwind Dashboard\n(Served by FastAPI on :8080)"]
        BMic["Browser Mic / Speaker / Webcam\n(HTTP on localhost, HTTPS on Phone/Remote)"]
    end

    subgraph Backend["Local Demo Laptop — FastAPI + Asyncio (:8080)"]
        API["REST + WebSockets (/ws/live, /ws/telemetry)\n+ Static React SPA (dist/)"]
        Brain["Gemini Live Session Manager\n(Voice-Only | Live Vision | Autonomous)"]
        AudioMux["Audio Router\n(Input: Browser/ESP32 | Output: Browser/ESP32/Both)"]
        HAL["Hardware Abstraction Layer\n(Hybrid: Simulator ↔ Live ESP32)"]
    end

    subgraph Cloud["Google Cloud"]
        GLive["Gemini Live API\n(gemini-live-1 / gemini-4-live)"]
    end

    subgraph Hardware["Physical Robot (Local 2.4 GHz WiFi / Hotspot)"]
        ESP1["ESP32 #1: 4WD BTS7960 + INMP441/MAX98357A\nTCP :4000"]
        ESP2["ESP32 #2: PCA9685 8-DOF Arms\nTCP :4001"]
        CAM["Phone IP Cam / ESP32-CAM\n(Optional)"]
    end

    UI <--> API
    BMic <--> API
    API <--> Brain
    API <--> AudioMux
    Brain <-->|WebSocket Audio + Video + Tools| GLive
    Brain --> HAL
    AudioMux <-->|16kHz PCM| HAL
    HAL <-->|TCP :4000| ESP1
    HAL <-->|TCP :4001| ESP2
    CAM -.-> API
```

---

## 📁 Repository Structure

```text
PROTO-X-ROVA/
├── AGENTS.md                        # Engineering contract for AI coding agents & developers
├── .agents/skills/                  # Pre-bundled AI coding skills (auto-loaded on git pull!)
├── .vscode/                         # Shared VS Code extensions & Python/pytest workspace config
├── scripts/                         # One-click setup & start scripts (Windows .ps1 & Linux/Mac .sh)
├── skills-lock.json                 # Upstream skills lockfile
├── README.md                        # Project overview & quickstart
├── LICENSE                          # MIT License
├── .env.example                     # Unified environment template
├── .gitignore                       # Unified gitignore (Python, Node/Vite, certs, Arduino)
│
├── docs/                            # Complete project documentation
│   ├── README.md                    # Documentation hub & reading order
│   ├── architecture.md              # Gemini Live, dual-audio routing, vision & autonomous modes
│   ├── api-and-protocols.md         # Gemini tools, REST/WebSocket API, ESP32 TCP protocols
│   ├── networking-and-remote-access.md # Local single-origin hosting, local HTTPS & remote tunnel
│   ├── setup-and-quickstart.md      # Software demo setup + hardware connection steps
│   ├── demo-guide.md                # Live demo script, tips, and fallback checklist
│   ├── roadmap.md                   # Coding milestones (Phase 1 Software -> Phase 4 Hardware)
│   ├── hardware/                    # wiring-guide.md, firmware-flashing.md, bom.md
│   └── assets/                      # Banner & real robot prototype imagery
│
├── software/                        # Backend + React Frontend + Configs + Tools
│   ├── requirements.txt             # Python v2 dependencies
│   ├── backend/                     # FastAPI + Gemini Live + HAL + VisionHub + Pytest suite
│   ├── frontend/                    # React + TypeScript + Vite + Tailwind CSS dashboard
│   ├── config/                      # robot_profile.txt & reminders.json.example
│   └── tools/                       # arm_calibration.py & TLS cert helper
│
├── firmware/                        # ESP32 Arduino C++ sketches (Arduino IDE ready)
│   ├── chassis_audio/               # ESP32 #1: 4WD BTS7960 motors + I2S mic/speaker
│   ├── arm_controller/              # ESP32 #2: PCA9685 8-servo smooth arm controller
│   ├── camera_webserver/            # Optional ESP32-CAM MJPEG server
│   └── tests/motor_test/            # Standalone BTS7960 wiring smoke test
│
└── hardware/                        # Mechanical design files
    └── cad/servo-gripper/           # 3D-printable SG90 gripper (.stl, .step, .f3d)
```

---

## 📚 Documentation Index

| Document | Purpose |
|----------|---------|
| **[AGENTS.md](AGENTS.md)** | **Start here for developers & coding agents:** locked stack, rules, and safety invariants |
| **[Hardware Bring-Up, Servo, 2-Phone & Cloudflare Guide](docs/brother-bringup-and-testing-guide.md)** | **Start here for hardware testing:** pre-mount servo homing, 2-phone camera/mic setup, and Cloudflare remote access |
| [Documentation Hub](docs/README.md) | Reading order for software developers, hardware builders, and demo operators |
| [System Architecture](docs/architecture.md) | Gemini Live voice/vision pipeline, dual-speaker routing, autonomous mode, and HAL |
| [Networking & Remote Access](docs/networking-and-remote-access.md) | Single-origin serving, Phone HTTPS setup, and remote monitoring/control from afar |
| [API & Protocols](docs/api-and-protocols.md) | Gemini function tools, WebSocket/REST contracts, and ESP32 TCP commands |
| [Setup & Quickstart](docs/setup-and-quickstart.md) | Installing Python + Node/Vite, `.env` config, and hardware connection |
| [Demo Day Guide](docs/demo-guide.md) | 5-minute demo script (English + Nepali), safety checks, and fallback plan |
| [Implementation Roadmap](docs/roadmap.md) | Step-by-step v2 coding milestones |
| [Hardware Wiring Guide](docs/hardware/wiring-guide.md) | Verified pinouts for Dual-ESP32, BTS7960, I2S audio, and PCA9685 8-DOF arms |
| [Firmware Flashing Guide](docs/hardware/firmware-flashing.md) | Arduino IDE 2.x flashing steps and servo calibration |
| [Bill of Materials (BOM)](docs/hardware/bom.md) | Consolidated component reference |

---

## 👥 Team & Credits

**Originally developed at Takshashila Academy, Kathmandu, Nepal (NPR 75,000 funded student project).**

- **Team Leader:** Sushant (Surya) Bhandari
- **Original Members:** Neema Sherpa, Uttam Shrestha, Nishant Bhandari, Prithivi Rayamajhi, Subash Shrestha
- **Principal:** Mrs. Netra Neupane

---

## 📜 License

Released under the [MIT License](LICENSE).
