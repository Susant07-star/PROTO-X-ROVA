# 🎬 Demo Day Playbook

This guide helps operators run a smooth, memorable, and safe live demonstration of **PROTO-X-ROVA (v2 — Online Gemini Edition)** for judges, teachers, and visitors.

---

## 1. Pre-Demo Checklist

### 30 Minutes Before Demo
- [ ] **Frontend Built:** Confirm `software/frontend/dist/` is freshly built (`npm run build`) so FastAPI serves everything from one server on `:8080`.
- [ ] **Network & HTTPS:** Enable laptop **2.4 GHz Mobile Hotspot** (with internet sharing for Gemini Cloud). If using phone mic/webcam, start with local HTTPS (`certs/`) or a **Cloudflare/Tailscale tunnel** + `ROVA_API_TOKEN` (see [Networking Guide](networking-and-remote-access.md)).
- [ ] **API & Audio Check:** Open the dashboard, click **Start Live Session**, and test **Audio Output** (`Phone/Laptop`, `Robot`, or `Both`).
- [ ] **Battery Check (Hardware Mode):** Verify 12V battery is **>= 11.4V** and LM2596 buck converter is **5.0V exact**.
- [ ] **E-STOP Test:** Press the red **E-STOP** button and verify instant motor halt & speech cut-off.

### 5 Minutes Before Demo
- [ ] Clear a `2m × 2m` floor area free of cables and edges.
- [ ] Position one operator with the **Phone Web Controller** or **Laptop Dashboard** near **E-STOP** at all times.
- [ ] Start in **Interactive Live Vision** mode (camera ON, `AUDIO_OUTPUT=both` or `esp32`).

---

## 2. Suggested 5-Minute Live Demo Script

### Act 1 — Multilingual Human-Like Voice & Gestures (~60s)
- **Presenter:** *"Hey ROVA, we have judges here today. Please introduce yourself and wave hello!"*
- **What happens:** Gemini Live speaks naturally through ROVA's speaker (and optionally phone speaker) **while simultaneously** calling `perform_gesture("wave")`.
- **Nepali Demo:** *"रोभा, नेपालीमा पनि सबैलाई स्वागत गर न!"* — Gemini switches seamlessly to natural Nepali!
- *(Tip: You can toggle **Vision OFF** during pure voice Q&A to demonstrate zero-lag Voice-Only mode!)*

### Act 2 — Live Multimodal Vision (~90s)
Ensure **Live Vision is ON** and hold 2–3 everyday objects in front of the camera:
- **Presenter:** *"ROVA, what am I holding right now? Can you read what's written on it?"*
- **Presenter:** *"Describe who is standing in front of you and wave at them!"*
- **Why judges love this:** Unlike fixed 80-class YOLO object detectors, Gemini Live understands arbitrary objects, printed text, colors, and context in real time inside the same voice session.

### Act 3 — Voice-to-Physics & Barge-In (~60s)
- **Presenter:** *"Move forward slowly, turn right 90 degrees, and raise both hands!"*
- **Barge-In Demo:** Ask a longer question, then interrupt mid-sentence (*"Wait ROVA, just give me a one-sentence answer"*) — ROVA stops speaking immediately and adapts.

### Act 4 — True Autonomous Mode & Dashboard Tour (~90s)
- Toggle **Autonomous Mode ON** with a safe goal (e.g., *"Watch the room, greet anyone who waves, and wave back"*).
- Show the **React Web Dashboard**:
  - Live camera preview + live user/ROVA captions.
  - Real-time **Gemini Tool-Call Log** (`move_robot`, `perform_gesture`).
  - **2D Robot Simulator** mirrored with live ESP32 temperatures and 8-DOF arm sliders.
  - Instant **E-STOP** safety demonstration.

---

## 3. Emergency Fallback Plan (Never Freeze on Stage!)

| If This Happens... | Do This Immediately |
|--------------------|---------------------|
| **Robot drives near an obstacle or person** | Hit **E-STOP** on phone/laptop dashboard (or flip main 12V battery rocker switch). |
| **Room is too loud for voice mic** | Type into the **Chat Box** on the phone/laptop — Gemini still speaks out loud and runs all robot tools! |
| **Audio feedback / self-interruption** | Set **Audio Input = Phone/Laptop** (Push-to-Talk) and **Audio Output = Robot Speaker** so ROVA's mic doesn't hear itself. |
| **ESP32 disconnects mid-demo** | `hybrid` mode keeps the software & 2D simulator running cleanly with zero crash while a teammate power-cycles the ESP32 (~3s auto-reconnect). |
| **Internet drops completely** | Switch to the **Manual Control Tab** (Phone D-pad + 8-DOF Arm Sliders + Gestures) — local WiFi hardware control needs zero internet! |
