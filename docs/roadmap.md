# 🗺️ Implementation Roadmap (v2 Coding Plan)

With the repository structure, `AGENTS.md` contracts, and full documentation locked in, this roadmap defines the exact coding phases for **PROTO-X-ROVA v2** (**FastAPI + Gemini Live + React/TypeScript/Vite/Tailwind + Dual ESP32**).

---

## Phase 1 — Core Backend, VisionHub & Hardware Abstraction Layer (Software-First)
**Target:** `software/backend/app/core/`, `app/hardware/`, `app/vision/`

- [ ] `core/config.py` — Typed `Settings` (`pydantic-settings`) loading `.env` (Gemini config, `ROVA_MODE`, `AUDIO_INPUT`, `AUDIO_OUTPUT`, `VISION_ENABLED_DEFAULT`, `AUTONOMOUS_MAX_STEP_MS`, TLS certs, API token, TCP ports).
- [ ] `core/safety.py` — Drive command whitelist (`F/B/L/R/S/X`), manual vs. AI/autonomous duration clamps, exact 8-DOF joint angle clamps (`LG`/`RG` strictly `0–45°`), and named gesture macro sequences.
- [ ] `core/state.py` — Centralized `RobotState` store with async pub/sub event bus feeding `/ws/telemetry`.
- [ ] `core/reminders.py` — Async JSON reminder store + background due-reminder watcher.
- [ ] `hardware/simulator.py` — Virtual 4WD drive state timer + smooth 8-DOF joint angle interpolator (`SimulatedRobot`).
- [ ] `hardware/esp32_chassis.py` — Async TCP server on Port `4000` (command queue worker, `CMD:` sender, `TEMP:` & `BLOCKED:` parser, `16 kHz` PCM mic receiver & chunked speaker sender with instant cancel token).
- [ ] `hardware/esp32_arms.py` — Async TCP server on Port `4001` (`LS:90\n` sender, `ARMS_V2_READY` & `TEMP:` parser).
- [ ] `hardware/router.py` — `HybridHardwareRouter` combining `SimulatedRobot` + live ESP32 bridges + supreme **E-STOP** (drains queues, halts autonomous mode, sends `CMD:S`).
- [ ] `vision/hub.py` — `VisionHub` ingesting JPEG frames from browser WebSocket, OpenCV local webcam, or Phone/ESP32-CAM MJPEG stream; serves `/video_feed` and latest throttled JPEG frame to Gemini.

---

## Phase 2 — Online Gemini Live Multimodal Brain & Dual Audio Router
**Target:** `software/backend/app/gemini/`

- [ ] `gemini/prompts.py` — System prompt builder loading `software/config/robot_profile.txt`, current time, physical joint guide, bilingual English/Nepali persona, and Autonomous Mode instructions.
- [ ] `gemini/audio.py` — Fast NumPy PCM resampler (`24 kHz → 16 kHz` for ESP32 MAX98357A speaker) + digital gain/clamping + Dual Audio Router (`AUDIO_INPUT`: `browser|esp32`, `AUDIO_OUTPUT`: `browser|esp32|both`).
- [ ] `gemini/tools.py` — `NON_BLOCKING` Gemini `FunctionDeclaration` schemas and async dispatcher (`move_robot`, `turn_robot`, `stop_robot`, `set_arm_joint`, `perform_gesture`, `get_robot_status`, `manage_reminder`).
- [ ] `gemini/live_session.py` — `GeminiLiveManager` using `google-genai` (`client.aio.live.connect(...)`):
  - Native `AUDIO` response modality + `input_audio_transcription` & `output_audio_transcription`.
  - Dynamic **Voice-Only ↔ Continuous Live Vision** toggle + 1-frame **Snapshot** + **Autonomous Mode** loop.
  - Context Window Compression + Session Resumption (`GoAway` reconnect).
  - Full multi-part event parsing + instant barge-in queue flush on `server_content.interrupted`.

---

## Phase 3 — FastAPI Gateway, TLS Helper & React + TypeScript Dashboard
**Target:** `software/backend/app/api/`, `software/tools/generate_cert.py`, `software/frontend/`

- [ ] `api/main.py` — FastAPI app with async lifespan (boots TCP bridges, camera worker, reminder checker), optional `ROVA_API_TOKEN` auth guard, REST routes, `/video_feed`, `/ws/live`, `/ws/telemetry`, and single-origin static serving of `software/frontend/dist/`.
- [ ] `software/tools/generate_cert.py` — 1-command self-signed TLS certificate generator (`certs/cert.pem`, `certs/key.pem`) for optional local HTTPS (`https://<LAPTOP_IP>:8080`).
- [ ] **React + TypeScript + Vite + Tailwind CSS SPA (`software/frontend/`):**
  - Vite dev proxy (`:5173 → :8080`) + clean production build (`dist/`).
  - **Web Audio Engine:** AudioWorklet/ScriptProcessor `16 kHz` Int16 PCM mic capture + smooth `24 kHz` PCM playback queue with instant interruption flush.
  - **Webcam Streamer:** `getUserMedia` JPEG encoder (`<= 640px`, ~1 FPS) with live ON/OFF toggle and 1-tap **Look Now** snapshot.
  - **Live AI Studio Panel:** Start/Stop session, Voice-Only vs. Live Vision switch, Autonomous Mode panel with goal prompt, Audio Input/Output routing toggles (`Phone/Laptop` / `Robot` / `Both`), Push-to-Talk & Hands-Free switch, live transcripts, and Gemini tool-call feed.
  - **2D Robot Simulator Component:** Live animated top-down 4WD chassis + dual 8-DOF arm joint SVG synced via `/ws/telemetry`.
  - **Mobile-First Phone Controller View:** Touch D-pad (hold-to-move, release-to-stop) + desktop WASD/Arrow keys, 8-DOF arm sliders with safe clamps, 1-tap gesture macros, live telemetry badges, optional API token unlock modal, and persistent red **E-STOP** button.

---

## Phase 4 — Automated Tests & Software-First Demo Sign-Off
**Target:** `software/backend/tests/`

- [ ] Pytest suite covering: safety clamping (`LG`/`RG <= 45°`, drive durations), `SimulatedRobot`, mock loopback ESP32 TCP clients (`:4000` & `:4001`), dual-audio resampling (`24 kHz → 16 kHz`), E-STOP queue draining, and FastAPI REST/WebSocket contracts.
- [ ] Frontend `npm run typecheck` + `npm run build` verification and live browser smoke test served directly by FastAPI on `:8080`.

---

## Phase 5 — ESP32 Firmware Polish & Physical Hardware Bring-Up
**Target:** `firmware/`

- [ ] Extract WiFi/IP credentials into gitignored `secrets.h` (with committed `secrets.example.h`) for `chassis_audio`, `arm_controller`, and `camera_webserver`.
- [ ] Add connection-drop motor auto-stop watchdog and optional IR obstacle sensor (`GPIO 35`) `BLOCKED:` reporting in `chassis_audio.ino`.
- [ ] Switch `camera_webserver.ino` default format to `PIXFORMAT_JPEG` for fast MJPEG streaming.
- [ ] Bring up on physical robot: `motor_test.ino` → `arm_calibration.py` → live Gemini voice/vision/autonomous test on hardware!
