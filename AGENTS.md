# AGENTS.md — Developer & AI Coding Agent Guide for PROTO-X-ROVA v2

This file is the canonical engineering guide for **AI coding agents** and **human developers** working on **PROTO-X-ROVA (v2 — Online Gemini Edition)**. Read this before editing any code.

---

## 1. Project Mission & Context

- **What this is:** An AI-powered wheeled humanoid robot (4WD chassis + 8-DOF dual arms + audio + camera) originally built at Takshashila Academy, Kathmandu, Nepal, now being modernized into a clean, demo-ready **Online Gemini Live** robotics platform.
- **Core Philosophy:** **Software-First, Hardware-Ready.** Every feature (voice, vision, tool calling, driving, 8-DOF arm control, autonomous mode) MUST work on a standard laptop/phone without physical hardware connected (`simulation` / `hybrid` mode), and automatically drive the dual ESP32 boards over WiFi TCP as soon as hardware powers on.

---

## 2. Locked Tech Stack (Do Not Substitute Without Explicit User Approval)

| Layer | Technology | Location | Notes |
|-------|------------|----------|-------|
| **AI Brain (Voice + Vision + Tools)** | Google Gemini Live API (`gemini-live-1` Paid default, or `gemini-4-live` Free tier) via **`google-genai >= 3.7.0`** (`api_version="v1beta"`) | `software/backend/app/gemini/` | **NEVER** use deprecated `google-generativeai` or legacy `2.0`/`2.5`/`3.1`/`3.8` models |
| **Backend Server** | **Python 3.11+**, **FastAPI**, **Uvicorn**, **Asyncio**, **Pydantic v2** | `software/backend/` | Single async process handling REST, WebSockets, Gemini Live, and ESP32 TCP ports `4000`/`4001` |
| **Frontend Dashboard** | **React + TypeScript + Vite + Tailwind CSS** | `software/frontend/` | Dev: Vite (`:5173`) proxying to FastAPI (`:8080`). Prod/Demo: `npm run build` → served directly by FastAPI from `software/frontend/dist/` on `:8080` |
| **Hosting & Networking** | **Local Laptop/PC on 2.4 GHz WiFi/Hotspot** + optional local HTTPS (`certs/`) + optional remote HTTPS tunnel (Cloudflare Tunnel / Tailscale) | Root & `software/tools/` | Must remain local-LAN-first for low-latency ESP32 TCP sockets |
| **Edge Firmware** | **ESP32 Arduino C++ (Espressif Core v3.x)** | `firmware/` | `chassis_audio.ino` (`:4000`), `arm_controller.ino` (`:4001`), `camera_webserver.ino`, `tests/motor_test.ino` |
| **Mechanical CAD** | 3D-printable SG90 gripper (`.stl`, `.step`, `.f3d`) | `hardware/cad/servo-gripper/` | Do not delete or rename without updating `hardware/README.md` |

---

## 3. Repository Map & Module Boundaries

```text
PROTO-X-ROVA/
├── AGENTS.md                        # THIS FILE — rules & contracts for coding agents
├── .agents/skills/                  # Pre-bundled workspace skills (auto-loaded on git pull!)
├── .vscode/                         # Shared VS Code extensions & Python/pytest settings
├── scripts/                         # One-click setup & launch scripts (setup.ps1/sh, start.ps1/sh)
├── skills-lock.json                 # Reproducible upstream skills lockfile
├── README.md                        # Project overview & quickstart
├── .env.example                     # Canonical environment template (NEVER commit .env)
├── docs/                            # Authoritative design, protocol, networking & hardware docs
│   ├── architecture.md              # Full v2 architecture, audio routing, vision & autonomous modes
│   ├── api-and-protocols.md         # Gemini tools, REST/WS schemas, ESP32 TCP wire formats
│   ├── networking-and-remote-access.md # Single-origin serving, local HTTPS, remote tunnel guide
│   ├── setup-and-quickstart.md      # Local setup & hardware bring-up
│   ├── demo-guide.md                # Live presentation script & recovery plan
│   ├── roadmap.md                   # Phased implementation milestones
│   └── hardware/                    # wiring-guide.md, firmware-flashing.md, bom.md
├── firmware/                        # ESP32 sketches (folder name MUST match .ino filename!)
├── hardware/                        # 3D CAD assets
└── software/
    ├── requirements.txt             # Python dependencies
    ├── config/                      # robot_profile.txt, reminders.json.example
    ├── tools/                       # arm_calibration.py, cert generator, startup helpers
    ├── backend/
    │   ├── app/
    │   │   ├── core/                # Settings, RobotState store, safety clamps, profile loader, reminders
    │   │   ├── gemini/              # Gemini Live session manager, audio resampler, tool schemas & dispatcher
    │   │   ├── hardware/            # Base HAL interface, Simulator, ESP32 Chassis/Arm TCP bridges, HybridRouter
    │   │   ├── vision/              # Frame router (browser WS, local webcam, IP/ESP32-CAM MJPEG)
    │   │   └── api/                 # FastAPI app, lifespan, REST routes, /ws/live, /ws/telemetry, static SPA mount
    │   └── tests/                   # Pytest unit & integration tests
    └── frontend/                    # React + TypeScript + Vite + Tailwind CSS SPA
```

**Architecture Rules:**
- Keep modules small, typed, and single-responsibility. Never recreate a monolithic server file.
- Every hardware command MUST pass through `app/hardware/` (the Hardware Abstraction Layer) and `app/core/` safety validation—never send raw bytes straight to sockets from API routes or Gemini handlers.
- Keep all business state in `app/core/` (`RobotState`) and broadcast updates to `/ws/telemetry` cleanly.

---

## 4. Critical Technical Contracts (Non-Negotiable)

### A. Gemini Live API (`google-genai >= 3.7.0`, `v1beta`) Rules
1. **Models & API Version:**
   - Always pin `http_options={"api_version": "v1beta"}` on `genai.Client(...)` (SDK `>= 3.0` defaults to `v1`, which returns `404` for Live API).
   - Support **`gemini-live-1`** (Paid tier production default) and **`gemini-4-live`** (Free tier student testing) via `GEMINI_LIVE_MODEL` in `.env` over `BidiGenerateContent` (`client.aio.live.connect(...)`).
   - Default voice: `Fola` (configurable via `GEMINI_VOICE_NAME`).
2. **Audio formats:**
   - Input to Gemini: raw 16-bit signed little-endian mono PCM at **16,000 Hz** (`audio/pcm;rate=16000`).
   - Output from Gemini: raw 16-bit signed little-endian mono PCM at **24,000 Hz**.
   - Discard empty or `<= 4`-byte all-zero leading PCM chunks before resampling `24 kHz → 16 kHz` (NumPy) and chunking (`1024` bytes) to **ESP32 #1**.
3. **Dual Audio Routing:** Always support configurable audio input (`browser` | `esp32`) and configurable audio output (`browser` | `esp32` | `both`) switchable at runtime via `/ws/live` or REST.
4. **Streaming Inputs:** Always use `session.send_realtime_input(audio=..., video=..., text=...)`. **Never** pass a `media=` key.
5. **Vision Modes:**
   - Support toggling video frames **OFF** (Voice-Only Mode) and **ON** (Continuous Live Vision ~1 FPS JPEG `<= 640px`) dynamically during a live session, plus on-demand 1-frame snapshot.
   - Enable **Context Window Compression** and **Session Resumption** so continuous audio+video / Autonomous Mode runs cleanly past the uncompressed 2-minute video window and 10-minute connection limit.
   - For Autonomous Mode, optionally enable `ProactivityConfig(proactive_video=True)` when continuous video is active.
6. **Event Handling:**
   - Guard `if response.server_content:` and process **all** parts in `response.server_content.model_turn.parts` (never assume only `parts[0]`).
   - Enable both `input_audio_transcription` and `output_audio_transcription` (never read `response.text` on `AUDIO`-only sessions).
   - On `server_content.interrupted == True`, immediately flush both browser and ESP32 speaker queues!
   - Turn signals: on `gemini-live-1`, `turn_complete=True` marks full turn idle (`generation_complete=True` marks intermediate updates); on `gemini-4-live` with thinking enabled, track `server_content.interaction_status` (`"IN_PROGRESS"` vs `"IDLE"`).
7. **Tool Calling & Thinking:**
   - Declare all robot tools with `behavior="NON_BLOCKING"` so Gemini speaks naturally while moving or waving.
   - On `BidiGenerateContent`, `thinking_level` MUST be **UPPERCASE** (`"MINIMAL"`, `"LOW"`, `"MEDIUM"`, `"HIGH"` — lowercase fails with WS `1007`). Never use `thinking_budget`, `enable_affective_dialog`, or `proactive_audio=False`.
8. **Security:** `GEMINI_API_KEY` MUST stay server-side in `.env` and NEVER be bundled into or returned to the React frontend.

### B. Hardware Safety & ESP32 Protocol Rules
1. **Drive command whitelist:** Only `F`, `B`, `L`, `R`, `S`, `X`.
   - Manual REST duration clamp: `0–10,000 ms` (`0` = hold until `S`).
   - AI / Autonomous tool duration clamp: `200–5,000 ms` (autonomous step default max `2,500 ms`).
2. **E-STOP Supremacy:** E-STOP (`/api/stop` or `stop_robot`) MUST immediately:
   - Cancel active autonomous loop.
   - Drain/clear the motor command queue.
   - Send `CMD:S\n` immediately to ESP32 #1 (bypassing queue).
   - Flush active TTS audio queues.
3. **8-DOF Arm Joint Limits (Exact Match to `arm_controller.ino`):**
   - `LS` (Ch 0, home `90`), `LE` (Ch 1, home `0`), `LW` (Ch 4, home `90`), `LG` (Ch 5, home `45`, **CLAMP `0–45°`**)
   - `RS` (Ch 2, home `90`), `RE` (**Ch 9**, home `180`), `RW` (Ch 6, home `90`), `RG` (Ch 7, home `45`, **CLAMP `0–45°`**)
   - **Never exceed `45°` on `LG` or `RG`** — higher angles physically stall/damage the 3D-printed SG90 grippers!
4. **ESP32 TCP Wire Formats (Do Not Break Without Updating Firmware Together):**
   - Port `4000` (`chassis_audio.ino`): `CMD:<CHAR>\n` or `CMD:<CHAR>:<MS>\n`, raw `16 kHz` Int16 mono PCM audio, receives `TEMP:<float>\n` and `BLOCKED:\n`.
   - Port `4001` (`arm_controller.ino`): `<JOINT>:<ANGLE>\n` (e.g. `LS:90\n`), receives `ARMS_V2_READY\n` and `TEMP:<float>\n`.
5. **Arduino IDE Convention:** Every `.ino` file in `firmware/` MUST sit inside a folder with the exact same name as the `.ino` file.

---

## 5. Development & One-Click Commands

### Turnkey Setup & Launch (Recommended for Brothers / New Machines)
```powershell
# Windows PowerShell (creates .venv, installs Python + Node deps, builds React SPA, copies .env)
.\scripts\setup.ps1

# Start single-origin server (HTTP)
.\scripts\start.ps1

# Start with local HTTPS for phone mic/webcam on LAN (auto-generates certs/)
.\scripts\start.ps1 -Https
```

### Manual Backend Commands (from repository root)
```powershell
# Setup
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r software/requirements.txt

# Run backend (HTTP — localhost or LAN)
uvicorn app.api.main:app --app-dir software/backend --host 0.0.0.0 --port 8080 --reload

# Run backend (Optional Local HTTPS for phone mic/webcam on LAN)
uvicorn app.api.main:app --app-dir software/backend --host 0.0.0.0 --port 8080 --ssl-keyfile certs/key.pem --ssl-certfile certs/cert.pem

# Run backend tests
pytest software/backend/tests -v
```

### Frontend (`software/frontend/` — React + TypeScript + Vite + Tailwind CSS)
```powershell
cd software/frontend
npm install
npm run dev       # Dev server (:5173) with proxy to FastAPI (:8080)
npm run build     # Outputs production bundle to software/frontend/dist/ (served by FastAPI!)
npm run typecheck # TypeScript strict check
```

---

## 6. Phased Development & Anti-Bloat Discipline

Implementation follows the **4 Medium Tested Phases** defined in [`docs/roadmap.md`](docs/roadmap.md):
1. **Build one phase at a time:** Only create/modify files scoped to the active phase. Never dump speculative future-phase boilerplate or giant monolithic files.
2. **Keep modules lean:** Prefer small, typed, single-responsibility modules (~50–250 lines each) with zero dead code.
3. **Mandatory test gate per phase:** After completing a phase, you MUST run its full test gate (`pytest`, `npm run typecheck` / `npm run build`, and runtime smoke checks), fix every failure, and check off the phase in `docs/roadmap.md` **before** moving to the next phase.

---

## 7. Documentation & Git Hygiene

- Whenever you add/modify an endpoint, Gemini tool, `.env` variable, or ESP32 pin/protocol, update the matching doc in `docs/` (`api-and-protocols.md`, `architecture.md`, `wiring-guide.md`, or `.env.example`) in the same change.
- **Never commit:** `.env`, `.env.local`, `certs/`, `*.pem`, `*.key`, `firmware/**/secrets.h`, `node_modules/`, `software/frontend/dist/`, `reminders.json`, or large model weights.
- Before claiming any phase complete, run backend unit tests (`pytest`) and frontend typecheck/build (`npm run build`) and verify zero console/runtime errors.
