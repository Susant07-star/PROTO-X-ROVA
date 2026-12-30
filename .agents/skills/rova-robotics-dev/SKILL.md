---
name: rova-robotics-dev
description: Project-specific workflow, hardware safety invariants, ESP32 Arduino C++ (Core v3.x) firmware rules, and Gemini Live dual-audio/vision development guide for PROTO-X-ROVA v2. Always load when working on ROVA hardware bridges, ESP32 sketches, arm kinematics, safety clamps, or demo bring-up.
---

# PROTO-X-ROVA v2 — Robotics Engineering & Firmware Skill

Use this skill alongside `AGENTS.md`, `gemini-live-api-dev`, `fastapi`, `vercel-react-best-practices`, and `tailwind-design-system` whenever developing or debugging PROTO-X-ROVA.

---

## 1. Golden Safety Invariants (Never Violate)

1. **Software-First HAL:** All motion and arm actions must route through `software/backend/app/hardware/` and `software/backend/app/core/safety.py`. Everything must work cleanly in `simulation` and `hybrid` modes when no ESP32 is attached.
2. **Drive Command Whitelist & Clamps:**
   - Allowed commands: `F`, `B`, `L`, `R`, `S`, `X`.
   - Manual REST duration clamp: `0–10,000 ms` (`0` = hold until `S`).
   - AI tool duration clamp: `200–5,000 ms` (`200–2,500 ms` in Autonomous Mode).
3. **E-STOP Supremacy:** E-STOP must immediately cancel autonomous mode, drain queued drive commands, transmit `CMD:S\n` directly to ESP32 #1, and flush both browser and ESP32 speaker queues.
4. **8-DOF Arm Servo Limits (Exact Hardware Map):**
   - `LS` (PCA9685 Ch `0`, home `90°`, range `0–180°`)
   - `LE` (PCA9685 Ch `1`, home `0°`, range `0–180°`)
   - `RS` (PCA9685 Ch `2`, home `90°`, range `0–180°`)
   - `RE` (PCA9685 **Ch `9`**, home `180°`, range `0–180°` — mirrored!)
   - `LW` (PCA9685 Ch `4`, home `90°`, range `0–180°`)
   - `LG` (PCA9685 Ch `5`, home `45°`, **STRICT CLAMP `0–45°`**)
   - `RW` (PCA9685 Ch `6`, home `90°`, range `0–180°`)
   - `RG` (PCA9685 Ch `7`, home `45°`, **STRICT CLAMP `0–45°`**)
   - Exceeding `45°` on `LG` or `RG` stalls/damages the 3D-printed SG90 grippers!

---

## 2. ESP32 Arduino C++ (Espressif Core v3.x) Firmware Rules

1. **Arduino IDE Folder Convention:** Every `.ino` file in `firmware/` MUST live inside a folder with the exact same name:
   - `firmware/chassis_audio/chassis_audio.ino` (ESP32 #1 — TCP client to `:4000`)
   - `firmware/arm_controller/arm_controller.ino` (ESP32 #2 — TCP client to `:4001`)
   - `firmware/camera_webserver/camera_webserver.ino` (ESP32-CAM AI-Thinker)
   - `firmware/tests/motor_test/motor_test.ino` (Standalone BTS7960 smoke test)
2. **ESP32 Core v3.x LEDC PWM API:** Always use `ledcAttach(pin, freq, resolution_bits)` and `ledcWrite(pin, duty)` — never deprecated v2 `ledcSetup` / `ledcAttachPin`.
3. **Verified Hardware Pinouts (Zero Conflicts):**
   - **ESP32 #1 (`chassis_audio.ino`):**
     - BTS7960 Left: `L_PWM=GPIO 13`, `R_PWM=GPIO 12`
     - BTS7960 Right: `L_PWM=GPIO 14`, `R_PWM=GPIO 27`
     - I2S Shared Clocks: `BCLK/SCK=GPIO 26`, `WS/LRC=GPIO 22`
     - INMP441 Mic (`3.3V` ONLY, `L/R=GND`): `SD=GPIO 34`
     - MAX98357A Amp (`5V`, `SD` tied HIGH to `5V`): `DIN=GPIO 25`
     - Optional IR Obstacle Sensor: `OUT=GPIO 35`
   - **ESP32 #2 (`arm_controller.ino`):**
     - PCA9685 I2C: `SDA=GPIO 21`, `SCL=GPIO 22` (`50 Hz`, `SERVOMIN=150`, `SERVOMAX=500`)
     - Servos MUST remain un-homed ("limp") on boot to prevent mechanical collisions before the brain connects.
4. **I2S Mono-to-Stereo Rule:** Incoming TCP audio on `:4000` is raw `16 kHz` signed 16-bit LE mono PCM. Expand each 16-bit sample to both left and right 32-bit I2S channels (`((int32_t)sample) << 16`) so playback runs at normal speed rather than 2× chipmunk speed. Keep half-duplex hysteresis (`PAUSE_THRESHOLD >= 500 ms`) between speaker playback and mic capture.
5. **Credentials Hygiene:** Never commit real WiFi SSIDs, passwords, or private IPs inside `.ino` files; use placeholders or gitignored `secrets.h` with a committed `secrets.example.h`.

---

## 3. Gemini Live + Dual Audio Routing Checklist

- Pin `http_options={"api_version": "v1beta"}` on `genai.Client(...)` (`google-genai >= 3.7.0`).
- Support both **`gemini-4-live`** (Free tier Google AI Studio compatible) and **`gemini-live-1`** (Paid tier production default) via `GEMINI_LIVE_MODEL` in `.env` over `BidiGenerateContent` WebSockets.
- Default voice: `Fola` (configurable via `GEMINI_VOICE_NAME`).
- Always discard empty or `<= 4`-byte all-zero leading `24 kHz` PCM chunks before resampling `24 kHz → 16 kHz` for ESP32 #1.
- Always support runtime switching of:
  - `audio_input`: `browser` | `esp32`
  - `audio_output`: `browser` | `esp32` | `both`
  - `vision_enabled`: `true` (continuous ~1 FPS JPEG) | `false` (Voice-Only mode) + 1-frame `vision_snapshot`
  - `autonomous_mode`: `true` | `false` (bounded by `AUTONOMOUS_MAX_STEP_MS`)

---

## 4. Phased Delivery & Anti-Bloat Verification

Follow the **4 Medium Tested Phases** in `docs/roadmap.md` strictly:
- Build **one phase at a time** — do not overbloat or pre-scaffold future phases prematurely.
- Keep every module concise, typed, and single-responsibility.
- **Run the phase's full test gate before advancing:**
  1. Backend tests: `pytest software/backend/tests -v`
  2. Frontend check & build (Phase 3+): `cd software/frontend && npm run typecheck && npm run build`
  3. Live runtime smoke check on `:8080` (health/status, SPA load, E-STOP verification)
  4. Update `docs/roadmap.md` progress checkboxes and keep `docs/` / `.env.example` synchronized with code changes.
