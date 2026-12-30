# 🔌 API & Wire Protocol Reference

This document defines the exact contracts between **Gemini Live**, the **ROVA Python Backend**, the **Web Dashboard**, and the **Dual-ESP32 Hardware**.

---

## 1. Gemini Live Tool Declarations (Function Calling)

All tools are registered with `behavior="NON_BLOCKING"` so ROVA can speak naturally while executing physical actions.

| Tool Name | Parameters | Safety Limits | Effect |
|-----------|------------|---------------|--------|
| `move_robot` | `direction: "forward" \| "backward" \| "left" \| "right" \| "stop"`, `duration_ms: int` | `duration_ms` clamped to `200–5000` (`0` for `stop`) | Queues chassis movement (`F`/`B`/`L`/`R`/`S`) |
| `turn_robot` | `direction: "left" \| "right"`, `degrees: int` | `degrees` clamped to `15–360` | Converts degrees to ms using `ROTATION_360_MS` (`3200 ms`) and turns |
| `stop_robot` | *(none)* | Immediate priority | Emergency stop: clears queue and sends `CMD:S` |
| `set_arm_joint` | `joint: "LS" \| "LE" \| "LW" \| "LG" \| "RS" \| "RE" \| "RW" \| "RG"`, `angle: int` | Clamped per joint table below | Smoothly moves a single servo joint |
| `perform_gesture` | `gesture: "wave" \| "hands_up" \| "hands_down" \| "open_grippers" \| "close_grippers" \| "salute" \| "handshake"` | Preset safe sequences | Executes a multi-joint arm macro |
| `get_robot_status` | *(none)* | Read-only | Returns live mode, ESP32 connections, temperatures, and current arm angles |
| `manage_reminder` | `action: "add" \| "list" \| "dismiss"`, `time_24h?: str`, `message?: str`, `reminder_id?: str` | Valid `HH:MM` format | Manages scheduled reminders stored in `reminders.json` |

### Dual-Arm Joint Reference & Safe Limits

| Joint Code | Meaning | PCA9685 Channel | Default (Home) | Safe Software Range | Physical Orientation Notes |
|------------|---------|-----------------|----------------|---------------------|----------------------------|
| `LS` | Left Shoulder | `0` | `90°` | `0° – 180°` | `90°` neutral side, `0°` raised/forward |
| `LE` | Left Elbow | `1` | `0°` | `0° – 180°` | `0°` straight/extended, `90°` bent |
| `LW` | Left Wrist | `4` | `90°` | `0° – 180°` | `90°` neutral rotation |
| `LG` | Left Gripper | `5` | `45°` | `0° – 45°` | `0°` closed tight, `40–45°` open (do not exceed!) |
| `RS` | Right Shoulder | `2` | `90°` | `0° – 180°` | `90°` neutral side, `180°` raised/forward (mirrored) |
| `RE` | Right Elbow | **`9`** | `180°` | `0° – 180°` | `180°` straight/extended (mirrored vs. `LE`) |
| `RW` | Right Wrist | `6` | `90°` | `0° – 180°` | `90°` neutral rotation |
| `RG` | Right Gripper | `7` | `45°` | `0° – 45°` | `0°` closed tight, `40–45°` open (do not exceed!) |

---

## 2. Web Backend HTTP & WebSocket API (Port `8080`)

### REST Endpoints

| Method | Path | Request Body | Description |
|--------|------|--------------|-------------|
| `GET` | `/` | — | Serves the Web Control Dashboard (`software/frontend/index.html`) |
| `GET` | `/api/status` | — | Returns full `RobotState` JSON (mode, ESP32 status, temps, drive state, all 8 arm angles, Gemini session state) |
| `POST` | `/api/move` | `{"cmd": "F"\|"B"\|"L"\|"R"\|"S", "duration": 0}` | Manual D-pad / keyboard drive control (`duration=0` means continuous until `S`) |
| `POST` | `/api/arm` | `{"joint": "LS", "angle": 90}` | Sets a single servo angle |
| `POST` | `/api/gesture` | `{"gesture": "wave"}` | Triggers a named multi-joint arm macro |
| `POST` | `/api/stop` | `{}` | Global **E-STOP**: halts motors, clears queues, and interrupts Gemini audio playback |
| `GET` | `/api/reminders` | — | Lists active reminders |
| `POST` | `/api/reminders/dismiss` | `{"id": "..."}` | Dismisses a reminder |
| `GET` | `/video_feed` | — | Live MJPEG stream (`multipart/x-mixed-replace; boundary=frame`) |

### WebSocket Endpoints

#### `WS /ws/live` — Real-Time Gemini Voice, Vision & Text Channel
- **Client → Server (Binary):** Raw 16-bit little-endian mono PCM audio frames at `16 kHz` (from browser mic).
- **Client → Server (JSON Text):**
  - `{"type": "session_start", "vision_enabled": true}` — Starts/resumes Gemini Live session.
  - `{"type": "session_stop"}` — Ends live session cleanly.
  - `{"type": "text", "text": "Hello ROVA!"}` — Sends typed text turn into the active Gemini session.
  - `{"type": "video_frame", "jpeg_b64": "..."}` — Sends a browser webcam JPEG frame into `VisionHub` and Gemini.
  - `{"type": "audio_end"}` — Signals manual push-to-talk release (`audio_stream_end=True`).
  - `{"type": "interrupt"}` — Interrupts active audio playback.
- **Server → Client (Binary):** Raw 16-bit little-endian mono PCM audio chunks at `24 kHz` from Gemini.
- **Server → Client (JSON Text):**
  - `{"type": "transcript", "role": "user"|"model", "text": "...", "final": true|false}`
  - `{"type": "tool_call", "name": "perform_gesture", "args": {"gesture": "wave"}, "status": "executed"}`
  - `{"type": "interrupted"}` — Instructs browser audio player to flush playback buffer immediately.
  - `{"type": "error", "message": "..."}`

#### `WS /ws/telemetry` — Live Robot State Stream
- Pushes JSON state snapshots (~5–10 Hz or on state change) to update connection badges, temperatures, drive indicator, and the 2D arm visualizer without HTTP polling lag.

---

## 3. ESP32 Hardware TCP Wire Protocols

The Python backend acts as the **TCP Server**; both ESP32 boards connect as **TCP Clients** over WiFi.

### A. Chassis & Audio Controller — TCP Port `4000` (`firmware/chassis_audio/chassis_audio.ino`)

#### Server → ESP32 #1
1. **Motor Commands (ASCII):**
   - Continuous movement: `CMD:F\n`, `CMD:B\n`, `CMD:L\n`, `CMD:R\n`, `CMD:S\n` (or `CMD:X\n`)
   - Timed movement (auto-stops on ESP32): `CMD:F:1000\n`, `CMD:L:800\n` (duration in milliseconds)
2. **Speaker Audio (Binary):**
   - Raw 16-bit signed little-endian mono PCM at **`16,000 Hz`**, sent in `1024`-byte chunks.
   - ESP32 expands mono 16-bit samples into 32-bit stereo I2S frames for the MAX98357A amplifier.

> [!NOTE]
> In the current v1 sketch, commands and audio share the same TCP stream (`chassis_audio.ino` scans incoming buffers for `CMD:` and zeroes them out before I2S playback). In Phase 4 of our [roadmap](roadmap.md), we plan to optionally upgrade this to clean length-prefixed framing (`[MAGIC][TYPE][LEN][PAYLOAD]`) so audio bytes can never collide with motor commands.

#### ESP32 #1 → Server
1. **Microphone Audio (Binary):** Raw `16 kHz` 16-bit signed little-endian mono PCM (captured half-duplex when speaker is idle for `> 500 ms`).
2. **Telemetry (ASCII):** `TEMP:42.50\n` sent every 5 seconds (internal ESP32 temperature sensor).
3. **Obstacle Event (Optional/Planned):** `BLOCKED:\n` when IR sensor on GPIO 35 triggers.

---

### B. 8-DOF Arm Controller — TCP Port `4001` (`firmware/arm_controller/arm_controller.ino`)

#### Server → ESP32 #2
- Single-line ASCII servo targets terminated by `\n`:
  ```text
  LS:90
  LE:0
  RS:180
  RE:150
  LG:40
  RG:0
  ```
- ESP32 interpolates smoothly toward each target (`10 ms/deg` shoulders/wrists/grippers, `15 ms/deg` elbows) in a non-blocking loop.

#### ESP32 #2 → Server
- On connect: `ARMS_V2_READY\n`
- Every 5 seconds: `TEMP:<celsius>\n`
