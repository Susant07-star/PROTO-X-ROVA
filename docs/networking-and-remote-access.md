# 🌐 Networking, Hosting & Remote Access Guide

This guide answers the three most important deployment questions for **PROTO-X-ROVA v2**:
1. **Where do the FastAPI backend and React frontend run?**
2. **How do you control ROVA from a phone (including phone mic & camera)?**
3. **How can a teammate far away help monitor, debug, or control ROVA remotely?**

---

## 1. Single-Origin Local Hosting (How React + FastAPI Run Together)

Your physical robot's two ESP32 boards connect to the Python server over raw **local WiFi TCP sockets** (Ports `4000` and `4001`). Therefore, the **FastAPI backend always runs locally on the demo laptop** connected to the same 2.4 GHz WiFi / Mobile Hotspot as the robot.

You do **not** need separate hosting for the React frontend:

```mermaid
flowchart LR
    subgraph Dev["Developer Mode (Editing UI)"]
        Vite["Vite Dev Server\nhttp://localhost:5173"] -->|Proxies /api, /ws, /video_feed| FastAPI1["FastAPI Backend\nhttp://localhost:8080"]
    end

    subgraph Demo["Demo / Brother's Mode (Single Server!)"]
        Browser["Laptop & Phone Browsers\nhttp(s)://<LAPTOP_IP>:8080"] --> FastAPI2["FastAPI Backend (:8080)\nServes React dist/ + /api + /ws"]
    end
```

- **During UI development:** Run FastAPI (`:8080`) + Vite (`:5173`). Vite hot-reloads React/Tailwind instantly and proxies API/WebSocket traffic to FastAPI.
- **For demos & daily use:** Run `npm run build` once inside `software/frontend/`. FastAPI automatically detects `software/frontend/dist/` and serves the entire React app on **port `8080`**. Your brothers start **one single server** and everything works with zero CORS issues.

---

## 2. Controlling from a Phone on Local WiFi / Hotspot

### Recommended Network Setup: Windows 2.4 GHz Mobile Hotspot
School/college WiFi networks frequently enable **AP Isolation** (blocking devices on the same WiFi from talking to each other) or use **5 GHz** (which ESP32 does not support).
- Turn on **Mobile Hotspot (2.4 GHz band)** on the demo laptop (sharing internet from Ethernet or a second phone's USB tethering so the laptop still reaches Google Gemini Cloud).
- Connect ESP32 #1, ESP32 #2, and the control phone to that hotspot.
- Find the laptop's hotspot IP via `ipconfig` (usually `192.168.137.1`).

### What Works Over Plain HTTP vs. HTTPS on a Phone

| Feature on Phone Browser | Plain HTTP (`http://<LAPTOP_IP>:8080`) | Local HTTPS (`https://<LAPTOP_IP>:8080`) or Tunnel HTTPS |
|--------------------------|----------------------------------------|----------------------------------------------------------|
| Touch D-Pad Driving & E-STOP | ✅ Works immediately | ✅ Works immediately |
| 8-DOF Arm Sliders & Gesture Macros | ✅ Works immediately | ✅ Works immediately |
| Live Camera Feed Viewer & 2D Simulator | ✅ Works immediately | ✅ Works immediately |
| Text Chat to Gemini + Live Transcripts | ✅ Works immediately | ✅ Works immediately |
| **Phone Speaker Audio Playback** | ✅ Works (after first tap) | ✅ Works (after first tap) |
| **Phone Browser Microphone (`getUserMedia`)** | ❌ Blocked by Chrome/Safari security policy | ✅ **Works!** |
| **Phone Browser Webcam (`getUserMedia`)** | ❌ Blocked by Chrome/Safari security policy | ✅ **Works!** |

*(Note: On the **demo laptop itself**, `http://localhost:8080` is treated as a secure context by all browsers, so laptop mic & webcam work immediately even without HTTPS!)*

---

## 3. Option A — Optional Local HTTPS (Works 100% on Local WiFi)

To unlock **Phone Microphone & Phone Webcam** directly on your local WiFi/hotspot without any external tunnel:

1. Generate a local TLS certificate once (saved into gitignored `certs/`):
   ```powershell
   python software/tools/generate_cert.py --ip 192.168.137.1
   ```
2. Set the cert paths in `.env` (or pass via CLI flags):
   ```env
   SSL_CERT_FILE=certs/cert.pem
   SSL_KEY_FILE=certs/key.pem
   ```
3. Launch FastAPI — it automatically binds HTTPS on `https://0.0.0.0:8080`:
   ```powershell
   uvicorn app.api.main:app --app-dir software/backend --host 0.0.0.0 --port 8080 --ssl-keyfile certs/key.pem --ssl-certfile certs/cert.pem
   ```
4. Open `https://192.168.137.1:8080` on the phone:
   - Because it is a self-signed certificate, Chrome/Safari shows a one-time *"Connection is not private"* warning → tap **Advanced → Proceed**.
   - Phone microphone and camera now stream directly over secure `wss://` to your laptop!

### Two-Phone Setup (Phone A = Camera on Robot, Phone B = Mic & Controller)
ROVA natively supports splitting camera and controls across two separate phones (or a phone + laptop) at the same time:
1. **Phone A (Mounted on the Robot's Head/Chest):**
   - Open `https://<LAPTOP_IP>:8080` (or the remote tunnel URL).
   - Tap **`Cam`** (and optionally flip to rear camera).
   - Open the Audio drawer (`Sliders` icon) → tap **`Mute Phone`** under **This Device** so Phone A stays silent and causes zero echo *(or leave it unmuted if you want Phone A to act as an onboard speaker!)*.
   - Do **not** turn on Mic on Phone A.
2. **Phone B (Controller in Your Hand — or Your Remote Laptop):**
   - Open the same URL.
   - You immediately see Phone A's live camera preview right inside **Live Studio**!
   - Tap **`Start Live`** to talk using Phone B's microphone, tap **`Vision`** for continuous 1 FPS AI vision, or tap **`Look`** anytime to send Phone A's current frame to Gemini!

---

## 4. Option B — Trusted HTTPS & Remote Control From Far Away

Because you are **far from your brothers**, a lightweight HTTPS tunnel solves **two problems at once**:
1. Gives your brothers' phone a **real trusted `https://...` URL** (zero browser certificate warnings!).
2. Lets **you open that exact same URL from another city** to see ROVA's live camera, inspect telemetry & tool logs, talk through ROVA's speaker, and help them debug before demo day!

```mermaid
flowchart LR
    You["You (Remote / Far Away)\nBrowser on https://..."] -->|Trusted HTTPS + API Token| Tunnel["Cloudflare Tunnel\nor Tailscale"]
    Phone["Brother's Phone\nBrowser on https://..."] -->|Trusted HTTPS + API Token| Tunnel
    Tunnel -->|Forwards to localhost:8080| Laptop["Brother's Demo Laptop\nFastAPI + Gemini Live (:8080)"]
    Laptop <-->|Local WiFi TCP :4000 / :4001| Robot["Physical ROVA Robot\n(ESP32 #1 & #2)"]
```

### ⚠️ Mandatory Security Step Before Using Any Public Tunnel
Set a strong password/token in `.env` **before** opening a tunnel so strangers cannot drive the robot:
```env
ROVA_API_TOKEN=pick-a-long-random-secret-here
```
When `ROVA_API_TOKEN` is set, the React dashboard prompts once for the access token (stored in browser `sessionStorage`) and attaches it to all REST requests and WebSocket handshakes.

### Method 1: Cloudflare Quick Tunnel (Fastest — Zero Account Required)
On your brothers' laptop (while FastAPI is running on `http://localhost:8080`):
```powershell
cloudflared tunnel --url http://localhost:8080
```
- Prints a live trusted URL like `https://random-words.trycloudflare.com`.
- Share that URL + your `ROVA_API_TOKEN` with you and the demo phone!
- Close the terminal when done to shut the tunnel off instantly.

### Method 2: Tailscale (Best for Ongoing Private Collaboration)
- Install [Tailscale](https://tailscale.com/) on both your laptop and your brothers' demo laptop (free personal account).
- Your two laptops join a private encrypted mesh VPN — only authorized devices can reach the robot, and `tailscale serve https / http://localhost:8080` provides a clean private `https://<machine-name>.ts.net` URL with trusted certificates!

---

## 5. Firewall Ports Checklist (Demo Laptop)

| Port | Protocol | Needed For |
|------|----------|------------|
| `8080` | TCP (HTTP/HTTPS + WS) | Web Dashboard (Laptop, Phone on LAN, or local tunnel target) |
| `4000` | TCP | ESP32 #1 (`chassis_audio.ino`) — Motors & I2S Audio |
| `4001` | TCP | ESP32 #2 (`arm_controller.ino`) — PCA9685 8-DOF Arms |
| *(Outbound 443)* | HTTPS/WSS | Outbound connection from Demo Laptop to Google Gemini Live API |
