# 🗺️ Implementation Roadmap — 4 Medium Tested Phases

To keep **PROTO-X-ROVA v2** clean, reliable, and free of AI code bloat, development is split into **4 medium-sized phases**.

### Engineering Rules for Every Phase (For Humans & AI Coding Agents)
1. **One phase at a time:** Implement only the files scoped to the active phase — never pre-generate unused abstractions or future-phase boilerplate.
2. **Anti-bloat discipline:** Keep every module small, typed, and single-responsibility. Delete dead code rather than commenting it out.
3. **Mandatory test gate:** Every phase MUST pass its automated tests and runtime verification checks **before** advancing to the next phase.
4. **Update tracker on completion:** Check off completed items and update the status table below when a phase passes its gate.

---

## 📊 Phase Progress Tracker

| Phase | Focus | Deliverable | Status |
|-------|-------|-------------|--------|
| **Phase 1** | Core Backend, Safety HAL, Simulator & Control API | Runnable FastAPI control backend + simulated 4WD/8-DOF robot + ESP32 TCP bridges (`:4000`, `:4001`) + VisionHub + Pytest suite | ⬜ Pending |
| **Phase 2** | Gemini Live Brain, Dual Audio Router, Vision & Autonomous Engine | Working online Gemini Live (`gemini-4-live` / `gemini-live-1`, `v1beta`), Dual Speaker Routing (`Phone/Robot/Both`), Voice-Only ↔ Live Vision toggle, Autonomous Mode, and `NON_BLOCKING` tools | ⬜ Pending |
| **Phase 3** | React + TypeScript + Tailwind Dashboard & 2D Simulator | Single-origin demo-ready Web Dashboard served by FastAPI (`:8080`) for Laptop & Phone (Voice/Vision studio, 2D Simulator, Touch D-pad, 8-DOF Sliders, Gestures, E-STOP) | ⬜ Pending |
| **Phase 4** | ESP32 Firmware Polish, Local HTTPS & Hardware Bring-Up | Clean `secrets.h` firmware config, chassis motor watchdog + IR obstacle stop, ESP32-CAM JPEG fix, HTTPS cert verification, and physical robot bring-up | ⬜ Pending |

---

## Phase 1 — Core Backend, Safety HAL, Simulator & Control API

**Goal:** Build a rock-solid, software-first FastAPI server (`:8080`) that manages robot state, enforces all hardware safety limits, runs the 4WD + 8-DOF simulator, accepts live ESP32 TCP connections (`:4000` & `:4001`), routes camera frames, and handles instant E-STOP — all verified by automated tests before touching Gemini or React.

### Scoped Files
- `software/backend/app/core/`
  - `config.py` — Typed `Settings` (`pydantic-settings`) loading `.env`
  - `safety.py` — Drive whitelist (`F/B/L/R/S/X`), manual/AI/autonomous duration clamps, 8-DOF angle clamps (`LG`/`RG` strictly `0–45°`), and named gesture macros
  - `state.py` — Centralized `RobotState` store + async pub/sub broadcaster for `/ws/telemetry`
  - `reminders.py` — Async JSON reminder manager + due-reminder watcher
- `software/backend/app/hardware/`
  - `base.py` — Minimal `HardwareBackend` protocol/interface
  - `simulator.py` — `SimulatedRobot` (timed drive state + smooth 8-DOF joint interpolation)
  - `esp32_chassis.py` — Async TCP server on `:4000` (`CMD:` queue worker, `TEMP:` / `BLOCKED:` parser, raw `16 kHz` PCM hooks)
  - `esp32_arms.py` — Async TCP server on `:4001` (`LS:90\n` sender, `ARMS_V2_READY` / `TEMP:` parser)
  - `router.py` — `HybridHardwareRouter` (`simulation` / `hardware` / `hybrid` auto-promotion + immediate queue-draining E-STOP)
- `software/backend/app/vision/`
  - `hub.py` — `VisionHub` (frame store for browser uploads, optional local webcam / MJPEG URL pull, `/video_feed` streamer)
- `software/backend/app/api/`
  - `deps.py` — Optional `ROVA_API_TOKEN` bearer/query guard + dependency wiring
  - `routes.py` — REST routes (`/api/health`, `/api/status`, `/api/move`, `/api/arm`, `/api/gesture`, `/api/stop`, `/api/reminders`, `/video_feed`) + `/ws/telemetry`
  - `main.py` — FastAPI app, async lifespan, and conditional `software/frontend/dist/` static mount
- `software/backend/tests/`
  - `test_safety.py`, `test_hardware_router.py`, `test_api.py`

### Mandatory Phase 1 Test Gate
- [ ] `pytest software/backend/tests -v` passes **100%**, proving:
  - Drive & servo safety clamps reject invalid commands and cap `LG`/`RG` at `45°` (and map `RE` to Ch `9`).
  - `SimulatedRobot` executes timed drives and joint moves cleanly.
  - Loopback mock TCP ESP32 clients on `:4000` and `:4001` receive `CMD:F:1000\n` / `LS:90\n` and report `TEMP:` / `BLOCKED:`.
  - E-STOP drains pending motor queue, resets autonomous flag, and immediately sends `CMD:S\n`.
  - REST endpoints, optional `ROVA_API_TOKEN` auth guard, and `/ws/telemetry` work end-to-end.
- [ ] Runtime smoke probe: Uvicorn boots cleanly and `GET /api/health` + `GET /api/status` return `200 OK`.

---

## Phase 2 — Gemini Live Brain, Dual Audio Router, Vision & Autonomous Engine

**Goal:** Connect Google's online **Gemini Live API** (`google-genai >= 3.7.0`, `api_version="v1beta"`, supporting both `gemini-4-live` Free tier and `gemini-live-1` Paid default) with Dual Audio Routing (`Phone/Laptop`, `Robot ESP32`, or `Both`), switchable Voice-Only ↔ Live Vision modes, Autonomous Mode, barge-in interruption, and `NON_BLOCKING` robot tools.

### Scoped Files
- `software/backend/app/gemini/`
  - `prompts.py` — System instruction builder (`software/config/robot_profile.txt` + time + bilingual English/Nepali persona + arm kinematics + Autonomous Mode guidelines)
  - `audio.py` — NumPy `24 kHz → 16 kHz` PCM resampler (discarding `<= 4`-byte leading zero chunks) + Dual Audio Router (`AUDIO_INPUT`: `browser|esp32`; `AUDIO_OUTPUT`: `browser|esp32|both`)
  - `tools.py` — All 7 `NON_BLOCKING` Gemini `FunctionDeclaration` schemas & async dispatcher (`move_robot`, `turn_robot`, `stop_robot`, `set_arm_joint`, `perform_gesture`, `get_robot_status`, `manage_reminder`)
  - `live_session.py` — `GeminiLiveManager` (`client.aio.live.connect(...)`, `send_realtime_input`, full `model_turn.parts` loop, input/output transcriptions, `interrupted` queue flush, Context Window Compression, Session Resumption, Voice-Only ↔ Live Vision gating, 1-frame Snapshot, and guarded Autonomous Mode loop)
- `software/backend/app/api/routes.py` — Wire `/ws/live` + `/api/audio-routing`, `/api/vision/toggle`, `/api/vision/snapshot`, `/api/autonomous`
- `software/backend/tests/`
  - `test_audio_router.py`, `test_gemini_tools.py`, `test_ws_live.py`

### Mandatory Phase 2 Test Gate
- [ ] `pytest software/backend/tests -v` passes **100%** (including all Phase 1 tests), proving:
  - `24 kHz → 16 kHz` resampler strips empty/leading `<= 4`-byte zero chunks and outputs valid 16-bit LE PCM.
  - Dual Audio Router fans out audio correctly for `browser`, `esp32`, and `both` modes, and aborts cleanly on interruption.
  - Every Gemini tool executes through `HybridHardwareRouter` with autonomous duration clamping (`<= AUTONOMOUS_MAX_STEP_MS`).
  - Mocked `GeminiLiveManager` handles multi-part events, `interrupted=True`, Voice-Only vs. Live Vision frame gating, and `/ws/live` binary + JSON framing.
- [ ] *(If `GEMINI_API_KEY` is present in `.env`)* Live connection handshake smoke test against `v1beta`.

---

## Phase 3 — React + TypeScript + Tailwind Control Dashboard & 2D Simulator

**Goal:** Replace the legacy static files in `software/frontend/` with a clean, responsive **React + TypeScript + Vite + Tailwind CSS** SPA served directly by FastAPI on `:8080`, delivering the complete laptop & phone demo experience (Voice/Vision studio, 2D Robot Simulator, Touch D-pad, 8-DOF Arm Sliders, Gestures, and persistent E-STOP).

### Scoped Files
- `software/frontend/` project config (`package.json`, `vite.config.ts` with `:5173 → :8080` proxy, `tsconfig.json`, `index.html`, `src/index.css`)
- `software/frontend/src/lib/`
  - `types.ts` — Exact TypeScript mirrors of `RobotState` and `/ws/live` events
  - `api.ts` — Typed REST client with optional `ROVA_API_TOKEN` header support
  - `audioEngine.ts` — Web Audio `16 kHz` Int16 PCM mic capture + `24 kHz` PCM playback queue with instant flush on `interrupted`
  - `webcam.ts` — `getUserMedia` JPEG frame encoder (`<= 640px`, ~1 FPS) + 1-tap snapshot
- `software/frontend/src/hooks/`
  - `useTelemetry.ts` — Auto-reconnecting `/ws/telemetry` hook
  - `useLiveSession.ts` — `/ws/live` audio/video/text/transcript/tool-call controller
- `software/frontend/src/components/`
  - `HeaderBar.tsx` — Connection badges (Sim/Hardware, ESP32 #1/#2, Temps, Gemini status) + persistent red **E-STOP**
  - `LiveStudioPanel.tsx` — Start/Stop Live Session, Voice-Only ↔ Live Vision toggle, 1-tap **Look Now**, Autonomous Mode toggle + goal input, Audio Input/Output selectors (`Phone/Laptop`, `Robot`, `Both`), Push-to-Talk/Hands-Free toggle, live transcripts, and tool-call feed
  - `RobotVisualizer2D.tsx` — Live animated SVG top-down 4WD chassis + 8-DOF dual-arm pose synced to `/ws/telemetry`
  - `DrivePad.tsx` — Mobile touch D-pad (hold-to-drive, release-to-stop) + desktop WASD/Arrow keys
  - `ArmControls.tsx` — 8-DOF sliders with `LG`/`RG` clamped `0–45°` + one-click gesture macros
  - `AuthModal.tsx` — Token prompt shown only when server requires `ROVA_API_TOKEN`
- `software/frontend/src/App.tsx` — Responsive layout (Phone bottom tabs + Desktop studio view)

### Mandatory Phase 3 Test Gate
- [ ] `npm run typecheck` passes with **0 TypeScript errors**.
- [ ] `npm run build` produces a clean `software/frontend/dist/` bundle with zero warnings/errors.
- [ ] `pytest software/backend/tests -v` remains **100% green** (including FastAPI serving `dist/index.html` on `GET /`).
- [ ] Live browser verification on `:8080`: confirm 0 console errors, E-STOP resets state immediately, D-pad/keyboard and 8-DOF sliders animate `RobotVisualizer2D` via `/ws/telemetry`, and audio routing / vision / autonomous toggles update backend state cleanly.

---

## Phase 4 — ESP32 Firmware Polish, Local HTTPS & Hardware Bring-Up

**Goal:** Harden the ESP32 Arduino C++ (Core v3.x) firmware for safe physical operation, verify local HTTPS + turnkey scripts end-to-end, and prepare the robot for hardware bring-up by your brothers.

### Scoped Files
- `firmware/chassis_audio/` — Extract WiFi/IP into gitignored `secrets.h` + committed `secrets.example.h`; add TCP disconnect motor auto-stop watchdog and optional IR obstacle sensor (`GPIO 35` → `BLOCKED:\n`)
- `firmware/arm_controller/` — Extract WiFi/IP into `secrets.h` + `secrets.example.h`; enforce gripper angle clamp (`<= 45°`) in firmware too
- `firmware/camera_webserver/` — Extract WiFi/IP into `secrets.h` + `secrets.example.h`; switch default pixel format to `PIXFORMAT_JPEG` for smooth MJPEG streaming
- `software/tools/arm_calibration.py` — Add safety warnings & `LG`/`RG <= 45°` clamp guardrail

### Mandatory Phase 4 Test Gate (Final Release Sign-Off)
- [ ] Pure-Python TLS test: `python software/tools/generate_cert.py` generates a valid SAN certificate/key and Uvicorn boots cleanly over `https://`.
- [ ] Full automated suite (`pytest software/backend/tests -v` + `npm run typecheck` + `npm run build`) passes **100%**.
- [ ] `scripts/setup.ps1` and `scripts/start.ps1` pass syntax & dry checks, and all firmware sketches stay compliant with Arduino IDE folder-name rules & ESP32 Core v3.x (`ledcAttach`).
- [ ] Hardware bring-up verification checklist ready for your brothers (`motor_test.ino` → `arm_calibration.py` → live hybrid test on 2.4 GHz hotspot).
