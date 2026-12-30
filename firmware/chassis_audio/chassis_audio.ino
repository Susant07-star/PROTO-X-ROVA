#include "driver/i2s.h"
#include <Arduino.h>
#include <WiFi.h>
#include <cmath>

// Network & optional sensor configuration:
// Copy secrets.example.h -> secrets.h and fill in your WiFi + laptop IPv4.
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#warning "Using secrets.example.h defaults — copy it to secrets.h with your real WiFi & laptop IP!"
#endif

#ifndef ROVA_CHASSIS_PORT
#define ROVA_CHASSIS_PORT 4000
#endif

#ifndef ENABLE_IR_OBSTACLE_SENSOR
#define ENABLE_IR_OBSTACLE_SENSOR 0
#endif

const char *ssid = ROVA_WIFI_SSID;
const char *password = ROVA_WIFI_PASSWORD;
const char *serverIP = ROVA_SERVER_IP;
const int serverPort = ROVA_CHASSIS_PORT;

WiFiClient client;

// --- MOTOR PINS & PWM (ESP32 Arduino Core v3.x LEDC API) ---
// BTS7960 Left & Right motor drivers
const int L_PWM_LEFT = 13;
const int R_PWM_LEFT = 12;
const int L_PWM_RIGHT = 14;
const int R_PWM_RIGHT = 27;

// Optional active-LOW IR obstacle sensor pin (input-only GPIO 35)
const int IR_OBSTACLE_PIN = 35;

// --- I2S SPEAKER CONFIG (TX-ONLY: MAX98357A Amplifier, No Robot Mic) ---
const i2s_port_t I2S_PORT = I2S_NUM_0;
const int I2S_BCLK_PIN = 26;
const int I2S_LRC_PIN = 22;
const int I2S_DIN_PIN = 25;

// --- SAFETY TIMERS & STATE ---
const int DRIVE_PWM_SPEED = 200;
const unsigned long MOTOR_HOLD_WATCHDOG_MS = 10500UL;
const unsigned long OBSTACLE_REPORT_INTERVAL_MS = 500UL;
const unsigned long TEMP_REPORT_INTERVAL_MS = 5000UL;

bool motorsActive = false;
bool drivingForward = false;
unsigned long motorStopTime = 0;
unsigned long lastMotorCmdMs = 0;
unsigned long lastObstacleReportMs = 0;
unsigned long lastTempReportMs = 0;

void setupMotors() {
  // ESP32 Core v3.x API: ledcAttach(pin, frequency_hz, resolution_bits)
  ledcAttach(L_PWM_LEFT, 1000, 8);
  ledcAttach(R_PWM_LEFT, 1000, 8);
  ledcAttach(L_PWM_RIGHT, 1000, 8);
  ledcAttach(R_PWM_RIGHT, 1000, 8);

  ledcWrite(L_PWM_LEFT, 0);
  ledcWrite(R_PWM_LEFT, 0);
  ledcWrite(L_PWM_RIGHT, 0);
  ledcWrite(R_PWM_RIGHT, 0);

  Serial.println("Motors initialized (LEDC Core v3.x)");
}

void setMotors(int leftSpeed, int rightSpeed) {
  motorsActive = (leftSpeed != 0 || rightSpeed != 0);
  drivingForward = (leftSpeed > 0 && rightSpeed > 0);
  Serial.printf("MOTOR L=%d R=%d\n", leftSpeed, rightSpeed);

  // LEFT MOTOR
  if (leftSpeed > 0) {
    ledcWrite(L_PWM_LEFT, leftSpeed);
    ledcWrite(R_PWM_LEFT, 0);
  } else if (leftSpeed < 0) {
    ledcWrite(L_PWM_LEFT, 0);
    ledcWrite(R_PWM_LEFT, -leftSpeed);
  } else {
    ledcWrite(L_PWM_LEFT, 0);
    ledcWrite(R_PWM_LEFT, 0);
  }

  // RIGHT MOTOR
  if (rightSpeed > 0) {
    ledcWrite(L_PWM_RIGHT, rightSpeed);
    ledcWrite(R_PWM_RIGHT, 0);
  } else if (rightSpeed < 0) {
    ledcWrite(L_PWM_RIGHT, 0);
    ledcWrite(R_PWM_RIGHT, -rightSpeed);
  } else {
    ledcWrite(L_PWM_RIGHT, 0);
    ledcWrite(R_PWM_RIGHT, 0);
  }
}

void stopMotorsSafely(const char *reason) {
  if (motorsActive || motorStopTime > 0) {
    setMotors(0, 0);
    motorStopTime = 0;
    Serial.printf("STOP (%s)\n", reason);
  }
}

void playTone(int freq, int durationMs) {
  size_t bytes_written = 0;
  int totalSamples = 16000 * durationMs / 1000;
  const int chunkSize = 128;
  int32_t buffer[chunkSize * 2];

  for (int i = 0; i < totalSamples; i += chunkSize) {
    int samplesToDo =
        (i + chunkSize > totalSamples) ? (totalSamples - i) : chunkSize;

    for (int j = 0; j < samplesToDo; j++) {
      int16_t wave = (int16_t)(10000 * sin(2 * PI * freq * (i + j) / 16000.0));
      int32_t val = ((int32_t)wave) << 16;
      buffer[2 * j] = val;
      buffer[2 * j + 1] = val;
    }
    i2s_write(I2S_PORT, buffer, samplesToDo * 8, &bytes_written,
              pdMS_TO_TICKS(100));
  }
  i2s_zero_dma_buffer(I2S_PORT);
}

void setupI2SSpeaker() {
  // Speaker TX-only (16 kHz mono expanded to 32-bit stereo for MAX98357A).
  // Works safely even if no speaker is wired yet.
  i2s_config_t i2s_config = {
      .mode = i2s_mode_t(I2S_MODE_MASTER | I2S_MODE_TX),
      .sample_rate = 16000,
      .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
      .channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT,
      .communication_format = I2S_COMM_FORMAT_STAND_I2S,
      .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
      .dma_buf_count = 8,
      .dma_buf_len = 256,
      .use_apll = false,
      .tx_desc_auto_clear = true,
      .fixed_mclk = 0};

  i2s_pin_config_t pin_config = {.mck_io_num = I2S_PIN_NO_CHANGE,
                                 .bck_io_num = I2S_BCLK_PIN,
                                 .ws_io_num = I2S_LRC_PIN,
                                 .data_out_num = I2S_DIN_PIN,
                                 .data_in_num = I2S_PIN_NO_CHANGE};

  i2s_driver_install(I2S_PORT, &i2s_config, 0, NULL);
  i2s_set_pin(I2S_PORT, &pin_config);
  i2s_zero_dma_buffer(I2S_PORT);
}

void connectWiFiAndServer() {
  if (WiFi.status() != WL_CONNECTED) {
    stopMotorsSafely("wifi_lost");
    Serial.print("Connecting to WiFi");
    WiFi.begin(ssid, password);
    while (WiFi.status() != WL_CONNECTED) {
      delay(500);
      Serial.print(".");
    }
    Serial.println("\nWiFi connected!");
    Serial.print("ESP32 #1 IP: ");
    Serial.println(WiFi.localIP());
  }

  Serial.printf("Connecting to ROVA server %s:%d", serverIP, serverPort);
  client.setNoDelay(true);
  client.setTimeout(5000);
  while (!client.connect(serverIP, serverPort)) {
    stopMotorsSafely("server_wait");
    delay(1000);
    Serial.print(".");
    if (WiFi.status() != WL_CONNECTED) {
      return;
    }
  }
  Serial.println("\nConnected to ROVA server!");
  playTone(440, 300);
}

void executeDriveCommand(char cmd, int durationMs) {
  if (durationMs < 0)
    durationMs = 0;
  if (durationMs > 10000)
    durationMs = 10000;

  lastMotorCmdMs = millis();

  if (cmd == 'F') {
#if ENABLE_IR_OBSTACLE_SENSOR
    if (digitalRead(IR_OBSTACLE_PIN) == LOW) {
      stopMotorsSafely("ir_obstacle");
      if (client.connected())
        client.println("BLOCKED:");
      return;
    }
#endif
    setMotors(DRIVE_PWM_SPEED, DRIVE_PWM_SPEED);
  } else if (cmd == 'B') {
    setMotors(-DRIVE_PWM_SPEED, -DRIVE_PWM_SPEED);
  } else if (cmd == 'L') {
    setMotors(-DRIVE_PWM_SPEED, DRIVE_PWM_SPEED);
  } else if (cmd == 'R') {
    setMotors(DRIVE_PWM_SPEED, -DRIVE_PWM_SPEED);
  } else if (cmd == 'S' || cmd == 'X') {
    setMotors(0, 0);
    motorStopTime = 0;
    return;
  } else {
    Serial.printf("Unknown drive cmd: %c\n", cmd);
    return;
  }

  if (durationMs > 0) {
    motorStopTime = millis() + (unsigned long)durationMs;
  } else {
    motorStopTime = 0;
  }
}

void setup() {
  Serial.begin(115200);
  delay(400);

  setupMotors();
  setupI2SSpeaker();

#if ENABLE_IR_OBSTACLE_SENSOR
  pinMode(IR_OBSTACLE_PIN, INPUT);
  Serial.println("IR Obstacle Sensor enabled on GPIO 35");
#endif

  WiFi.mode(WIFI_STA);
  connectWiFiAndServer();
}

void loop() {
  // 1. CONNECTION & AUTO-STOP SAFETY GUARD
  if (WiFi.status() != WL_CONNECTED || !client.connected()) {
    stopMotorsSafely("tcp_disconnect");
    i2s_zero_dma_buffer(I2S_PORT);
    client.stop();
    connectWiFiAndServer();
    return;
  }

  // 2. OPTIONAL IR OBSTACLE STOP (Active-LOW on GPIO 35)
#if ENABLE_IR_OBSTACLE_SENSOR
  if (digitalRead(IR_OBSTACLE_PIN) == LOW) {
    if (drivingForward) {
      stopMotorsSafely("ir_obstacle");
    }
    if (millis() - lastObstacleReportMs >= OBSTACLE_REPORT_INTERVAL_MS) {
      lastObstacleReportMs = millis();
      client.println("BLOCKED:");
    }
  }
#endif

  // 3. RECEIVE COMMANDS & 16 kHz MONO PCM SPEAKER AUDIO
  if (client.available()) {
    size_t len = client.available();
    if (len > 512)
      len = 512;

    uint8_t buffer[512];
    int rawRead = client.read(buffer, len);
    if (rawRead <= 0) {
      return;
    }
    size_t bytesRead = (size_t)rawRead;
    size_t zeroedBytes = 0;

    // Parse inline CMD:<CHAR>[:<MS>]\n control frames
    if (bytesRead >= 5) {
      for (size_t i = 0; i + 4 < bytesRead; i++) {
        if (buffer[i] == 'C' && buffer[i + 1] == 'M' && buffer[i + 2] == 'D' &&
            buffer[i + 3] == ':') {
          char cmd = (char)buffer[i + 4];
          int duration = 0;
          size_t endIdx = i + 5;

          if (endIdx < bytesRead && buffer[endIdx] == ':') {
            endIdx++;
            String numStr = "";
            while (endIdx < bytesRead && isDigit(buffer[endIdx])) {
              numStr += (char)buffer[endIdx];
              endIdx++;
            }
            duration = numStr.toInt();
          }

          while (endIdx < bytesRead &&
                 (buffer[endIdx] == '\r' || buffer[endIdx] == '\n')) {
            endIdx++;
          }

          Serial.printf("RX CMD: %c (%d ms)\n", cmd, duration);
          executeDriveCommand(cmd, duration);

          for (size_t k = i; k < endIdx && k < bytesRead; k++) {
            buffer[k] = 0;
            zeroedBytes++;
          }
          i = (endIdx > 0) ? (endIdx - 1) : i;
        }
      }
    }

    // Play remaining raw 16 kHz 16-bit LE mono PCM audio (skip pure-CMD packets)
    size_t validLen = bytesRead & ~((size_t)1);
    if (validLen > 0 && zeroedBytes < bytesRead) {
      size_t samplesRead = validLen / 2;
      int16_t *input16 = (int16_t *)buffer;
      int32_t i2sWriteBuffer[512];

      for (size_t i = 0; i < samplesRead; i++) {
        int32_t val = ((int32_t)input16[i]) << 16;
        i2sWriteBuffer[2 * i] = val;
        i2sWriteBuffer[2 * i + 1] = val;
      }

      size_t bytesWritten = 0;
      i2s_write(I2S_PORT, i2sWriteBuffer, samplesRead * 2 * 4, &bytesWritten,
                pdMS_TO_TICKS(100));
    }
  }

  // 4. TIMED MOTOR AUTO-STOP & HOLD WATCHDOG
  if (motorStopTime > 0 && (long)(millis() - motorStopTime) >= 0) {
    stopMotorsSafely("timed_complete");
  } else if (motorsActive && motorStopTime == 0 &&
             (millis() - lastMotorCmdMs >= MOTOR_HOLD_WATCHDOG_MS)) {
    stopMotorsSafely("hold_watchdog");
  }

  // 5. TELEMETRY (ESP32 Internal Temperature every 5s)
  if (millis() - lastTempReportMs >= TEMP_REPORT_INTERVAL_MS) {
    lastTempReportMs = millis();
    if (client.connected()) {
      float temp = temperatureRead();
      client.println("TEMP:" + String(temp, 1));
    }
  }
}
