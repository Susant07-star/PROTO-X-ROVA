#pragma once

// Copy this file to "secrets.h" in this same folder before flashing ESP32-CAM.
// "secrets.h" is listed in .gitignore so your WiFi password is never committed.

#define ROVA_WIFI_SSID      "YOUR_2_4GHZ_WIFI_SSID"
#define ROVA_WIFI_PASSWORD  "YOUR_WIFI_PASSWORD"

// Static IP configuration matching your 2.4 GHz WiFi / Windows Mobile Hotspot
#define ROVA_CAM_IP_1       192
#define ROVA_CAM_IP_2       168
#define ROVA_CAM_IP_3       137
#define ROVA_CAM_IP_4       112

#define ROVA_CAM_GW_1       192
#define ROVA_CAM_GW_2       168
#define ROVA_CAM_GW_3       137
#define ROVA_CAM_GW_4       1
