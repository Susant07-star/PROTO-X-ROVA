#pragma once

// Copy this file to "secrets.h" in this same folder before flashing ESP32 #2.
// "secrets.h" is listed in .gitignore so your WiFi password is never committed.

#define ROVA_WIFI_SSID      "YOUR_2_4GHZ_WIFI_SSID"
#define ROVA_WIFI_PASSWORD  "YOUR_WIFI_PASSWORD"

// IPv4 address of the laptop running the ROVA FastAPI server
// (run `ipconfig` on Windows; Windows Mobile Hotspot is usually 192.168.137.1)
#define ROVA_SERVER_IP      "192.168.137.1"
#define ROVA_ARMS_PORT      4001
