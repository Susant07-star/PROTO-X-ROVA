#pragma once

// Copy this file to "secrets.h" in this same folder before flashing ESP32 #1.
// "secrets.h" is listed in .gitignore so your WiFi password is never committed.

#define ROVA_WIFI_SSID      "YOUR_2_4GHZ_WIFI_SSID"
#define ROVA_WIFI_PASSWORD  "YOUR_WIFI_PASSWORD"

// IPv4 address of the laptop running the ROVA FastAPI server
// (run `ipconfig` on Windows; Windows Mobile Hotspot is usually 192.168.137.1)
#define ROVA_SERVER_IP      "192.168.137.1"
#define ROVA_CHASSIS_PORT   4000

// Set to 1 ONLY if an active-LOW IR obstacle sensor is wired to GPIO 35.
// Keep 0 if no sensor is attached (GPIO 35 has no internal pull-up and floats).
#define ENABLE_IR_OBSTACLE_SENSOR 0
