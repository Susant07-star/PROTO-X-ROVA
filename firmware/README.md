# ROVA ESP32 Firmware

This directory contains all Arduino C++ firmware sketches for the **PROTO-X-ROVA** physical robot. Every sketch folder name matches its `.ino` filename so it can be opened directly in **Arduino IDE 2.x**.

## Sketches

| Folder | Target Board | TCP Port | Responsibility |
|--------|--------------|----------|----------------|
| [`chassis_audio/`](chassis_audio/chassis_audio.ino) | ESP32 DevKit V1 (#1) | `4000` | 4WD BTS7960 motor PWM control, INMP441 I2S microphone capture, MAX98357A I2S speaker playback, internal temp telemetry |
| [`arm_controller/`](arm_controller/arm_controller.ino) | ESP32 DevKit V1 (#2) | `4001` | PCA9685 I2C 8-servo smooth non-blocking dual-arm controller, internal temp telemetry |
| [`camera_webserver/`](camera_webserver/camera_webserver.ino) | ESP32-CAM (AI-Thinker) | HTTP `80`/`81` | Optional onboard MJPEG camera streamer (alternative to a smartphone IP Webcam) |
| [`tests/motor_test/`](tests/motor_test/motor_test.ino) | ESP32 DevKit V1 (#1) | — | Standalone BTS7960 motor direction & wiring smoke test (no WiFi required) |

## Quick Links

- [Hardware Wiring Guide](../docs/hardware/wiring-guide.md)
- [Firmware Flashing & Calibration Guide](../docs/hardware/firmware-flashing.md)
- [ESP32 TCP Protocol Reference](../docs/api-and-protocols.md)
