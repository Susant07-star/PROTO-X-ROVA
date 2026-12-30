# 🏗️ System Architecture (v2 — Online Gemini Edition)

PROTO-X-ROVA v2 replaces the legacy multi-process offline AI pipeline with a clean, modular **FastAPI + React + Gemini Live API** architecture backed by a **Software-First Hardware Abstraction Layer (HAL)**. The full AI voice, vision, and control software runs on any laptop or phone without hardware attached, and seamlessly switches to real ESP32 actuators the moment the physical robot powers on.

---

## 1. Confirmed Tech Stack & Migration from v1

| Subsystem | Legacy v1 (Removed) | Locked v2 Stack | Why This Stack |
|-----------|---------------------|-----------------|----------------|
| **AI Brain (STT + LLM + TTS + Vision)** | Local `faster-whisper` + Ollama (`qwen2.5:7b`) + `pyttsx3` + PyTorch YOLOv8-World | **Google Gemini Live API** (`gemini-live-1` Paid / `gemini-4-live` Free tier) via **`google-genai >= 3.7.0`** (`v1beta`) | Single real-time multimodal WebSocket: native voice (English, Nepali & 70+ languages), live vision, barge-in, and async tool calling |
| **Backend Server** | 1,510-line monolith (`esp_voice_server.py`) + separate `vision_node.py` | **Python 3.11+, FastAPI, Uvicorn, Asyncio, Pydantic v2** | One lightweight async process managing REST, WebSockets, Gemini Live, and ESP32 TCP bridges (`:4000`, `:4001`) |
| **Frontend Dashboard** | Raw static `index.html` / `script.js` / `style.css` | **React + TypeScript + Vite + Tailwind CSS** | Clean typed UI, responsive mobile phone controller + desktop demo studio, built to `dist/` and served directly by FastAPI on `:8080` |
| **Hosting Model** | Unstructured local terminals | **Local Demo Laptop on 2.4 GHz WiFi/Hotspot** + optional Local HTTPS + optional Remote Tunnel | Ultra-low-latency local TCP for ESP32s + zero-CORS single-origin web serving + remote debugging from afar |
| **Robot Actions** | Fragile `<cmd:F:1000>` regex parsing on LLM text | **Structured `NON_BLOCKING` Function Calling** | Typed JSON tool arguments, strict hardware safety clamps, robot speaks while moving/waving |
| **Hardware Coupling** | Hardcoded global sockets | **Hardware Abstraction Layer (`HybridHardwareRouter`)** | Software-first 2D simulation + plug-and-play ESP32 auto-promotion |

---

## 2. End-to-End System Topology

```mermaid
flowchart TB
    subgraph Clients["Clients (Phone Controller / Laptop Studio / Remote Helper)"]
        SPA["React + TypeScript + Tailwind SPA\n(Served by FastAPI on :8080)"]
        AV["Browser Mic (16kHz PCM)\nSpeaker (24kHz PCM)\nWebcam (JPEG)"]
    end

    subgraph Server["Local Demo Laptop — FastAPI + Asyncio (:8080)"]
        subgraph API["api/ — HTTP & WebSocket Gateway"]
            REST["REST API (/api/*) + Static SPA (dist/)"]
            WSLive["WS /ws/live\nAudio + Video + Text + Transcripts + Tool Logs"]
            WSTel["WS /ws/telemetry\nLive State, Temps & 8-DOF Joint Angles"]
        end

        subgraph Gemini["gemini/ — Multimodal AI Engine"]
            LiveMgr["GeminiLiveManager\n(google-genai Async WebSocket)"]
            Tools["Async Tool Dispatcher\n(NON_BLOCKING Calls)"]
            AudioRouter["Dual Audio Router\nInput: Browser | ESP32\nOutput: Browser | ESP32 | Both"]
        end

        subgraph Vision["vision/ — VisionHub"]
            CamHub["Frame Router\n(Browser / Webcam / IP Cam / ESP32-CAM)\nToggleable ON/OFF + Snapshot"]
        end

        subgraph HAL["hardware/ — Hardware Abstraction Layer"]
            Router["HybridHardwareRouter\n(Simulation ↔ Live ESP32)"]
            Sim["SimulatedRobot\n(Virtual 4WD + Smooth 8-DOF Arms)"]
            ChassisTCP["Chassis & Audio TCP (:4000)"]
            ArmTCP["Arm Controller TCP (:4001)"]
        end

        Core["core/ — Settings, RobotState, SafetyValidator, Profile"]
    end

    subgraph Cloud["Google Cloud"]
        GLive["Gemini Live API\n(gemini-live-1 / gemini-4-live)"]
    end

    subgraph Hardware["Physical Robot (2.4 GHz Local WiFi / Hotspot)"]
        ESP1["ESP32 #1: 4WD BTS7960\n+ MAX98357A Speaker (Optional)"]
        ESP2["ESP32 #2: PCA9685 8-DOF Arms"]
        ExtCam["Phone Cam / ESP32-CAM (Optional)"]
    end

    SPA <--> REST
    SPA <--> WSTel
    AV <--> WSLive
    WSLive <--> AudioRouter
    WSLive --> CamHub
    ExtCam -.-> CamHub
    AudioRouter <--> LiveMgr
    CamHub -->|JPEG @ ~1 FPS when ON| LiveMgr
    LiveMgr <-->|Bidirectional Live Stream| GLive
    LiveMgr <--> Tools --> Router
    REST --> Router
    Router --> Sim
    Router <--> ChassisTCP
    Router <--> ArmTCP
    AudioRouter <-->|16kHz PCM| ChassisTCP
    ChassisTCP <-->|TCP :4000| ESP1
    ArmTCP <-->|TCP :4001| ESP2
    Core -.-> API
    Core -.-> Gemini
    Core -.-> HAL
```

---

## 3. Audio Routing Architecture (Phone/Laptop Mic + Dual Speaker with Motion Ducking)

ROVA v2 captures voice strictly from the **Phone or Laptop microphone** (no fragile INMP441 robot mic required) and lets you switch **where ROVA speaks** (`Phone` / `Robot` / `Both`) live from the web dashboard without restarting the server:

```mermaid
flowchart LR
    BMic["Phone / Laptop Mic\n(Web Audio)\n16 kHz Int16 PCM"] --> LiveIn["Gemini Live\nInput Stream\n(16 kHz PCM)"]

    LiveIn <--> GL["Gemini Live\n(gemini-live-1 / gemini-4-live)"]
    GL --> LiveOut["Gemini Live\nOutput Stream\n(24 kHz Int16 PCM)"]

    LiveOut -->|Phone or Both, OR during motion| BSpk["Phone / Laptop Speaker\n24 kHz Direct Playback"]
    LiveOut -->|Robot or Both, while stationary| Resamp["NumPy Resampler\n24 kHz → 16 kHz\n+ 1024B Chunks"] --> ESpk["ESP32 MAX98357A\nRobot Speaker\n(TCP :4000)"]
```

- **Automatic Motion Speaker Ducking (Protects ESP32 #1):**
  - Whenever the robot is **driving motors (`drive != S`) or executing an arm move/gesture**, the backend automatically pauses PCM audio to **ESP32 #1** and routes Gemini's spoken confirmation strictly to the **Phone/Laptop speaker**. This eliminates simultaneous motor-PWM + WiFi-TCP + I2S-DMA load on ESP32 #1 while ensuring you always hear ROVA reply clearly!
- **Why `AUDIO_OUTPUT = both` is great when stationary:**
  - When standing still and chatting, the robot speaks out loud on stage through its onboard MAX98357A speaker **while** the operator holding the phone/laptop hears the exact reply clearly too.
- **Instant Barge-In Interruption:**
  - Whenever Gemini sends `server_content.interrupted == True`, the backend immediately broadcasts `{"type": "interrupted"}` to flush the browser Web Audio queue **and** increments the ESP32 stream token to abort pending TCP speaker chunks immediately.

---

## 4. Three Gemini Live Operating Modes (Voice, Vision & Autonomous)

`gemini-live-1` (and Free-tier `gemini-4-live`) processes voice, live camera frames, text, and tool calls inside **one single real-time `v1beta` WebSocket session**. The dashboard exposes three clean operating modes:

| Mode | Audio Stream | Video Stream | Tool Calling | Best Use Case |
|------|--------------|--------------|--------------|---------------|
| **1. Voice-Only Mode** (`vision_enabled: false`) | Continuous `16 kHz` PCM | **OFF** *(0 video tokens sent)* | Enabled (`NON_BLOCKING`) | Fast voice testing, English/Nepali Q&A, lowest API cost, longest session |
| **2. Interactive Live Vision** (`vision_enabled: true`) | Continuous `16 kHz` PCM | **ON** (`~1 FPS` JPEG `<= 640px`, toggleable live + 1-tap Snapshot) | Enabled (`NON_BLOCKING`) | Interactive demos (*"What am I holding?"*, *"Read this text"*, *"Wave at the person in red"*) |
| **3. Autonomous Mode** (`autonomous_mode: true`) | Continuous `16 kHz` PCM | **ON** (Continuous `~1 FPS` JPEG) | Enabled + Proactive multi-step loop | True autonomous behavior (*"Patrol slowly, greet people you see, wave hello"*) |

### Automatic Multi-Key Rotation, Model Fallback & Context Carry-Over
To survive rate limits (`429` / quota) during live demos without losing the conversation:
- **`GEMINI_API_KEY`** accepts a comma-separated list of keys (`key1,key2,key3`).
- **`GEMINI_FALLBACK_MODELS`** accepts a comma-separated list of fallback Live models (`gemini-live-1,gemini-4-live`).
- **Failover Order:** ROVA tries all API keys on `GEMINI_LIVE_MODEL` first (`key #1 → key #2 → ...`). Only if every key fails on that model does it rotate to the next model in `GEMINI_FALLBACK_MODELS` and try each key there.
- **Seamless Context Carry-Over:** `GeminiLiveManager` maintains a rolling in-memory buffer of recent user turns, ROVA spoken replies, and executed robot tool calls. Whenever failover switches API keys or models (where native `session_resumption` handles cannot cross projects/models), ROVA injects the carried-over conversation context into the new session's `system_instruction` automatically.

### Autonomous Mode Safety Guardrails
Because cloud vision has ~300–800 ms latency and runs at ~1 FPS:
1. **Per-Step Drive Cap:** Every AI drive command is clamped to `AUTONOMOUS_MAX_STEP_MS` (default `2,500 ms`, max `5,000 ms`) so ROVA moves in short, observable steps rather than running away blindly.
2. **Local Collision Safety First:** Immediate obstacle stopping belongs on local hardware (ESP32 #1 IR sensor on `GPIO 35` → `BLOCKED:` signal) and the human operator's red **E-STOP** button — **not** cloud AI latency.
3. **E-STOP Always Wins:** Pressing E-STOP or toggling Autonomous Mode OFF immediately cancels any active autonomous task, flushes the motor queue, and dispatches `CMD:S\n`.
4. **Long-Session Resilience:** Both **Context Window Compression** and **Session Resumption** (`GoAway` handling) are enabled in `GeminiLiveManager` so continuous audio+video sessions never abruptly die at the 2-minute uncompressed video limit or 10-minute WebSocket limit.

---

## 5. Software-First Hardware Abstraction Layer (HAL)

All drive (`F`, `B`, `L`, `R`, `S`) and 8-DOF arm (`LS`, `LE`, `LW`, `LG`, `RS`, `RE`, `RW`, `RG`) commands flow through a single `HybridHardwareRouter`:

- **`simulation` mode:** Updates the in-memory `SimulatedRobot` (timed drive indicator + smooth joint angle interpolation) and broadcasts live snapshots to `/ws/telemetry` so the React 2D Robot Visualizer animates every command in real time.
- **`hardware` mode:** Forwards validated commands directly to ESP32 #1 (`:4000`) and ESP32 #2 (`:4001`).
- **`hybrid` mode (Default):** Updates the 2D visualizer **and** mirrors commands to whichever ESP32 boards are currently online — gracefully staying alive in simulation if an ESP32 resets or hasn't been powered on yet.

---

## 6. Security Model

- `GEMINI_API_KEY` stays strictly server-side in `.env` and is never exposed to the browser or frontend build.
- Every motor command, drive duration, and servo angle is validated and clamped in `app/core/safety.py` (grippers strictly capped at `0–45°`).
- Optional `ROVA_API_TOKEN` protects all REST and WebSocket endpoints — strongly recommended whenever exposing the dashboard via a remote HTTPS tunnel (see [Networking & Remote Access](networking-and-remote-access.md)).
