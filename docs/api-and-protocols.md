# 🔌 API & Wire Protocol Reference

Canonical contract between **Gemini Live**, the **FastAPI Backend**, the **React + TypeScript Web Dashboard**, and the **Dual-ESP32 Hardware**. Future coding agents must keep backend Pydantic models and frontend TypeScript types strictly aligned with this specification.

---

## 1. Gemini Live Tool Declarations (`NON_BLOCKING`)

All robot tools are registered with `behavior="NON_BLOCKING"` so Gemini can speak naturally while executing physical actions.

| Tool Name | Parameters (JSON Schema) | Safety Clamps | Effect |
|-----------|--------------------------|---------------|--------|
| `move_robot` | `direction: "forward" \| "backward" \| "left" \| "right" \| "stop"`, `duration_ms: integer` | `duration_ms` clamped to `200–5000` (`200–2500` in Autonomous Mode; `0` for `stop`) | Queues chassis drive command (`F`/`B`/`L`/`R`/`S`) |
| `turn_robot` | `direction: "left" \| "right"`, `degrees: integer` | `degrees` clamped to `15–360` | Converts degrees to ms via `ROTATION_360_MS` (`3200 ms`) and turns |
| `stop_robot` | *(none)* | Immediate priority | Emergency stop: clears queue, cancels autonomous loop, sends `CMD:S` |
| `set_arm_joint` | `joint: "LS" \| "LE" \| "LW" \| "LG" \| "RS" \| "RE" \| "RW" \| "RG"`, `angle: integer` | Clamped per joint table below | Smoothly moves a single servo joint |
| `perform_gesture` | `gesture: "wave" \| "hands_up" \| "hands_down" \| "open_grippers" \| "close_grippers" \| "salute" \| "handshake"` | Preset safe sequences | Executes a coordinated multi-joint arm macro |
| `get_robot_status` | *(none)* | Read-only | Returns live mode, ESP32 connections, temps, audio routing, vision/autonomous state, and current arm angles |
| `manage_reminder` | `action: "add" \| "list" \| "dismiss"`, `time_24h?: string`, `message?: string`, `reminder_id?: string` | Valid `HH:MM` format | Manages scheduled reminders stored in `reminders.json` |

### 8-DOF Dual-Arm Joint Reference & Safe Limits

| Joint Code | Meaning | PCA9685 Channel | Default (Home) | Safe Software Range | Physical Orientation Notes |
|------------|---------|-----------------|----------------|---------------------|----------------------------|
| `LS` | Left Shoulder | `0` | `90°` | `0° – 180°` | `90°` neutral side, `0°` raised/forward |
| `LE` | Left Elbow | `1` | `0°` | `0° – 180°` | `0°` straight/extended, `90°` bent |
| `LW` | Left Wrist | `4` | `90°` | `0° – 180°` | `90°` neutral rotation |
| `LG` | Left Gripper | `5` | `45°` | **`0° – 45°`** | `0°` closed tight, `40–45°` open (**NEVER exceed 45°!**) |
| `RS` | Right Shoulder | `2` | `90°` | `0° – 180°` | `90°` neutral side, `180°` raised/forward (mirrored) |
| `RE` | Right Elbow | **`9`** ⚠️ | `180°` | `0° – 180°` | `180°` straight/extended (mirrored vs. `LE`) |
| `RW` | Right Wrist | `6` | `90°` | `0° – 180°` | `90°` neutral rotation |
| `RG` | Right Gripper | `7` | `45°` | **`0° – 45°`** | `0°` closed tight, `40–45°` open (**NEVER exceed 45°!**) |

---

## 2. FastAPI REST Endpoints (Port `8080`)

If `ROVA_API_TOKEN` is set in `.env`, every `/api/*` request must include `Authorization: Bearer <token>` (and WebSockets pass `?token=<token>`).

| Method | Path | Request Body | Description |
|--------|------|--------------|-------------|
| `GET` | `/` | — | Serves built React SPA (`software/frontend/dist/index.html`) |
| `GET` | `/api/health` | — | Lightweight health check (`{"status": "ok", "auth_required": bool}`) |
| `GET` | `/api/status` | — | Full `RobotState` snapshot (see schema below) |
| `POST` | `/api/move` | `{"cmd": "F"\|"B"\|"L"\|"R"\|"S", "duration": 0}` | Manual D-pad / keyboard drive (`0` = hold until `S`; clamped `0–10000 ms`) |
| `POST` | `/api/arm` | `{"joint": "LS", "angle": 90}` | Sets a single servo joint target |
| `POST` | `/api/gesture` | `{"gesture": "wave"}` | Triggers a named multi-joint gesture macro |
| `POST` | `/api/stop` | `{}` | Global **E-STOP**: halts motors, clears queue, disables autonomous mode, interrupts Gemini audio |
| `POST` | `/api/audio-routing` | `{"input": "browser"\|"esp32", "output": "browser"\|"esp32"\|"both"}` | Switches mic input and speaker output (`Phone/Laptop`, `Robot`, or `Both`) live |
| `POST` | `/api/vision/toggle` | `{"enabled": true\|false}` | Switches between Continuous Live Vision and Voice-Only mode live |
| `POST` | `/api/vision/snapshot` | `{}` | Sends a single JPEG frame to Gemini on demand (even when continuous vision is OFF) |
| `POST` | `/api/autonomous` | `{"enabled": true\|false, "goal"?: "string"}` | Starts or stops True Autonomous Mode (forces continuous audio + vision when ON) |
| `GET` | `/api/reminders` | — | Lists active reminders |
| `POST` | `/api/reminders/dismiss` | `{"id": "..."}` | Dismisses a reminder |
| `GET` | `/video_feed` | — | Live MJPEG stream (`multipart/x-mixed-replace; boundary=frame`) |

### `RobotState` JSON Snapshot Schema (Returned by `/api/status` & `/ws/telemetry`)
```json
{
  "mode": "hybrid",
  "active_backend": "simulation",
  "esp32_chassis_connected": false,
  "esp32_arm_connected": false,
  "camera_connected": true,
  "camera_source": "browser",
  "gemini_connected": true,
  "vision_enabled": true,
  "autonomous_mode": false,
  "autonomous_goal": "",
  "audio_input": "browser",
  "audio_output": "both",
  "temp_legs_c": null,
  "temp_arms_c": null,
  "obstacle_blocked": false,
  "drive": {
    "command": "S",
    "until_ts": 0
  },
  "joints": {
    "LS": 90, "LE": 0, "LW": 90, "LG": 45,
    "RS": 90, "RE": 180, "RW": 90, "RG": 45
  }
}
```

---

## 3. WebSocket Endpoints

### A. `WS /ws/live` — Bidirectional Gemini Voice, Vision, Text & Events

#### Client → Server Messages
- **Binary frame:** Raw 16-bit signed little-endian mono PCM audio at **`16,000 Hz`** (from browser mic).
- **JSON text frames:**
  - `{"type": "session_start", "vision_enabled": true, "autonomous_mode": false}`
  - `{"type": "session_stop"}`
  - `{"type": "text", "text": "Hello ROVA!"}`
  - `{"type": "video_frame", "jpeg_b64": "<base64-jpeg>"}` (pushed at `~1 FPS` when camera is active)
  - `{"type": "vision_snapshot", "jpeg_b64": "<base64-jpeg>"}` (single on-demand frame)
  - `{"type": "set_vision_enabled", "enabled": false}`
  - `{"type": "set_autonomous_mode", "enabled": true, "goal": "Greet anyone you see"}`
  - `{"type": "set_audio_routing", "input": "browser", "output": "both"}`
  - `{"type": "audio_end"}` (manual push-to-talk turn end → `audio_stream_end=True`)
  - `{"type": "interrupt"}` (manual speech cut-off)

#### Server → Client Messages
- **Binary frame:** Raw 16-bit signed little-endian mono PCM audio at **`24,000 Hz`** from Gemini (sent when `audio_output` is `browser` or `both`).
- **JSON text frames:**
  - `{"type": "session_status", "connected": true, "model": "gemini-4-live"}`
  - `{"type": "transcript", "role": "user"|"model", "text": "...", "final": true|false}`
  - `{"type": "tool_call", "name": "perform_gesture", "args": {"gesture": "wave"}, "result": "ok"}`
  - `{"type": "interrupted"}` (browser immediately flushes Web Audio playback queue)
  - `{"type": "error", "message": "..."}`

### B. `WS /ws/telemetry` — Live State Stream
- Pushes `RobotState` JSON frames on every state change (drive command, joint interpolation tick, ESP32 connect/disconnect, temperature update) at up to `10 Hz` to animate the React 2D Robot Simulator smoothly.

---

## 4. ESP32 Hardware TCP Wire Protocols

The Python backend acts as the **TCP Server**; both ESP32 boards connect as **TCP Clients** over local 2.4 GHz WiFi.

### A. Chassis & Audio Controller — TCP Port `4000` (`firmware/chassis_audio/chassis_audio.ino`)
- **Server → ESP32 #1 (Commands):** `CMD:F\n`, `CMD:B\n`, `CMD:L\n`, `CMD:R\n`, `CMD:S\n`, `CMD:X\n`, or timed `CMD:F:1000\n` (ms).
- **Server → ESP32 #1 (Speaker Audio):** Raw 16-bit signed little-endian mono PCM at **`16,000 Hz`** in `1024`-byte chunks (resampled from Gemini's `24 kHz` output).
- **ESP32 #1 → Server (Mic Audio):** Raw `16,000 Hz` 16-bit mono PCM captured half-duplex when speaker is idle (`> 500 ms` hysteresis).
- **ESP32 #1 → Server (Telemetry):** `TEMP:42.50\n` every 5 seconds; optional `BLOCKED:\n` on IR obstacle trigger.

### B. 8-DOF Arm Controller — TCP Port `4001` (`firmware/arm_controller/arm_controller.ino`)
- **Server → ESP32 #2:** Single-line ASCII targets (`LS:90\n`, `LE:0\n`, `RS:180\n`, `RE:150\n`, `LW:90\n`, `LG:40\n`, `RW:90\n`, `RG:0\n`). ESP32 smoothly ramps each servo (`10–15 ms/deg`).
- **ESP32 #2 → Server:** `ARMS_V2_READY\n` on connect; `TEMP:<celsius>\n` every 5 seconds.
