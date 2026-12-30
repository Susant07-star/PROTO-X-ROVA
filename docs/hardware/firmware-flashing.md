# 🔧 Firmware Flashing & Arm Calibration Guide

Step-by-step instructions to compile, flash, and calibrate all ESP32 microcontrollers in **PROTO-X-ROVA**.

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
3. Install Required Arduino Libraries (**Sketch → Include Library → Manage Libraries**):
   - **`Adafruit PWM Servo Driver Library`** *(required for `arm_controller.ino`)*
   - *(Note: `driver/i2s.h`, `WiFi.h`, `Wire.h`, and `esp_camera.h` are built into the ESP32 core.)*

---

## 2. Step 1 — Motor Hardware Smoke Test (Before WiFi!)

Always validate your BTS7960 wiring in isolation first:
1. Lift the robot's wheels off the ground (place chassis on a stand/box!).
2. Open [`firmware/tests/motor_test/motor_test.ino`](../../firmware/tests/motor_test/motor_test.ino) in Arduino IDE.
3. Select **Board:** `DOIT ESP32 DEVKIT V1` (or `ESP32 Dev Module`) and your **COM Port**.
4. Upload and open **Serial Monitor (`115200 baud`)**.
5. Confirm: Left Forward → Left Backward → Right Forward → Right Backward → All Forward.
   - If either side turns backward, swap `M+` and `M−` on that BTS7960 driver.

---

## 3. Step 2 — Flash ESP32 #1 (Chassis & Speaker)

*(Remember: turn OFF the 12V battery switch before plugging USB into the ESP32. If ESP32 #1 fails to flash while wired, temporarily unplug the `GPIO 12` jumper during upload. No robot microphone wiring is needed — voice input uses your phone/laptop mic.)*

1. Open [`firmware/chassis_audio/chassis_audio.ino`](../../firmware/chassis_audio/chassis_audio.ino).
2. Update your network credentials at the top of the sketch:
   ```cpp
   const char *ssid     = "YOUR_2_4GHZ_WIFI_OR_HOTSPOT";
   const char *password = "YOUR_WIFI_PASSWORD";
   const char *serverIP = "192.168.137.1"; // Laptop IPv4 from `ipconfig`
   const int serverPort = 4000;
   ```
3. Upload to **ESP32 #1**.
4. Open Serial Monitor (`115200 baud`):
   - Confirm `WiFi Connected!` and `Connected to Server!` (once the Python backend is running).
   - You should hear a **440 Hz startup tone** from the speaker when TCP connects!

---

## 4. Step 3 — Flash ESP32 #2 (8-DOF Arm Controller) & Calibrate

1. Open [`firmware/arm_controller/arm_controller.ino`](../../firmware/arm_controller/arm_controller.ino).
2. Update your network credentials:
   ```cpp
   const char *ssid     = "YOUR_2_4GHZ_WIFI_OR_HOTSPOT";
   const char *password = "YOUR_WIFI_PASSWORD";
   const char *host     = "192.168.137.1"; // Same laptop IPv4
   const int port       = 4001;
   ```
3. Upload to **ESP32 #2**.
   - **Safety Note:** Power-on auto-homing is intentionally disabled so arms stay limp on boot and cannot smash into the chassis.

### Safe Joint Calibration Tool
Before running AI arm gestures for the first time, calibrate each joint interactively using [`software/tools/arm_calibration.py`](../../software/tools/arm_calibration.py):

1. Stop the main ROVA server (so port `4001` is free).
2. Run:
   ```powershell
   python software/tools/arm_calibration.py
   ```
3. Power on **ESP32 #2** and wait for `✅ Connected by ...`.
4. Send small test angles one joint at a time:
   ```text
   Command > LS:90
   Command > LE:20
   Command > LG:40
   Command > LG:10
   ```
5. Record the safe min/max mechanical limits for your assembly (especially grippers `LG`/`RG` — stop immediately if you hear servo buzzing/stalling!).

---

## 5. Step 4 — Optional ESP32-CAM Module

If you prefer an onboard ESP32-CAM instead of a smartphone IP Webcam:

1. Open [`firmware/camera_webserver/camera_webserver.ino`](../../firmware/camera_webserver/camera_webserver.ino).
2. Verify `board_config.h` has `#define CAMERA_MODEL_AI_THINKER` enabled.
3. Update `ssid`, `password`, and static IP (`192, 168, 137, 112` — adjust subnet to match your router/hotspot).
4. **Important Performance Check:** In `camera_webserver.ino`, switch `config.pixel_format` from `PIXFORMAT_RGB565` to **`PIXFORMAT_JPEG`** for smooth MJPEG streaming.
5. In Arduino IDE **Tools**:
   - **Board:** `AI Thinker ESP32-CAM`
   - **PSRAM:** `Enabled`
   - **Partition Scheme:** `Huge APP (3MB No OTA/1MB SPIFFS)`
6. Upload using the ESP32-CAM-MB USB programmer board, then test `http://<ESP32_CAM_IP>:81/stream` in a browser.
