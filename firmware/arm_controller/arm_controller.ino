#include <Adafruit_PWMServoDriver.h>
#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>

// Network configuration:
// Copy secrets.example.h -> secrets.h and fill in your WiFi + laptop IPv4.
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#warning "Using secrets.example.h defaults — copy it to secrets.h with your real WiFi & laptop IP!"
#endif

#ifndef ROVA_ARMS_PORT
#define ROVA_ARMS_PORT 4001
#endif

const char *ssid = ROVA_WIFI_SSID;
const char *password = ROVA_WIFI_PASSWORD;
const char *host = ROVA_SERVER_IP;
const int port = ROVA_ARMS_PORT;

// --- PCA9685 CONFIG ---
#define SDA_PIN 21
#define SCL_PIN 22
Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver();

// --- SERVO PORTS (PCA9685 Channels) ---
#define PORT_LS 0 // Left Shoulder
#define PORT_LE 1 // Left Elbow
#define PORT_RS 2 // Right Shoulder
#define PORT_RE 9 // Right Elbow (Channel 9 — NOT Channel 3!)
#define PORT_LW 4 // Left Wrist
#define PORT_LG 5 // Left Gripper
#define PORT_RW 6 // Right Wrist
#define PORT_RG 7 // Right Gripper

// --- PULSE SETTINGS ---
// 150 (approx 0 deg) to 500 (approx 180 deg) at 50 Hz
#define SERVOMIN 150
#define SERVOMAX 500

// --- PULSE SCALES VS. STRICT SAFETY LIMITS ---
// Keep pulse scaling identical to calibrated SG90/MG996R servo travel, while
// strictly clamping LG/RG target angles to 0..45 deg so grippers never stall!
#define STANDARD_PULSE_MAX 180
#define GRIPPER_PULSE_MAX 100

#define STANDARD_SAFE_LIMIT 180
#define GRIPPER_SAFE_LIMIT 45

WiFiClient client;

// --- NON-BLOCKING SERVO STRUCTURE ---
struct ServoState {
  int channel;
  int currentPos;
  int targetPos;
  int pulseMaxAngle; // Calibration scale for angleToPulse()
  int safeMaxAngle;  // Hard firmware angle clamp
  unsigned long lastUpdate;
  int speedDelay;    // ms per degree (lower = faster)
  bool hasOutput;    // Stays false on boot so servos start limp (safe!)
};

// Neutral home reference positions (Arms start LIMP until first command)
ServoState sLS = {PORT_LS, 90, 90, STANDARD_PULSE_MAX, STANDARD_SAFE_LIMIT, 0, 10, false};
ServoState sLE = {PORT_LE, 0, 0, STANDARD_PULSE_MAX, STANDARD_SAFE_LIMIT, 0, 15, false};
ServoState sRS = {PORT_RS, 90, 90, STANDARD_PULSE_MAX, STANDARD_SAFE_LIMIT, 0, 10, false};
ServoState sRE = {PORT_RE, 180, 180, STANDARD_PULSE_MAX, STANDARD_SAFE_LIMIT, 0, 15, false};
ServoState sLW = {PORT_LW, 90, 90, STANDARD_PULSE_MAX, STANDARD_SAFE_LIMIT, 0, 10, false};
ServoState sLG = {PORT_LG, 45, 45, GRIPPER_PULSE_MAX, GRIPPER_SAFE_LIMIT, 0, 10, false};
ServoState sRW = {PORT_RW, 90, 90, STANDARD_PULSE_MAX, STANDARD_SAFE_LIMIT, 0, 10, false};
ServoState sRG = {PORT_RG, 45, 45, GRIPPER_PULSE_MAX, GRIPPER_SAFE_LIMIT, 0, 10, false};

int angleToPulse(int angle, int pulseMaxAngle) {
  return map(angle, 0, pulseMaxAngle, SERVOMIN, SERVOMAX);
}

void writeServoNow(ServoState &s, int angle) {
  if (angle < 0)
    angle = 0;
  if (angle > s.safeMaxAngle)
    angle = s.safeMaxAngle;
  s.currentPos = angle;
  s.hasOutput = true;
  pwm.setPWM(s.channel, 0, angleToPulse(s.currentPos, s.pulseMaxAngle));
}

void setServoTarget(ServoState &s, int val) {
  if (val < 0)
    val = 0;
  if (val > s.safeMaxAngle) {
    Serial.printf("CLAMP Ch%d: %d -> %d\n", s.channel, val, s.safeMaxAngle);
    val = s.safeMaxAngle;
  }
  s.targetPos = val;

  // If the servo has never energized yet and the commanded target equals its
  // home reference angle (e.g. during pre-mount calibration `home`), engage it!
  if (!s.hasOutput && s.currentPos == s.targetPos) {
    writeServoNow(s, s.targetPos);
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);

  Wire.begin(SDA_PIN, SCL_PIN);
  pwm.begin();
  pwm.setOscillatorFrequency(27000000);
  pwm.setPWMFreq(50);

  // Power-on auto-homing stays DISABLED by design so servos boot limp and
  // cannot collide with the chassis before the brain or calibration tool connects.
  Serial.println("ROVA Arms v2 Ready (Servos limp on boot for safety)");

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi Connected!");
  Serial.print("ESP32 #2 IP: ");
  Serial.println(WiFi.localIP());
}

// --- SMOOTH NON-BLOCKING STEPPER ---
void updateServo(ServoState &s) {
  if (s.currentPos == s.targetPos)
    return;

  if (millis() - s.lastUpdate >= (unsigned long)s.speedDelay) {
    s.lastUpdate = millis();

    int nextPos = s.currentPos;
    if (nextPos < s.targetPos)
      nextPos++;
    else
      nextPos--;

    writeServoNow(s, nextPos);
  }
}

void parseCommand(String cmd) {
  int sep = cmd.indexOf(':');
  if (sep == -1)
    return;
  String part = cmd.substring(0, sep);
  part.trim();
  part.toUpperCase();
  int val = cmd.substring(sep + 1).toInt();

  if (part == "LS")
    setServoTarget(sLS, val);
  else if (part == "LE")
    setServoTarget(sLE, val);
  else if (part == "RS")
    setServoTarget(sRS, val);
  else if (part == "RE")
    setServoTarget(sRE, val);
  else if (part == "LW")
    setServoTarget(sLW, val);
  else if (part == "LG")
    setServoTarget(sLG, val);
  else if (part == "RW")
    setServoTarget(sRW, val);
  else if (part == "RG")
    setServoTarget(sRG, val);
}

void loop() {
  // 1. UPDATE ALL 8 SERVOS SMOOTHLY
  updateServo(sLS);
  updateServo(sLE);
  updateServo(sRS);
  updateServo(sRE);
  updateServo(sLW);
  updateServo(sLG);
  updateServo(sRW);
  updateServo(sRG);

  // 2. NETWORK HANDLER (Non-blocking reconnect every 2s)
  if (WiFi.status() != WL_CONNECTED) {
    static unsigned long lastWifiRetry = 0;
    if (millis() - lastWifiRetry > 3000) {
      lastWifiRetry = millis();
      WiFi.reconnect();
    }
    return;
  }

  if (!client.connected()) {
    static unsigned long lastReconnect = 0;
    if (millis() - lastReconnect > 2000) {
      lastReconnect = millis();
      if (client.connect(host, port)) {
        client.setNoDelay(true);
        client.setTimeout(50);
        client.println("ARMS_V2_READY");
        Serial.println("Connected to ROVA Brain (:4001)");
      }
    }
    return;
  }

  // 3. READ COMMANDS (<JOINT>:<ANGLE>\n)
  while (client.available()) {
    String line = client.readStringUntil('\n');
    line.trim();
    if (line.length() > 0) {
      Serial.println("Cmd: " + line);
      parseCommand(line);
    }
  }

  // 4. TELEMETRY (Send ESP32 internal temp every 5s)
  static unsigned long lastTemp = 0;
  if (millis() - lastTemp > 5000) {
    lastTemp = millis();
    if (client.connected()) {
      float temp = temperatureRead();
      client.println("TEMP:" + String(temp, 1));
    }
  }
}
