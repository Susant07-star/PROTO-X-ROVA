# 🚀 ROVA Field Guide — Hardware Bring-Up, Servo Mounting, 2-Phone Camera & Remote Cloudflare Access

This is the all-in-one, step-by-step playbook for setting up, calibrating, and testing the physical **PROTO-X-ROVA v2** robot — covering **local hosting**, **servo degree mounting**, **2-phone camera + mic controls**, and **remote control from far away via Cloudflare Tunnel**.

---

## 1. How Hosting Works (No Separate Cloud Frontend Needed!)

You do **not** need Vercel, Netlify, or any external web host:
- The **local laptop sitting next to the robot** runs **one single server** (`FastAPI` on port `8080`) that hosts **BOTH**:
  1. The Python AI + ESP32 control backend (`/api/*`, `/ws/live`, `/ws/telemetry`, `/video_feed`), **AND**
  2. The compiled React + Tailwind mobile/desktop website (`software/frontend/dist/`).
- This server **must** run on the local laptop near the robot so **ESP32 #1** (`TCP :4000`) and **ESP32 #2** (`TCP :4001`) can connect over low-latency 2.4 GHz local WiFi.

---

## 2. One-Time Laptop Setup (Windows)

Open PowerShell inside the `PROTO-X-ROVA` folder:

```powershell
git pull
.\scripts\setup.ps1
```

Then open `.env` in the repository root and verify:
```env
# Put 1 or MULTIPLE comma-separated Gemini API keys for automatic rate-limit failover!
GEMINI_API_KEY=AIzaKey1,AIzaKey2,AIzaKey3
GEMINI_LIVE_MODEL=gemini-4-live
# Fallback Live models tried automatically ONLY if ALL API keys fail on GEMINI_LIVE_MODEL
GEMINI_FALLBACK_MODELS=gemini-live-1,gemini-4-live
ROVA_MODE=hybrid
AUDIO_INPUT=browser
AUDIO_OUTPUT=both
# Set a secret token BEFORE sharing a Cloudflare Tunnel link!
ROVA_API_TOKEN=pick-a-strong-secret-password
```
> [!TIP]
> **Automatic Rate-Limit Failover & Context Carry-Over:**
> If Key #1 hits a rate limit (`429`) or error, ROVA automatically switches to Key #2 → Key #3 on `gemini-4-live` while carrying over your recent conversation & tool history into the new session. Only if **every** API key fails on `gemini-4-live` does ROVA automatically fall back to the next model in `GEMINI_FALLBACK_MODELS` (`gemini-live-1`, etc.) — still keeping your conversation context!

---

## 3. CRITICAL: How to Mount Arm Servos at the Exact Right Degree

> [!CAUTION]
> **NEVER bolt the arm links or plastic servo horns onto the servo shafts before homing the servos!**
> A new servo shaft can be resting at any random angle between `0°` and `180°`. If you bolt the arm on first and later send `90°`, the servo will slam into the body and strip its gears.

### Step-by-Step Pre-Mount Homing Procedure
1. **Keep all 8 arm brackets / servo horns DETACHED** from the servo shafts (shafts must be free to spin without hitting anything).
2. Wire ESP32 #2 + PCA9685 + all 8 servos following [`docs/hardware/wiring-guide.md`](hardware/wiring-guide.md).
3. Inside `firmware/arm_controller/`, copy **`secrets.example.h`** → **`secrets.h`** and enter your 2.4 GHz WiFi/Hotspot SSID, password, and laptop IPv4 (`ipconfig` → usually `192.168.137.1`).
4. Flash [`firmware/arm_controller/arm_controller.ino`](../firmware/arm_controller/arm_controller.ino) to **ESP32 #2** using Arduino IDE 2.x (**ESP32 Core v3.x** + `Adafruit PWM Servo Driver Library`).
5. Make sure the main ROVA server is **stopped** (so TCP port `4001` is free), then run:
   ```powershell
   .\.venv\Scripts\python.exe software/tools/arm_calibration.py
   ```
6. Power **ON** ESP32 #2 + the 5V Servo Buck Converter and wait for `[OK] ESP32 #2 connected`.
7. Type **`home`** and press Enter:
   ```text
   Command > home
   ```
   All 8 servo shafts rotate one-by-one to their exact neutral mounting degrees and lock in place!

### Exact 8-DOF Servo Channel, Home Degree & Mirroring Map

> [!IMPORTANT]
> **Left and Right arms are physically MIRRORED**, and **Right Elbow is on Channel `9`** (NOT Channel 3)!
> **Grippers (`LG`/`RG`) are hard-clamped to `0–45°`** in firmware, backend, calibration tool, and UI so the 3D-printed SG90 jaws never stall.

| Joint | PCA9685 Ch | `home` Degree | Safe Range | Direction Rule | Neutral Pose When Bolting Horn On |
|-------|------------|---------------|------------|----------------|-----------------------------------|
| `LS` Left Shoulder | **Ch 0** | **`90°`** | `0–180°` | `0°` = UP/forward, `90°` = down, `180°` = BACKWARD | Left upper arm hanging **straight down** |
| `LE` Left Elbow | **Ch 1** | **`0°`** | `0–180°` | `0°` = straight, `90–180°` = bent inward/up | Left forearm **straight down** |
| `RS` Right Shoulder | **Ch 2** | **`90°`** | `0–180°` | **MIRRORED:** `180°` = UP/forward, `90°` = down, `0°` = BACKWARD | Right upper arm hanging **straight down** |
| `RE` Right Elbow | **Ch 9** | **`180°`** | `0–180°` | **MIRRORED:** `180°` = straight, `90–0°` = bent inward/up | Right forearm **straight down** |
| `LW` Left Wrist | **Ch 4** | **`90°`** | `0–180°` | `90°` = centered | Left wrist **flat / centered** |
| `LG` Left Gripper | **Ch 5** | **`45°`** | **`0–45°`** | `0°` = closed, `45°` = open | Left gripper **open** |
| `RW` Right Wrist | **Ch 6** | **`90°`** | `0–180°` | `90°` = centered | Right wrist **flat / centered** |
| `RG` Right Gripper | **Ch 7** | **`45°`** | **`0–45°`** | `0°` = closed, `45°` = open | Right gripper **open** |

8. **Now bolt the horns & arm links onto the shafts** in the matching neutral poses above.
9. Test small `±10–20°` movements before closing `arm_calibration.py`:
   ```text
   Command > LS:100
   Command > LS:90
   Command > LE:20
   Command > LE:0
   Command > RE:160
   Command > RE:180
   Command > LG:20
   Command > LG:45
   ```
   - Stop immediately if any servo buzzes or hits plastic!
   - Type `exit` when done so port `4001` is free for the main ROVA server.

---

## 4. Step-by-Step Actual Hardware Bring-Up Order

1. **Create a 2.4 GHz Network:** Turn on **Windows Mobile Hotspot (2.4 GHz band)** on the demo laptop (sharing internet from Ethernet or USB tethering). Laptop IP is usually `192.168.137.1` (confirm with `ipconfig`).
2. **Wheel Motor Smoke Test (Lift wheels off the ground!):**
   - Turn **OFF** the 12V battery before plugging USB into ESP32 #1. *(If upload fails while wired, temporarily unplug `GPIO 12`, upload, then reconnect.)*
   - Flash [`firmware/tests/motor_test/motor_test.ino`](../firmware/tests/motor_test/motor_test.ino) to **ESP32 #1**.
   - Power **ON** 12V battery and verify Left Fwd → Left Back → Right Fwd → Right Back → All Fwd. Swap `M+`/`M−` on any reversed side.
3. **Flash Chassis + Speaker Firmware (ESP32 #1):**
   - Copy `firmware/chassis_audio/secrets.example.h` → `secrets.h` and fill in your 2.4 GHz SSID, password, and laptop IPv4 (`ROVA_CHASSIS_PORT 4000`). Leave `ENABLE_IR_OBSTACLE_SENSOR 0` unless an IR sensor is physically wired to `GPIO 35`.
   - Upload [`firmware/chassis_audio/chassis_audio.ino`](../firmware/chassis_audio/chassis_audio.ino). *(Note: runs speaker TX-only — no robot microphone is used!)*
4. **Flash & Calibrate Arms (ESP32 #2):** Follow Section 3 above.
5. **Start the ROVA Server (with Local HTTPS for phones):**
   ```powershell
   .\scripts\start.ps1 -Https
   ```
   *(Use `.\scripts\start.ps1` without `-Https` if you are using Cloudflare Tunnel instead.)*
6. **Power On the Robot & Verify:**
   - ESP32 #1 plays a **440 Hz startup beep** on TCP `:4000`.
   - ESP32 #2 connects on TCP `:4001`.
   - In the web dashboard header, mode badges turn green (`Hardware`, ESP32 #1 & #2 temps live).
   - Tap red **E-STOP** first to verify instant stop, then test short D-pad nudges, then **Wave**!

---

## 5. Configuring Camera, Mic & Two Separate Phones

Mobile Chrome/Safari require **HTTPS** to access phone microphone and camera on WiFi. Starting with `.\scripts\start.ps1 -Https` prints your LAN URL (e.g. `https://192.168.137.1:8080`). On your phone, accept the one-time self-signed warning (**Advanced → Proceed**).

### Mode A — Two Separate Phones (Recommended for Live Demos!)
- **Phone A (Mounted on the Robot — Camera Only):**
  1. Open `https://<LAPTOP_IP>:8080` (or the Cloudflare URL below).
  2. Tap **`Cam`** (tap the flip icon to use the rear camera).
  3. Tap the **Audio Settings (`Sliders`)** icon → under **This Device**, tap **`Mute Phone`** so Phone A doesn't cause echo *(or leave **Audio On** if you want Phone A to act as the robot's onboard speaker)*.
  4. Leave **`Mic`** OFF on Phone A.
- **Phone B (In Your Hand — Mic & Controller):**
  1. Open the exact same URL.
  2. **Phone A's live video automatically appears** in your Live Studio!
  3. Tap **`Start Live`** to talk using Phone B's microphone.
  4. Tap **`Vision`** to stream Phone A's camera to Gemini at ~1 FPS, or tap **`Look`** anytime for a 1-frame snapshot.
  5. Note: When the robot drives or moves its arms, speech automatically ducks off ESP32 #1 and plays on the Phone speaker to prevent ESP32 overload.

### Mode B — Single Phone or Laptop
- Open the dashboard URL, tap **`Start Live`** (enables mic), and tap **`Cam`** (automatically enables both camera preview and Live Vision!).

### Mode C — Optional ESP32-CAM
- Copy `firmware/camera_webserver/secrets.example.h` → `secrets.h`, flash [`firmware/camera_webserver/camera_webserver.ino`](../firmware/camera_webserver/camera_webserver.ino), and set `CAMERA_SOURCE=http://<ESP32_CAM_IP>:81/stream` in `.env`.

---

## 6. Remote Control From Far Away (Cloudflare Tunnel)

If you are in another city and want to see Phone A's live camera, talk through ROVA, drive/move the arms, and help debug live:

### Step 1 — Protect the Robot with a Token (Mandatory!)
On the laptop next to the robot, set `ROVA_API_TOKEN` in `.env`:
```env
ROVA_API_TOKEN=pick-a-long-random-secret
```

### Step 2 — Start ROVA Locally (HTTP)
```powershell
.\scripts\start.ps1
```

### Step 3 — Start Cloudflare Quick Tunnel (Free, Zero Account Needed)
Install `cloudflared` once on the laptop (Windows):
```powershell
winget install --id Cloudflare.cloudflared
```
Open a **second** PowerShell window on the laptop and run:
```powershell
cloudflared tunnel --url http://localhost:8080
```
- Cloudflare prints a real, trusted HTTPS URL like:
  `https://random-words-here.trycloudflare.com`
- **Zero browser certificate warnings** on phones!
- Send that URL + your `ROVA_API_TOKEN` to the remote operator (and/or Phone A & Phone B).
- Anyone opening the link enters the token once and has full live camera, voice, D-pad, 8-DOF arm, and E-STOP control.
- Close the `cloudflared` terminal whenever you are finished to immediately shut off remote access.

*(Alternative for permanent private access: install [Tailscale](https://tailscale.com/) on both laptops and run `tailscale serve https / http://localhost:8080`.)*

---

## 7. Quick Troubleshooting

| Symptom | Fix |
|---------|-----|
| ESP32 #1 fails to flash over USB | Turn OFF 12V battery; temporarily unplug `GPIO 12` during upload, then reconnect. |
| Phone says mic/camera blocked | Open `https://...` (start with `.\scripts\start.ps1 -Https` or use the Cloudflare `https://` URL). |
| `Address already in use` on `:8080` or `:4000` | Another ROVA server or `arm_calibration.py` is still running — close it first, or pass `-Port 8081` to `start.ps1`. |
| ESP32 #1 falsely reports `BLOCKED` | Check `firmware/chassis_audio/secrets.h`: keep `#define ENABLE_IR_OBSTACLE_SENSOR 0` when no IR sensor is attached to `GPIO 35`. |
| One arm moves backward when asked to raise both | Ensure you restarted the server after `git pull` so the mirrored arm kinematics prompts (`LS` vs `RS`) are loaded. |
