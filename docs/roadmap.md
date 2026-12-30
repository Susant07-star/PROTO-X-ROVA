# 🗺️ Implementation Roadmap (v2 Coding Plan)

With the repository cleaned, consolidated, and documented, this roadmap outlines the exact phases for coding **PROTO-X-ROVA v2** — starting **Software-First** so everything can be tested and demoed on a laptop before connecting the physical robot.

---

## Phase 1 — Core Backend & Hardware Abstraction Layer (Software-First)
**Location:** `software/backend/app/core/`, `software/backend/app/hardware/`, `software/backend/app/vision/`

- [ ] Typed `Settings` loader (`pydantic-settings`) reading `.env` with safe defaults.
- [ ] Centralized `RobotState` store (connection flags, temperatures, active drive command, 8-DOF arm joint angles, Gemini session state, event broadcaster).
- [ ] Safety validator (command whitelist, duration clamps, per-joint angle limits, gesture macro library).
- [ ] `SimulatedHardware` driver (virtual 4WD chassis timer + smooth 8-DOF arm joint interpolator).
- [ ] `ChassisTCPBridge` (Port `4000`: async TCP acceptor, `CMD:` queue worker, `TEMP:` / `BLOCKED:` parser, `16 kHz` PCM audio bridge).
- [ ] `ArmTCPBridge` (Port `4001`: async TCP acceptor, `LS:90\n` sender, `TEMP:` parser).
- [ ] `HybridHardwareRouter` (always updates simulator state; mirrors commands to live ESP32s automatically when connected; instant E-STOP).
- [ ] `VisionHub` (ingests frames from browser WebSocket, OpenCV local webcam, or Phone/ESP32-CAM MJPEG URL; serves `/video_feed` and latest JPEG for Gemini).
- [ ] `ReminderManager` (clean async JSON storage + due-reminder trigger).

---

## Phase 2 — Online Gemini Live Multimodal Brain
**Location:** `software/backend/app/gemini/`

- [ ] System prompt builder combining `software/config/robot_profile.txt`, current time, and robot capabilities.
- [ ] `GeminiLiveSession` using `google-genai` (`client.aio.live.connect(model=settings.gemini_live_model, config=...)`):
  - Native `AUDIO` response modality + `input_audio_transcription` & `output_audio_transcription`.
  - Audio input streaming (`16 kHz` PCM) + camera frame streaming (`image/jpeg` @ configurable FPS) + text input via `send_realtime_input`.
  - Audio output streaming (`24 kHz` PCM to browser; resampled `16 kHz` PCM to ESP32 speaker when `AUDIO_MODE=esp32`).
  - Immediate barge-in handling on `server_content.interrupted`.
  - Context window compression & automatic session resumption on `GoAway` / reconnect.
- [ ] Structured `NON_BLOCKING` function calling tools (`move_robot`, `turn_robot`, `stop_robot`, `set_arm_joint`, `perform_gesture`, `get_robot_status`, `manage_reminder`).

---

## Phase 3 — FastAPI Server & Demo-Ready Web Dashboard
**Location:** `software/backend/app/api/`, `software/frontend/`

- [ ] FastAPI server (`main.py`) with clean lifespan management (starts/stops TCP bridges, camera worker, reminder loop, and Gemini session cleanly).
- [ ] REST routes (`/api/status`, `/api/move`, `/api/arm`, `/api/gesture`, `/api/stop`, `/api/reminders`, `/video_feed`) + optional `ROVA_API_TOKEN` auth middleware.
- [ ] WebSocket endpoints: `/ws/live` (bidirectional audio/video/text/transcripts/tool events) and `/ws/telemetry` (real-time robot & simulator state).
- [ ] Modernized Web Dashboard (`software/frontend/`):
  - **Live AI Studio View:** Start/Stop Live Session, Push-to-Talk & Hands-Free VAD toggle, Webcam toggle, live audio waveform/level meter, live user & ROVA transcripts, and live Gemini Tool-Call activity feed.
  - **Interactive 2D Robot Visualizer:** Real-time animated top-down chassis drive indicator + dual-arm joint pose graphic synced to simulator/hardware state.
  - **Manual Control & Arms View:** Responsive D-pad + WASD/Arrow keys, 8-DOF arm sliders (`LS/LE/LW/LG`, `RS/RE/RW/RG`), one-click Gesture Macros (`Wave`, `Hands Up`, `Hands Down`, `Salute`, `Open/Close Grippers`), and persistent red **E-STOP** banner.

---

## Phase 4 — ESP32 Firmware Polish & Hardware Bring-Up
**Location:** `firmware/`

- [ ] Move hardcoded WiFi/IP strings into a gitignored `secrets.h` (with committed `secrets.example.h`) across `chassis_audio.ino`, `arm_controller.ino`, and `camera_webserver.ino`.
- [ ] Add connection watchdog safety in `chassis_audio.ino` (auto-stop motors if TCP heartbeat/connection drops) and optional IR obstacle sensor (`GPIO 35`) integration.
- [ ] Fix `camera_webserver.ino` default pixel format (`PIXFORMAT_JPEG` instead of `PIXFORMAT_RGB565` fallback) for fast MJPEG streaming.
- [ ] Verify end-to-end physical hardware tests: `motor_test.ino` → `arm_calibration.py` → live Gemini voice/vision demo on the physical robot!

---

## Phase 5 — Verification & Automated Tests
**Location:** `software/backend/tests/`

- [ ] Pytest unit tests for safety clamping, tool dispatch, simulator kinematics, and ESP32 TCP protocol encoding/decoding (using local loopback mock ESP32 clients).
- [ ] Smoke test script verifying dashboard boot, WebSocket handshake, and E-STOP latency.
