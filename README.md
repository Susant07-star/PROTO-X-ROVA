<div align="center">
  <img src="docs/assets/hero-banner.png" alt="PROTO-X-ROVA AI Humanoid Robot Banner" width="100%" />

  # 🤖 PROTO-X-ROVA (v2 — Online Gemini Edition)

  **Real-Time Multimodal AI Humanoid Assistant • Gemini Live Voice & Vision • Dual-ESP32 Robotics**

  [![Python](https://img.shields.io/badge/Python-3.11+-3776AB.svg)](https://www.python.org/)
  [![Gemini Live](https://img.shields.io/badge/AI-Gemini%20Live%20API-4285F4.svg)](https://ai.google.dev/)
  [![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
  [![ESP32](https://img.shields.io/badge/Firmware-ESP32%20C++-E7352C.svg)](https://www.espressif.com/)
  [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
</div>

---

## 🌟 Overview

**ROVA** (*Robotic Omni-Vehicle Assistant*) — part of **Project PROTO-X** — is an open-source, AI-powered wheeled humanoid assistant originally built by students at **Takshashila Academy, Kathmandu, Nepal** (funded with an NPR 75,000 college grant).

In **v2**, ROVA transitions from a fragmented offline stack (Faster-Whisper + Ollama + pyttsx3 + YOLOv8) to a clean, demo-ready **Online Gemini Live Multimodal** architecture:

- **One Unified AI Brain (`google-genai` + Gemini Live API):** Native bidirectional voice conversation, real-time camera vision, multilingual understanding (including English & Nepali), instant barge-in interruption, and structured function calling.
- **Software-First, Hardware-Ready:** Develop, test, and run full interactive demos on any laptop using your browser microphone, speaker, and webcam with a live simulated robot visualizer — then connect the physical dual-ESP32 robot over WiFi with zero code changes.
- **Clean Modular Codebase:** Clear separation between `software/`, `firmware/`, `hardware/`, and `docs/`.

<div align="center">
  <img src="docs/assets/rova-prototype.jpeg" alt="PROTO-X-ROVA Physical Prototype Overview" width="82%" />
  <p><i>The physical PROTO-X-ROVA prototype built at Takshashila Academy</i></p>
</div>

---

## ✨ Key Capabilities

| Capability | How ROVA v2 Works |
|------------|-------------------|
| **🗣️ Live Voice Interaction** | Real-time speech-to-speech via Gemini Live API (`16 kHz` PCM in, `24 kHz` PCM out) with natural barge-in interruption and automatic language switching (English, Nepali, and 70+ languages). |
| **👁️ Multimodal Vision** | Streams live JPEG frames from a laptop webcam, phone IP camera, or ESP32-CAM directly into Gemini so ROVA can see objects, read text, identify people, and respond visually. |
| **🦾 Structured Robot Control** | Gemini invokes typed tool calls (`move_robot`, `turn_robot`, `control_arm`, `perform_gesture`, `get_robot_status`) instead of fragile text-tag regex parsing. |
| **🧪 Software-First Simulator** | Built-in Hardware Abstraction Layer (`hybrid` / `simulation` / `hardware` modes) lets you test every movement, arm joint, and demo scenario before plugging in motors or servos. |
| **🌐 Modern Control Dashboard** | Live camera feed, D-pad & keyboard driving, 8-DOF dual-arm joint sliders + presets, real-time voice/chat transcript, live telemetry, and emergency E-STOP. |
| **⚡ Dual-ESP32 Edge Hardware** | Dedicated ESP32 #1 for 4WD BTS7960 chassis + I2S audio (Port `4000`) and ESP32 #2 for PCA9685 8-servo arms (Port `4001`), plus optional ESP32-CAM. |

---

## 🏗️ High-Level Architecture

```mermaid
graph TB
    subgraph Browser["Web Dashboard (Laptop / Phone / Tablet)"]
        UI[Control UI + Live Arm/Drive Visualizer]
        BMic[Mic / Speaker / Webcam]
    end

    subgraph Backend["ROVA Python Backend (FastAPI + Asyncio)"]
        API[REST & WebSocket Gateway :8080]
        Brain[Gemini Live Session Manager]
        Tools[Robot Tool Dispatcher]
        HAL[Hardware Abstraction Layer\nSimulation ↔ Live ESP32]
    end

    subgraph Cloud["Google Gemini Cloud"]
        GLive[Gemini Live API\ngemini-3.8-live\nAudio + Vision + Tools]
    end

    subgraph Hardware["Physical Robot (Optional / Plug-and-Play)"]
        ESP1[ESP32 #1: Chassis + I2S Audio\nTCP :4000]
        ESP2[ESP32 #2: PCA9685 8-DOF Arms\nTCP :4001]
        CAM[Phone IP Cam / ESP32-CAM\nMJPEG Stream]
    end

    UI <-->|REST + WebSocket| API
    BMic <-->|PCM Audio + JPEG Frames| API
    API <--> Brain
    Brain <-->|WebSocket Bidirectional Stream| GLive
    Brain --> Tools --> HAL
    HAL <-->|TCP :4000| ESP1
    HAL <-->|TCP :4001| ESP2
    CAM -->|MJPEG| API
```

---

## 📁 Repository Structure

```text
PROTO-X-ROVA/
├── README.md                        # Project overview & quickstart
├── LICENSE                          # MIT License
├── .env.example                     # Unified environment configuration template
├── .gitignore                       # Unified gitignore (Python, Arduino, secrets, weights)
│
├── docs/                            # Complete project documentation
│   ├── README.md                    # Documentation hub & reading order
│   ├── architecture.md              # v2 Gemini Live + Software-First HAL architecture
│   ├── api-and-protocols.md         # Gemini tools, Web API, and ESP32 TCP protocols
│   ├── setup-and-quickstart.md      # Software demo setup + hardware connection steps
│   ├── demo-guide.md                # Live demo scripts, tips, and fallback checklist
│   ├── roadmap.md                   # Coding milestones (Phase 1 Software -> Phase 2 Hardware)
│   ├── hardware/
│   │   ├── wiring-guide.md          # Corrected dual-ESP32 wiring guide (BTS7960, I2S, PCA9685)
│   │   ├── firmware-flashing.md     # Arduino IDE setup, flashing, and arm calibration
│   │   └── bom.md                   # Consolidated Bill of Materials
│   └── assets/                      # Banner and real robot prototype imagery
│
├── software/                        # Main Python backend, web dashboard, configs, tools
│   ├── requirements.txt             # Clean v2 Python dependencies
│   ├── backend/                     # Modular FastAPI + Gemini Live + HAL backend
│   ├── frontend/                    # Web Control Dashboard (HTML/CSS/JS)
│   ├── config/                      # Robot identity profile & reminder examples
│   └── tools/                       # Standalone utilities (e.g., arm_calibration.py)
│
├── firmware/                        # ESP32 Arduino C++ sketches (Arduino IDE ready)
│   ├── README.md                    # Firmware board settings & pin summary
│   ├── chassis_audio/               # ESP32 #1: 4WD BTS7960 motors + INMP441/MAX98357A I2S
│   ├── arm_controller/              # ESP32 #2: PCA9685 8-servo smooth arm controller
│   ├── camera_webserver/            # Optional ESP32-CAM MJPEG server
│   └── tests/motor_test/            # Standalone BTS7960 hardware smoke test
│
└── hardware/                        # Mechanical design files
    └── cad/servo-gripper/           # 3D-printable SG90 gripper (.stl, .step, .f3d)
```

---

## 🚀 Quick Start

> **Current Stage:** The repository structure and v2 documentation are now organized and ready for the v2 Gemini software implementation. See [docs/roadmap.md](docs/roadmap.md) for the coding plan.

1. **Create a Python virtual environment** (Python 3.11+):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r software/requirements.txt
   ```
2. **Configure environment variables:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Add your `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) inside `.env`.
3. **Follow the full setup & hardware guides:**
   - Start here: [docs/README.md](docs/README.md)
   - Software-first setup & hardware transition: [docs/setup-and-quickstart.md](docs/setup-and-quickstart.md)
   - Hardware wiring & flashing: [docs/hardware/wiring-guide.md](docs/hardware/wiring-guide.md) and [docs/hardware/firmware-flashing.md](docs/hardware/firmware-flashing.md)

---

## 📚 Documentation Index

| Document | Purpose |
|----------|---------|
| [Documentation Hub](docs/README.md) | Recommended reading order for developers and demo operators |
| [System Architecture](docs/architecture.md) | Gemini Live API integration, audio/vision pipeline, and HAL design |
| [API & Protocols](docs/api-and-protocols.md) | Gemini function tools, WebSocket/REST endpoints, and ESP32 TCP commands |
| [Setup & Quickstart](docs/setup-and-quickstart.md) | Running software-only demos and connecting physical hardware |
| [Demo Day Guide](docs/demo-guide.md) | Presentation flow, live voice/vision prompts, and safety checklist |
| [Implementation Roadmap](docs/roadmap.md) | Step-by-step v2 coding milestones |
| [Hardware Wiring Guide](docs/hardware/wiring-guide.md) | Verified pinouts for Dual-ESP32, BTS7960, I2S audio, and PCA9685 arms |
| [Firmware Flashing Guide](docs/hardware/firmware-flashing.md) | Arduino IDE configuration, uploading sketches, and servo calibration |
| [Bill of Materials (BOM)](docs/hardware/bom.md) | Full mechanical & electronic component reference |

---

## 👥 Team & Credits

**Originally developed at Takshashila Academy, Kathmandu, Nepal (NPR 75,000 funded student project).**

- **Team Leader:** Sushant (Surya) Bhandari
- **Original Members:** Neema Sherpa, Uttam Shrestha, Nishant Bhandari, Prithivi Rayamajhi, Subash Shrestha
- **Principal:** Mrs. Netra Neupane

---

## 📜 License

Released under the [MIT License](LICENSE).
