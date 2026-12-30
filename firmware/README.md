# ROVA ESP32 Firmware (Upload-Ready for ESP32 Arduino Core v3.x)

Every sketch folder below matches its `.ino` filename so you can open it directly in **Arduino IDE 2.x**.

> [!IMPORTANT]
> **One Required Step Before Clicking Upload:**
> Inside the sketch folder you are flashing, copy **`secrets.example.h`** to **`secrets.h`** and put in your **2.4 GHz WiFi/Hotspot name, password, and laptop IPv4** (`ipconfig` → usually `192.168.137.1`).
> *(You do **not** need `secrets.h` for `motor_test.ino`, which runs offline.)*

---

## Which Code Goes Into Which ESP32?

| Target Board | Sketch to Open & Upload | Required Library | TCP Port | Purpose |
|--------------|-------------------------|------------------|----------|---------|
| **ESP32 #1 (Chassis & Speaker)** — *Test First!* | [`tests/motor_test/motor_test.ino`](tests/motor_test/motor_test.ino) | *(Built-in)* | None | Offline BTS7960 wheel wiring & direction smoke test (lift wheels off ground first!) |
| **ESP32 #1 (Chassis & Speaker)** — *Final Firmware* | [`chassis_audio/chassis_audio.ino`](chassis_audio/chassis_audio.ino) | *(Built-in)* | `:4000` | 4WD BTS7960 motor control (`ledcAttach` v3.x), motor disconnect watchdog, MAX98357A I2S speaker playback (TX-only; no robot mic), optional IR sensor (`GPIO 35`), temp telemetry |
| **ESP32 #2 (8-DOF Arms)** — *Final Firmware* | [`arm_controller/arm_controller.ino`](arm_controller/arm_controller.ino) | **`Adafruit PWM Servo Driver Library`** | `:4001` | PCA9685 8-servo smooth controller (**Right Elbow = Ch 9**, `LG`/`RG` clamped `0–45°`, limp on boot for safety), temp telemetry |
| **ESP32-CAM (Optional)** | [`camera_webserver/camera_webserver.ino`](camera_webserver/camera_webserver.ino) | *(Built-in)* | HTTP `:81/stream` | Optional AI-Thinker ESP32-CAM JPEG MJPEG streamer (skip if using a mounted phone camera) |

---

## Arduino IDE Board Settings

- **Board Package:** `esp32` by Espressif Systems **v3.x** (required for `ledcAttach` PWM API!)
- **For ESP32 #1 & #2:** Board = **`DOIT ESP32 DEVKIT V1`** (or `ESP32 Dev Module`), Upload Speed = `115200` / `921600`
- **For Optional ESP32-CAM:** Board = **`AI Thinker ESP32-CAM`**, PSRAM = **`Enabled`**, Partition Scheme = **`Huge APP (3MB No OTA/1MB SPIFFS)`**

> [!TIP]
> Turn **OFF** the 12V battery switch before plugging USB into an ESP32. If ESP32 #1 fails to flash while wired, temporarily unplug the `GPIO 12` jumper during upload, then plug it back in.

## Quick Links

- **[Complete Field Bring-Up, Servo Homing, 2-Phone & Cloudflare Guide](../docs/brother-bringup-and-testing-guide.md)**
- [Hardware Wiring Guide](../docs/hardware/wiring-guide.md)
- [Firmware Flashing & Calibration Guide](../docs/hardware/firmware-flashing.md)
- [ESP32 TCP Protocol Reference](../docs/api-and-protocols.md)
