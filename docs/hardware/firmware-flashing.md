# 🔧 Firmware Flashing, Servo Pre-Mount Homing & Calibration Guide

Step-by-step instructions to compile, flash, safely mount arm servos at the exact right degrees, and calibrate all ESP32 microcontrollers in **PROTO-X-ROVA v2**.

---

## 1. Arduino IDE Setup (One-Time)

1. Install **Arduino IDE 2.x** from [arduino.cc/en/software](https://www.arduino.cc/en/software).
2. Add ESP32 Board Support:
   - Open **File → Preferences**.
   - Add this URL to **Additional Boards Manager URLs**:
     ```text
     https://espressif.github.io/arduino-esp32/package_esp32_index.json
     ```
   - Open **Tools → Board → Boards Manager**, search **`esp32`**, and install **`esp32` by Espressif Systems (v3.x)**!
     > [!IMPORTANT]
     > **ESP32 Core v3.x is required** because `chassis_audio.ino` and `motor_test.ino` use the v3 `ledcAttach(pin, freq, bits)` PWM API.
3. Install Required Arduino Library (**Sketch → Include Library → Manage Libraries**):
   - **`Adafruit PWM Servo Driver Library`** *(required for `arm_controller.ino`)*
   - *(Note: `driver/i2s.h`, `WiFi.h`, `Wire.h`, and `esp_camera.h` are built into the ESP32 core.)*

---

## 2. Step 1 — Motor Hardware Smoke Test (Before WiFi!)

Always validate your BTS7960 wiring in isolation first:
1. **Lift the robot's wheels off the ground** (place the chassis on a stand/box!).
2. Turn **OFF** the 12V battery switch before plugging USB into ESP32 #1.
   *(If ESP32 #1 fails to upload while wired, temporarily unplug the `GPIO 12` jumper during upload, then plug it back in.)*
3. Open [`firmware/tests/motor_test/motor_test.ino`](../../firmware/tests/motor_test/motor_test.ino) in Arduino IDE.
4. Select **Board:** `DOIT ESP32 DEVKIT V1` (or `ESP32 Dev Module`) and your **COM Port**, then upload.
5. Turn **ON** the 12V battery and watch **Serial Monitor (`115200 baud`)**:
   - Confirm: Left Forward → Left Backward → Right Forward → Right Backward → All Forward.
   - If either side turns backward, swap `M+` and `M−` on that BTS7960 driver.

---

## 3. Step 2 — Flash ESP32 #1 (Chassis & Speaker)

*(No robot microphone wiring is needed — `chassis_audio.ino` runs I2S TX-only for the MAX98357A speaker while voice input uses your phone/laptop mic.)*

1. Inside [`firmware/chassis_audio/`](../../firmware/chassis_audio/), copy **`secrets.example.h`** to **`secrets.h`** *(gitignored)* and fill in your 2.4 GHz WiFi/Hotspot name, password, and laptop IPv4 (`ipconfig` → usually `192.168.137.1`):
   ```cpp
   #define ROVA_WIFI_SSID      "YOUR_2_4GHZ_WIFI_SSID"
   #define ROVA_WIFI_PASSWORD  "YOUR_WIFI_PASSWORD"
   #define ROVA_SERVER_IP      "192.168.137.1"
   #define ROVA_CHASSIS_PORT   4000
   #define ENABLE_IR_OBSTACLE_SENSOR 0 // Change to 1 ONLY if IR sensor is wired to GPIO 35
   ```
2. Open [`firmware/chassis_audio/chassis_audio.ino`](../../firmware/chassis_audio/chassis_audio.ino) and upload to **ESP32 #1**.
3. Open Serial Monitor (`115200 baud`):
   - Confirm `WiFi connected!` and `Connected to ROVA server!` once the Python server is running.
   - You should hear a **440 Hz startup beep** from the speaker on TCP connect.
   - Built-in safety: motors automatically stop on WiFi/TCP disconnect or if a hold command exceeds `10.5s`.

---

## 4. Step 3 — Flash ESP32 #2 (8-DOF Arm Controller)

1. Inside [`firmware/arm_controller/`](../../firmware/arm_controller/), copy **`secrets.example.h`** to **`secrets.h`** *(gitignored)* and enter the same 2.4 GHz WiFi credentials + laptop IPv4 (`ROVA_ARMS_PORT 4001`).
2. Open [`firmware/arm_controller/arm_controller.ino`](../../firmware/arm_controller/arm_controller.ino) and upload to **ESP32 #2**.
   - **Boot Safety:** Power-on auto-homing is intentionally disabled so servos stay limp on boot and cannot smash into the chassis.
   - **Firmware Gripper Protection:** `LG` and `RG` are hard-clamped to **`0–45°`** in firmware (matching the backend & UI).

---

## 5. Step 4 — How to Mount Arm Servos at the Exact Right Degree (DO THIS FIRST!)

> [!CAUTION]
> **NEVER bolt the arm links or servo horns onto the servo shafts before homing the servos!**
> A brand-new servo shaft could be sitting anywhere between `0°` and `180°`. If you bolt an arm on first and later send `90°`, the servo will slam into the robot's frame and strip its gears.

### Exact Pre-Mount Procedure (Zero Guesswork!)
1. **Keep the mechanical arm links & plastic horns DETACHED** from all 8 servo shafts (or unscrew the center screw and pull the horn off each servo).
2. Wire all 8 servos into their exact PCA9685 channels (**note Right Elbow = Ch `9`!**):

   | Joint | PCA9685 Ch | Home Degree | Neutral Mechanical Pose When Bolting Horn On |
   |-------|------------|-------------|----------------------------------------------|
   | `LS` Left Shoulder | **Ch 0** | **`90°`** | Left upper arm hanging **straight down** at robot's side |
   | `LE` Left Elbow | **Ch 1** | **`0°`** | Left forearm **straight down** (fully extended) |
   | `RS` Right Shoulder | **Ch 2** | **`90°`** | Right upper arm hanging **straight down** at robot's side |
   | `RE` Right Elbow | **Ch 9** | **`180°`** | Right forearm **straight down** (mirrored opposite of `LE`!) |
   | `LW` Left Wrist | **Ch 4** | **`90°`** | Left wrist **centered / flat** |
   | `LG` Left Gripper | **Ch 5** | **`45°`** | Left gripper **open** (`0°` = closed, **`45°` MAX**!) |
   | `RW` Right Wrist | **Ch 6** | **`90°`** | Right wrist **centered / flat** |
   | `RG` Right Gripper | **Ch 7** | **`45°`** | Right gripper **open** (`0°` = closed, **`45°` MAX**!) |

3. Make sure the main ROVA server is **stopped** (so port `4001` is free), then run the interactive calibration tool on the laptop:
   ```powershell
   .\.venv\Scripts\python.exe software/tools/arm_calibration.py
   ```
4. Power **ON** ESP32 #2 + the 5V Servo Buck Converter and wait for `[OK] ESP32 #2 connected`.
5. Type **`home`** and press Enter:
   ```text
   Command > home
   ```
   Every servo shaft smoothly rotates to its exact home degree (`LS:90`, `LE:0`, `RS:90`, `RE:180`, `LW:90`, `LG:45`, `RW:90`, `RG:45`) and **locks in place**!
6. **Now bolt the horns & arm links onto each servo shaft** in the matching neutral pose from the table above (arms straight down at the sides, wrists centered, grippers open).
7. **Test tiny `±10°` nudges first** before running full gestures:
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
   - Confirm Left Elbow moves **up** when going `0 → 20`, and Right Elbow moves **up** when going `180 → 160`.
   - Stop immediately if any servo buzzes or hits plastic!

---

## 6. Step 5 — Optional ESP32-CAM Module

If you prefer an onboard ESP32-CAM instead of a mounted smartphone:

1. Inside [`firmware/camera_webserver/`](../../firmware/camera_webserver/), copy **`secrets.example.h`** to **`secrets.h`** *(gitignored)* and enter your 2.4 GHz WiFi credentials and static IP octets (default `192.168.137.112`).
2. Verify `board_config.h` has `#define CAMERA_MODEL_AI_THINKER` enabled.
3. Open [`firmware/camera_webserver/camera_webserver.ino`](../../firmware/camera_webserver/camera_webserver.ino) (already configured for fast hardware `PIXFORMAT_JPEG` streaming!).
4. In Arduino IDE **Tools**:
   - **Board:** `AI Thinker ESP32-CAM`
   - **PSRAM:** `Enabled`
   - **Partition Scheme:** `Huge APP (3MB No OTA/1MB SPIFFS)`
5. Upload using the ESP32-CAM-MB USB programmer board, test `http://<ESP32_CAM_IP>:81/stream` in a browser, and set `CAMERA_SOURCE=http://<ESP32_CAM_IP>:81/stream` in `.env`.
