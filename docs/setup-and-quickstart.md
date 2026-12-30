# 🚀 Setup & Quickstart Guide

PROTO-X-ROVA v2 is designed **Software-First**: get everything running on a laptop in minutes, test voice + vision + simulated robot actions, and then plug in the physical ESP32 hardware whenever you are ready.

---

## Prerequisites

- **Python 3.11+** (verify with `python --version`)
- **Google Gemini API Key** — create one free/pay-as-you-go at [Google AI Studio](https://aistudio.google.com/apikey)
- **Modern Browser** (Chrome or Edge recommended for Web Audio & Webcam access)
- **Headphones** (strongly recommended when testing live voice on a laptop to prevent mic echo)
- **Arduino IDE 2.x** *(only needed later when flashing ESP32 hardware)*

---

## Part A: Software-First Setup (No Hardware Required)

### 1. Clone and Create a Virtual Environment

Run from the repository root (`PROTO-X-ROVA/`):

```powershell
# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r software/requirements.txt
```

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r software/requirements.txt
```

### 2. Configure `.env`

Copy the template and add your Gemini API key:

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

Open `.env` and set at minimum:

```env
GEMINI_API_KEY=your_actual_gemini_api_key
GEMINI_LIVE_MODEL=gemini-3.8-live
ROVA_MODE=hybrid
CAMERA_SOURCE=browser
AUDIO_MODE=browser
```

### 3. Launch the ROVA Server

*(Once the v2 backend coding phase is complete — see [roadmap.md](roadmap.md)):*

```powershell
uvicorn app.api.main:app --app-dir software/backend --host 0.0.0.0 --port 8080 --reload
```

### 4. Open the Control Dashboard

Open **`http://localhost:8080`** in Chrome or Edge:
1. Click **Start Live Session** and allow Microphone & Camera permissions.
2. Put on headphones (or lower speaker volume) so ROVA doesn't hear itself.
3. Try speaking naturally:
   - *"Hi ROVA, introduce yourself!"*
   - *"What am I holding in front of the camera?"*
   - *"Wave your hand and move forward for 2 seconds!"*
4. Watch the **2D Robot Simulator** respond live to every Gemini tool call and manual D-pad/slider command.

---

## Part B: Connecting Physical Hardware (Plug-and-Play)

Once your software demo works smoothly on the laptop, connecting the physical robot takes 4 steps:

### 1. Put Laptop and Robot on the Same Local Network
- **Recommended for Demo Days:** Turn on **Windows Mobile Hotspot** on the demo laptop! School/college WiFi often blocks device-to-device TCP traffic (AP Isolation), whereas a laptop hotspot guarantees a fast, private LAN (typically `192.168.137.1`).
- Find your laptop's IPv4 address:
  ```powershell
  ipconfig
  ```
  Look for `IPv4 Address` under your WiFi or Local Area Connection* (Mobile Hotspot) adapter.

### 2. Verify Wiring & Flash the ESP32 Boards
- Follow [Hardware Wiring Guide](hardware/wiring-guide.md) to verify all connections and buck converter voltage (**5.0V exact**).
- Follow [Firmware Flashing Guide](hardware/firmware-flashing.md) to put your hotspot SSID, password, and laptop IP into:
  - `firmware/chassis_audio/chassis_audio.ino` (Port `4000`)
  - `firmware/arm_controller/arm_controller.ino` (Port `4001`)

### 3. Allow Ports Through Windows Firewall
Ensure Python is allowed on Private Networks for TCP ports:
- **`8080`** (Web Dashboard — if controlling from a phone/tablet)
- **`4000`** (ESP32 #1 Chassis & Audio)
- **`4001`** (ESP32 #2 Arm Controller)

### 4. Power On the Robot
1. Start the ROVA backend on the laptop (`ROVA_MODE=hybrid`).
2. Switch on the 12V robot battery.
3. **ESP32 #1** plays a short `440 Hz` startup beep once connected to Port `4000`.
4. **ESP32 #2** sends `ARMS_V2_READY` on Port `4001` (servos start safely idle until commanded).
5. The dashboard badges turn **ONLINE (HARDWARE)** — ROVA now controls the real motors and arms automatically!

### Optional: External Camera Source (Phone or ESP32-CAM)
To mount a camera directly on ROVA's head/chest:
- **Android Phone (Recommended — sharpest image):** Install the *IP Webcam* app, tap **Start Server**, and set `CAMERA_SOURCE=http://<PHONE_IP>:8080/video` in `.env`.
- **ESP32-CAM:** Flash `firmware/camera_webserver/camera_webserver.ino` and set `CAMERA_SOURCE=http://<ESP32_CAM_IP>:81/stream` in `.env`.

---

## Troubleshooting Quick Reference

| Issue | Likely Cause | Fix |
|-------|--------------|-----|
| Browser blocks Mic/Webcam on phone | Browsers require HTTPS for `getUserMedia` on non-`localhost` origins | Run browser mic/cam on the laptop (`http://localhost:8080`), or use phone only for D-pad/arm/text controls + IP Webcam app |
| ESP32 won't connect to laptop | Wrong IP, 5 GHz WiFi (ESP32 only supports **2.4 GHz**), or Windows Firewall blocking port 4000/4001 | Use 2.4 GHz hotspot, verify `ipconfig` IPv4, allow Python in Windows Defender Firewall |
| Gemini interrupts itself constantly | Speaker output feeding back into microphone | Use headphones during laptop demo, or enable push-to-talk / reduce speaker volume |
| API error `401` / `403` | Invalid or missing `GEMINI_API_KEY` | Re-check `.env` (no quotes/extra spaces) and restart server |
