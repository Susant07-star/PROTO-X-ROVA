# 🏗️ System Architecture (v2 — Online Gemini Edition)

PROTO-X-ROVA v2 replaces the legacy multi-process offline AI pipeline with a single, clean, modular Python server powered by the **Google Gemini Live API** (`google-genai`), paired with a **Software-First Hardware Abstraction Layer (HAL)** so the entire robot experience can be built, tested, and demonstrated on a laptop before connecting physical ESP32 hardware.

---

## 1. Why v2? (Migration from v1 Offline Stack)

| Subsystem | Legacy v1 (Removed) | New v2 (Online Gemini) | Benefit for Demo & Maintenance |
|-----------|---------------------|------------------------|--------------------------------|
| **Speech-to-Text** | Local `faster-whisper` (`tiny.en`) + `SpeechRecognition` | **Gemini Live Native Audio Input** (`16 kHz` PCM) | Ultra-low latency, natural barge-in, **English + Nepali + 70 languages** |
| **LLM / Brain** | Local Ollama (`qwen2.5:7b-instruct` on secondary PC) | **Gemini Live (`gemini-3.8-live`)** | No second GPU PC needed; vastly stronger reasoning and conversation |
| **Text-to-Speech** | Local `pyttsx3` (robotic Windows Zira voice, temp WAV files) | **Gemini Live Native Audio Output** (`24 kHz` PCM) | Expressive, human-like voice streamed in real time with zero temp files |
| **Computer Vision** | Separate `vision_node.py` running PyTorch + YOLOv8-World + OpenVINO | **Multimodal JPEG frames streamed into Gemini Live** | Zero 2GB ML dependencies; Gemini understands scenes, text, people, and objects naturally |
| **Robot Actions** | Fragile `<cmd:F:1000>` regex parsing on LLM tokens | **Structured Async Function Calling** (`behavior="NON_BLOCKING"`) | Reliable typed parameters, strict safety bounds, speaks while acting |
| **Hardware Coupling** | Hardcoded globals in a 1,510-line monolith (`esp_voice_server.py`) | **Modular Hardware Abstraction Layer (HAL)** | Works standalone in **Simulation Mode** and auto-switches to **Live ESP32s** |
| **Web Server** | Ad-hoc `aiohttp` handlers mixed into main loop | **Modular FastAPI + Uvicorn + WebSockets** | Typed schemas, clean separation of concerns, easy to extend and test |

---

## 2. End-to-End Architecture

```mermaid
flowchart TB
    subgraph Client["Web Dashboard (Browser on Laptop / Phone / Tablet)"]
        UI["Control Panel + 2D Robot Simulator"]
        WebAudio["Web Audio API\nMic 16kHz PCM / Speaker 24kHz PCM"]
        WebCam["getUserMedia Webcam\nJPEG Frames (~1 FPS)"]
    end

    subgraph Server["ROVA v2 Backend (software/backend/app/)"]
        subgraph API["api/ — FastAPI Gateway (:8080)"]
            REST["REST Endpoints\n/api/move, /api/arm, /api/gesture, /api/status"]
            WSLive["WebSocket /ws/live\nAudio + Video + Text + Transcripts"]
            WSTel["WebSocket /ws/telemetry\nLive State & Joint Angles"]
        end

        subgraph Gemini["gemini/ — Multimodal AI Brain"]
            LiveMgr["Gemini Live Session Manager\n(google-genai Async WebSocket)"]
            ToolDisp["Async Tool Dispatcher\n(NON_BLOCKING Function Calls)"]
        end

        subgraph Vision["vision/ — Camera Hub"]
            CamHub["Frame Router\n(Browser / Local Webcam / IP Cam / ESP32-CAM)"]
        end

        subgraph HAL["hardware/ — Hardware Abstraction Layer"]
            Router["Hybrid Hardware Router\n(Simulation ↔ Live ESP32)"]
            Sim["Virtual Robot Simulator\n(8-DOF Arm + Drive State)"]
            ChassisTCP["Chassis & Audio TCP Server\n(Port 4000)"]
            ArmTCP["Arm Controller TCP Server\n(Port 4001)"]
        end

        Core["core/ — Settings, State Store, Robot Profile, Safety Validator"]
    end

    subgraph Cloud["Google Cloud"]
        GeminiCloud["Gemini Live API\n(gemini-3.8-live)"]
    end

    subgraph Physical["Physical Robot (Plug-and-Play over WiFi LAN)"]
        ESP1["ESP32 #1: Chassis + I2S Audio\n4x GH37-385 + 2x BTS7960 + INMP441 + MAX98357A"]
        ESP2["ESP32 #2: 8-DOF Dual Arms\nPCA9685 + 8x Servos"]
        ExtCam["Phone IP Webcam / ESP32-CAM"]
    end

    UI <--> REST
    UI <--> WSTel
    WebAudio <--> WSLive
    WebCam --> WSLive
    ExtCam --> CamHub
    WSLive <--> CamHub
    WSLive <--> LiveMgr
    CamHub -->|JPEG @ ~1 FPS| LiveMgr
    LiveMgr <-->|Bidirectional Live Stream| GeminiCloud
    LiveMgr <--> ToolDisp
    ToolDisp --> Router
    REST --> Router
    Router --> Sim
    Router <--> ChassisTCP
    Router <--> ArmTCP
    ChassisTCP <-->|TCP :4000| ESP1
    ArmTCP <-->|TCP :4001| ESP2
    Core -.-> API
    Core -.-> Gemini
    Core -.-> HAL
```

---

## 3. Gemini Live Multimodal Pipeline

ROVA uses the official **`google-genai` (>= 2.3.0)** Python SDK and connects to **`gemini-3.8-live`** (with optional upgrade to `gemini-3.8-live-extended-thinking` via `.env`).

### Audio Pipeline
- **Input to Gemini:** Raw PCM, little-endian, 16-bit, mono, **16 kHz** (`audio/pcm;rate=16000`).
  - Browser mic captures via Web Audio API and streams Int16 PCM over `/ws/live`.
  - When ESP32 audio mode is active, `chassis_audio.ino` already captures `16 kHz` 16-bit mono PCM from the INMP441 microphone over TCP Port `4000`.
- **Output from Gemini:** Raw PCM, little-endian, 16-bit, mono, **24 kHz**.
  - Sent directly to the browser for crisp `24 kHz` Web Audio playback.
  - When routing to the ESP32 MAX98357A speaker, the backend resamples `24 kHz → 16 kHz` using NumPy linear interpolation before chunked TCP transmission.
- **Transcripts & Interruption:**
  - `input_audio_transcription` and `output_audio_transcription` are enabled so the Web Dashboard displays live captions for both the user and ROVA.
  - When `server_content.interrupted` is `True`, the backend immediately clears pending speaker queues (both browser and ESP32) for natural conversational barge-in.

### Vision Pipeline
- Camera frames from the active source (`browser`, `webcam`, phone IP Webcam, or ESP32-CAM) are normalized to JPEG (`<= 640px` wide) and stored in `VisionHub` for:
  1. Live MJPEG preview on the Web Dashboard (`/video_feed`).
  2. Throttled forwarding to Gemini Live via `send_realtime_input(video=types.Blob(data=jpeg_bytes, mime_type="image/jpeg"))` at `VISION_FRAME_FPS` (default `1 FPS`, or toggleable on-demand to conserve context & bandwidth).

### Session Longevity
- Live API audio+video sessions have connection lifetimes (~10 min) and uncompressed context limits (~2 min for continuous video).
- The `GeminiLiveManager` therefore enables **context window compression**, **session resumption**, and graceful reconnect on `GoAway` signals so demos run uninterrupted.

---

## 4. Software-First Hardware Abstraction Layer (HAL)

To support *"build the software first, connect hardware second"*, all motion and arm commands pass through a unified `RobotHardware` interface:

1. **`simulation` mode:**
   - Every drive command (`F`, `B`, `L`, `R`, `S`) updates a virtual chassis pose/velocity state with timed auto-stop.
   - Every arm joint command (`LS`, `LE`, `LW`, `LG`, `RS`, `RE`, `RW`, `RG`) smoothly interpolates virtual joint angles (`0–180°`, grippers clamped safely).
   - The Web Dashboard renders the simulated chassis and both arms in real time — making laptop-only development and presentations visual and intuitive.
2. **`hardware` mode:**
   - Dispatches commands over TCP sockets to ESP32 #1 (`:4000`) and ESP32 #2 (`:4001`).
   - Enforces software safety limits (duration clamps, servo angle clamps, immediate E-STOP queue flush).
3. **`hybrid` mode (Default — Recommended):**
   - Always updates the virtual state for the dashboard visualizer.
   - Automatically forwards commands to real ESP32 sockets whenever they are connected, and cleanly falls back to simulation without crashing if a board disconnects mid-demo.

---

## 5. Safety & Security Design

- **Server-Side API Key Only:** `GEMINI_API_KEY` lives strictly in `.env` on the Python server and is never sent to the browser.
- **Input Validation & Clamping:**
  - Drive commands are whitelisted (`F`, `B`, `L`, `R`, `S`, `X`) and durations are clamped to `0–10,000 ms`.
  - Servo angles are strictly clamped per joint (grippers capped at `0–45°` by default to prevent mechanical binding).
- **Emergency Stop (E-STOP):**
  - Clears the pending command queue, immediately dispatches `CMD:S\n` to ESP32 #1, interrupts active TTS playback, and resets drive state.
- **Local Network Scope:** Designed for a trusted LAN or laptop hotspot. Optional `ROVA_API_TOKEN` bearer authentication can be enabled in `.env` for public/school WiFi demos.
