#include "driver/i2s.h"
#include <Arduino.h>
#include <climits>
#include <cmath>

void playTone(int freq, int durationMs) {
  size_t bytes_written;
  int totalSamples = 16000 * durationMs / 1000;
  int chunkSize = 128;           // Small chunk for stack safety
  int32_t buffer[chunkSize * 2]; // Stereo buffer

  for (int i = 0; i < totalSamples; i += chunkSize) {
    int samplesToDo =
        (i + chunkSize > totalSamples) ? (totalSamples - i) : chunkSize;

    for (int j = 0; j < samplesToDo; j++) {
      int16_t wave = (int16_t)(10000 * sin(2 * PI * freq * (i + j) / 16000.0));
      int32_t val = ((int32_t)wave) << 16;
      buffer[2 * j] = val;
      buffer[2 * j + 1] = val;
    }
    i2s_write(I2S_NUM_0, buffer, samplesToDo * 8, &bytes_written,
              portMAX_DELAY);
  }
}

const i2s_port_t I2S_PORT = I2S_NUM_0;
const int BLOCK_SIZE = 128; // Process 128 samples at a time

void setup() {
  Serial.setRxBufferSize(4096); // Increase buffer to hold incoming audio chunks
  Serial.begin(921600);         // Increased speed for smoother audio
  delay(500);

  i2s_config_t i2s_config = {
      .mode = i2s_mode_t(I2S_MODE_MASTER | I2S_MODE_RX |
                         I2S_MODE_TX), // TX for Speaker
      .sample_rate = 16000,
      .bits_per_sample =
          I2S_BITS_PER_SAMPLE_32BIT, // INMP441 always sends 32-bit
      .channel_format =
          I2S_CHANNEL_FMT_RIGHT_LEFT, // Read both channels (Stereo)
      .communication_format =
          i2s_comm_format_t(I2S_COMM_FORMAT_I2S | I2S_COMM_FORMAT_I2S_MSB),
      .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
      .dma_buf_count = 8, // Increased from 4
      .dma_buf_len = 512, // Increased from 64
      .use_apll = false,
      .tx_desc_auto_clear = true, // Clear buffer on silence
      .fixed_mclk = 0};

  i2s_pin_config_t pin_config = {
      .bck_io_num = 26, .ws_io_num = 22, .data_out_num = 25, .data_in_num = 34};

  i2s_driver_install(I2S_PORT, &i2s_config, 0, NULL);
  i2s_set_pin(I2S_PORT, &pin_config);
  i2s_zero_dma_buffer(I2S_PORT);

  // Play startup sound
  playTone(440, 500); // 440Hz for 500ms
}

// Hysteresis: Don't listen to mic until X ms after speaker finishes
// This prevents the "switch-to-mic" delay from causing UART overflow during
// playback gaps
unsigned long last_voice_activity = 0;
const int PAUSE_THRESHOLD = 500;

void loop() {
  // 1. RECORDING (Microphone -> Serial)
  // Only read mic if there is NO incoming audio to play (Half-Duplex prevents
  // feedback) AND if we haven't played audio recently (Hysteresis)
  if (Serial.available() == 0 &&
      (millis() - last_voice_activity > PAUSE_THRESHOLD)) {
    int32_t samples[BLOCK_SIZE * 2]; // Stereo buffer (2x size)
    size_t bytes_read = 0;

    // Use small timeout (10ms) to keep loop responsive but gather data
    esp_err_t result = i2s_read(I2S_PORT, (void *)samples, sizeof(samples),
                                &bytes_read, 10 / portTICK_PERIOD_MS);

    if (result == ESP_OK && bytes_read > 0) {
      int samples_read = bytes_read / 8; // 32-bit stereo = 8 bytes per frame
      int16_t output_buffer[BLOCK_SIZE];

      for (int i = 0; i < samples_read; i++) {
        // Mix Left and Right channels (One is usually 0 for a Mono Mic)
        // Channel 0: samples[i*2]
        // Channel 1: samples[i*2+1]
        int32_t left = samples[i * 2] >> 16;
        int32_t right = samples[i * 2 + 1] >> 16;

        // Simple sum (assuming one is silent or they are coherent)
        // Clamp to 16-bit
        int32_t mixed = left + right;
        if (mixed > 32767)
          mixed = 32767;
        if (mixed < -32768)
          mixed = -32768;

        output_buffer[i] = (int16_t)mixed;
      }

      Serial.write((uint8_t *)output_buffer, samples_read * 2);
    }
  }

  // 2. PLAYBACK (Serial -> Speaker)
  // If Python sends audio, play it immediately
  if (Serial.available()) {
    last_voice_activity = millis(); // Reset hysteresis timer
    size_t len = Serial.available();
    // Limit read to buffer size to avoid stack overflow with Stereo expansion
    // 512 bytes input -> 256 samples -> 512 samples output (Stereo) -> 2048
    // bytes
    size_t max_read = 512;
    if (len > max_read)
      len = max_read;

    // CRITICAL: Ensure we read an EVEN number of bytes (16-bit samples)
    if (len % 2 != 0) {
      if (len == 0)
        return;
      len--;
    }

    if (len > 0) {
      uint8_t play_buffer[512]; // Matches max_read
      Serial.readBytes(play_buffer, len);

      size_t samples_read = len / 2;
      int16_t *input_16 = (int16_t *)play_buffer;

      // Output Buffer: 2 channels * samples_read
      // Ensure this fits! i2s_write_buffer[512] can hold 512 int32s.
      // max samples_read = 256. 256 * 2 = 512. Perfect.
      int32_t i2s_write_buffer[512];

      for (int i = 0; i < samples_read; i++) {
        int32_t val = ((int32_t)input_16[i]) << 16;

        // Write to both Left and Right channels (Mono -> Stereo)
        i2s_write_buffer[2 * i] = val;     // Left
        i2s_write_buffer[2 * i + 1] = val; // Right
      }

      size_t bytes_written = 0;
      // Total bytes = samples_read * 2 (channels) * 4 (bytes/sample)
      i2s_write(I2S_PORT, i2s_write_buffer, samples_read * 2 * 4,
                &bytes_written, portMAX_DELAY);
    }
  }
}
