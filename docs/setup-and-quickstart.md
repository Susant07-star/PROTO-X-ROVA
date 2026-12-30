# 🚀 Setup & Quickstart Guide

PROTO-X-ROVA v2 is built **Software-First**: run the full Gemini Live voice, vision, autonomous mode, and 2D simulator on a laptop/phone first, then plug in the physical ESP32 robot whenever ready.

---

## Prerequisites

- **Python 3.11+** (`python --version`)
- **Node.js 20+ & npm** (`node --version`) — needed to build the React + TypeScript + Tailwind frontend
- **Google Gemini API Key** — from [Google AI Studio](https://aistudio.google.com/apikey)
- **Modern Browser** (Chrome or Edge recommended for Web Audio & Webcam)
- **Headphones** (recommended during laptop testing to prevent speaker-to-mic echo)
- **Arduino IDE 2.x** *(only required later when flashing ESP32 hardware)*

---

## Part A: Turnkey Software-First Setup (One Command!)

When pulling this repository onto a new laptop, run the one-click setup script from the repository root (`PROTO-X-ROVA/`). It checks Python 3.11+ & Node.js 20+, creates `.venv`, installs all backend dependencies, builds the React frontend (when present), copies `.env.example` → `.env`, and verifies the pre-bundled `.agents/skills/` AI workspace skills:

```powershell
# Windows PowerShell
.\scripts\setup.ps1
```

```bash
# Linux / macOS / Raspberry Pi
chmod +x scripts/setup.sh scripts/start.sh
./scripts/setup.sh
```

### Configure `.env`

Open `.env` and add your Gemini API key(s). You can list **multiple comma-separated keys** for automatic rate-limit failover and configure **`GEMINI_FALLBACK_MODELS`** (conversation context is preserved across both key rotation and model fallback!):

```env
GEMINI_API_KEY=your_key_1,your_key_2
GEMINI_LIVE_MODEL=gemini-4-live
GEMINI_FALLBACK_MODELS=gemini-live-1,gemini-4-live
GEMINI_VOICE_NAME=Fola
ROVA_MODE=hybrid
AUDIO_INPUT=browser
AUDIO_OUTPUT=both
CAMERA_SOURCE=browser
VISION_ENABLED_DEFAULT=true
```

### Start the ROVA Server (One Command!)

*(Available as soon as Phase 1–3 coding completes — see [roadmap.md](roadmap.md)):*

```powershell
# Standard HTTP (works immediately on laptop localhost + phone D-pad/arms/text on LAN)
.\scripts\start.ps1

# Local HTTPS (auto-generates certs/ so Phone Mic & Webcam work on local WiFi!)
.\scripts\start.ps1 -Https
```

*(Prefer manual setup? Create `.venv`, run `pip install -r software/requirements.txt`, run `npm install && npm run build` inside `software/frontend/`, and start with `uvicorn app.api.main:app --app-dir software/backend --host 0.0.0.0 --port 8080`.)*

### Pre-Bundled AI Coding Skills (Ready on `git pull`)
All project skills are committed in `.agents/skills/` (tracked in `skills-lock.json`) and automatically discovered by Antigravity, Codex, Cursor, and Claude Code:
- `gemini-live-api-dev` & `gemini-api-dev` (Official Google Gemini SDK skills)
- `fastapi` (Official FastAPI skill)
- `vercel-react-best-practices` & `frontend-design` & `tailwind-design-system`
- `rova-robotics-dev` (Custom ROVA dual-ESP32 Arduino v3.x & hardware safety skill)

- **Laptop Control Studio:** Open `http://localhost:8080` in Chrome/Edge (mic & webcam work immediately on `localhost`).
- **Phone Controller on Local WiFi:** Open `http://<LAPTOP_IP>:8080` for D-pad, arm sliders, gestures, E-STOP, live video viewing, and text chat.
- **Phone Mic & Webcam (or Remote Help from Afar):** Follow [Networking & Remote Access](networking-and-remote-access.md) to enable local HTTPS (`certs/`) or a one-command Cloudflare/Tailscale HTTPS tunnel!

### 5. Quick Software-Only Verification
1. Click **Start Live Session** and allow Mic & Camera permissions.
2. Toggle **Live Vision OFF** to test fast **Voice-Only Mode** (*"Hi ROVA, introduce yourself!"* / *"रोभा, नमस्ते!"*).
3. Toggle **Live Vision ON** and hold an object up to the camera (*"What am I holding?"*).
4. Command *"Wave hello and move forward for 2 seconds"* and watch the **2D Robot Simulator** animate the chassis and 8-DOF arms live!

---

## Part B: Connecting Physical Hardware (Plug-and-Play)

Once your software demo is rock-solid on the laptop:

1. **Create a dedicated 2.4 GHz LAN:** Enable **Windows Mobile Hotspot (2.4 GHz)** on the demo laptop and find its IPv4 via `ipconfig` (usually `192.168.137.1`).
2. **Verify Wiring & Flash ESP32s:**
   - Check every connection and buck voltage (`5.0V` exact!) using [Hardware Wiring Guide](hardware/wiring-guide.md).
   - Flash `chassis_audio.ino` (`:4000`) and `arm_controller.ino` (`:4001`) using [Firmware Flashing Guide](hardware/firmware-flashing.md).
3. **Allow Firewall Ports:** Allow Python through Windows Defender Firewall on Private Networks for TCP ports `8080`, `4000`, and `4001`.
4. **Power On the Robot:**
   - Keep `ROVA_MODE=hybrid` running on the laptop.
   - Flip the 12V main battery switch ON.
   - **ESP32 #1** plays a `440 Hz` startup tone on connecting to `:4000`; **ESP32 #2** connects on `:4001`.
   - Switch **Audio Output** in the dashboard to **`Robot`** or **`Both`** to hear Gemini speak directly through ROVA's onboard MAX98357A speaker!

---

## Troubleshooting Quick Reference

| Issue | Likely Cause | Fix |
|-------|--------------|-----|
| Phone browser blocks Mic/Camera on `http://192.168.x.x:8080` | Browsers require HTTPS for `getUserMedia` on non-`localhost` IPs | Enable local HTTPS (`generate_cert.py`) or use a Cloudflare/Tailscale tunnel (see [Networking Guide](networking-and-remote-access.md)) |
| ESP32 won't connect to laptop | 5 GHz WiFi (ESP32 is **2.4 GHz only**), wrong IP, or Windows Firewall | Switch hotspot to 2.4 GHz, re-check `ipconfig`, allow Python on TCP `4000` & `4001` |
| React UI shows 404 on `:8080` | Frontend hasn't been built yet | Run `cd software/frontend && npm run build` |
| Gemini interrupts itself constantly | Speaker audio feeding back into microphone | Use headphones on laptop, use Push-to-Talk, or route output to `Robot` while speaking into `Phone` |
| API error `401` / `403` | Invalid or missing `GEMINI_API_KEY` | Verify `.env` has the exact Google AI Studio key and restart server |
