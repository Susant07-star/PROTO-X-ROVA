# ⚡ Hardware Wiring Guide (Verified Dual-ESP32 Architecture)

Complete electrical wiring reference for **PROTO-X-ROVA**, verified directly against the actual firmware in [`firmware/chassis_audio/chassis_audio.ino`](../../firmware/chassis_audio/chassis_audio.ino) and [`firmware/arm_controller/arm_controller.ino`](../../firmware/arm_controller/arm_controller.ino).

> [!CAUTION]
> Always disconnect the 12V battery before changing wires. Adjust the **LM2596 buck converter** to **exactly 5.0V** with a multimeter *before* connecting it to any ESP32, amplifier, or servo rail. Never feed 5V into the **INMP441 microphone** (`3.3V` ONLY).

---

## 🧭 Architecture Overview (2× ESP32 Boards — Zero Pin Conflicts)

Earlier notes mixed the motor pins and PCA9685 I2C pins onto one ESP32 (causing a conflict on GPIO 14). The actual firmware separates them cleanly across **two ESP32 DevKit boards**:

- **ESP32 #1 (`chassis_audio.ino`, TCP Port `4000`):** 4WD BTS7960 motor drivers + INMP441 I2S microphone + MAX98357A I2S speaker amplifier (+ optional IR obstacle sensor).
- **ESP32 #2 (`arm_controller.ino`, TCP Port `4001`):** PCA9685 16-channel PWM driver over standard I2C (`GPIO 21` / `GPIO 22`) driving all **8 arm servos**.

```text
                    ROVA TOP VIEW
                      [Front]
                 M1 ●──⚙──● M3
                    │     │
       LEFT [BTS#1] │     │ [BTS#2] RIGHT
                    │     │
                 M2 ●──⚙──● M4
                      [Back]

POWER DISTRIBUTION:
                 12V Battery (3S LiPo / Lead-Acid)
                           │
         ┌─────────────────┼─────────────────┐
         │                 │                 │
    BTS7960 #1        Buck Conv(s)      BTS7960 #2
     (B+, B-)          (12V → 5.0V)      (B+, B-)
         │                 │                 │
      M1 + M2    ┌─────────┼─────────┐    M3 + M4
    (parallel)   │         │         │   (parallel)
             ESP32 #1  ESP32 #2   PCA9685 V+
            + MAX98357A           (+ 1000µF Cap)
            + BTS VCC/EN
```

---

## 1. Power Distribution (12V Main Rail & 5V Regulated Rail)

### Step 1A — Set Buck Converter Voltage First!
1. Connect **only** the 12V battery to LM2596 `IN+` / `IN-`.
2. Measure `OUT+` / `OUT-` with a multimeter and turn the brass trimmer screw until it reads **5.0V**.
3. Disconnect the battery before wiring anything else.

> [!TIP]
> Because 8 MG996R/SG90 arm servos draw heavy peak current spikes, it is strongly recommended to use a **dedicated 5V/6V high-current buck converter** for the PCA9685 servo `V+` green terminal (sharing common `GND`), separate from the 5V buck powering the ESP32 boards so servo loads never cause ESP32 brownout resets.

### Table 1: 12V Power Bus (16 AWG Wire)

| FROM (Battery) | TO (Component) | Pin | Color | Gauge |
|----------------|----------------|-----|-------|-------|
| Battery **+** | Main Rocker Switch → 20A Fuse → BTS7960 #1 | **B+** | Red | 16 AWG |
| Battery **+** | BTS7960 #2 | **B+** | Red | 16 AWG |
| Battery **+** | Buck Converter(s) | **IN+** | Red | 16 AWG |
| Battery **−** | BTS7960 #1 | **B−** | Black | 16 AWG |
| Battery **−** | BTS7960 #2 | **B−** | Black | 16 AWG |
| Battery **−** | Buck Converter(s) | **IN−** | Black | 16 AWG |
| Battery **−** | ESP32 #1 & ESP32 #2 | **GND** | Black | 16 AWG |

### Table 2: 5V Logic Power Bus (22 AWG Wire)

| FROM (Buck 5.0V) | TO (Component) | Pin | Color |
|------------------|----------------|-----|-------|
| Buck **OUT+** (5V) | BTS7960 #1 | **VCC**, **L_EN**, **R_EN** | Red |
| Buck **OUT+** (5V) | BTS7960 #2 | **VCC**, **L_EN**, **R_EN** | Red |
| Buck **OUT+** (5V) | ESP32 #1 & ESP32 #2 | **5V / VIN** | Red |
| Buck **OUT+** (5V) | MAX98357A Amplifier | **VIN** and **SD** | Red |
| Buck **OUT−** (GND) | BTS7960 #1, BTS7960 #2, ESP32 #1, ESP32 #2, MAX98357A, PCA9685 | **GND** (Common Ground) | Black |

---

## 2. ESP32 #1 — Chassis Motors & I2S Audio (`chassis_audio.ino`)

### A. BTS7960 Motor Drivers (4WD Parallel Pairs)

| ESP32 #1 Pin | BTS7960 Driver | Driver Pin | Wire Color | Function |
|--------------|----------------|------------|------------|----------|
| **GPIO 13** | Driver #1 (LEFT) | **L_PWM** | Yellow | Left motors FORWARD |
| **GPIO 12** | Driver #1 (LEFT) | **R_PWM** | Orange | Left motors REVERSE |
| **GPIO 14** | Driver #2 (RIGHT) | **L_PWM** | Green | Right motors FORWARD |
| **GPIO 27** | Driver #2 (RIGHT) | **R_PWM** | Blue | Right motors REVERSE |

**Motor Outputs (16 AWG — Parallel per side):**
- **BTS7960 #1 `M+` / `M−`** → Front Left Motor + Rear Left Motor (in parallel)
- **BTS7960 #2 `M+` / `M−`** → Front Right Motor + Rear Right Motor (in parallel)
- *(If a side spins backward during [`motor_test.ino`](../../firmware/tests/motor_test/motor_test.ino), simply swap `M+` and `M−` on that driver.)*

### B. INMP441 I2S Digital Microphone

| INMP441 Pin | ESP32 #1 Pin | Notes |
|-------------|--------------|-------|
| **VDD** | **3.3V** | **STRICTLY 3.3V** — 5V will destroy the mic! |
| **GND** | **GND** | Common ground |
| **SCK** | **GPIO 26** | I2S Bit Clock (shared with amp `BCLK`) |
| **WS** | **GPIO 22** | I2S Word Select (shared with amp `LRC`) |
| **SD** | **GPIO 34** | I2S Audio Data IN to ESP32 |
| **L/R** | **GND** | Selects Left channel |

### C. MAX98357A I2S Amplifier & 3W 4Ω Speaker

| MAX98357A Pin | ESP32 #1 / Rail | Notes |
|---------------|-----------------|-------|
| **BCLK** | **GPIO 26** | Shared with INMP441 `SCK` |
| **LRC** | **GPIO 22** | Shared with INMP441 `WS` |
| **DIN** | **GPIO 25** | I2S Audio Data OUT from ESP32 |
| **VIN** | **5V** (Buck) | Amplifier power |
| **GND** | **GND** | Common ground |
| **SD** | **5V** (Pull HIGH) | **Critical:** Floating `SD` disables the amp or causes power-on/off pop & jitter! |

> [!TIP]
> **Hard-Won Audio Hardware Notes (from v1 debugging):**
> 1. **Twist `BCLK` (GPIO 26) and `LRC` (GPIO 22) wires together** to minimize speaker hum/jitter.
> 2. **Always tie `SD` to 5V/3.3V** — if left unconnected, the MAX98357A stays muted in shutdown mode.
> 3. **Mono-to-Stereo I2S expansion** is already handled in `chassis_audio.ino` so speech plays at normal speed (preventing 2× "chipmunk" speed distortion).

### D. Optional IR Obstacle Sensor (Front Bumper)

| IR Sensor Pin | ESP32 #1 Pin | Notes |
|---------------|--------------|-------|
| **VCC** | **3.3V** | Preferred over 5V to keep logic safe for ESP32 input |
| **GND** | **GND** | Common ground |
| **OUT** | **GPIO 35** | Input-only GPIO (reserved for obstacle stop trigger) |

---

## 3. ESP32 #2 — 8-DOF Arm Controller (`arm_controller.ino`)

### A. ESP32 #2 → PCA9685 I2C Logic Pins

| ESP32 #2 Pin | PCA9685 Side Pin | Purpose |
|--------------|------------------|---------|
| **3.3V** | **VCC** | PCA9685 logic chip power |
| **GND** | **GND** | Common ground |
| **GPIO 21** | **SDA** | Standard ESP32 I2C Data |
| **GPIO 22** | **SCL** | Standard ESP32 I2C Clock |

### B. PCA9685 Servo Power (Green Screw Terminal)

- **Buck 5V `OUT+`** → Green Terminal **`V+`**
- **Buck `OUT−`** → Green Terminal **`GND`**
- **Electrolytic Capacitor (`1000µF–2200µF`, 10V+)** → Screwed directly across `V+` (long/positive leg) and `GND` (striped/negative leg) to absorb servo current spikes!

### C. Servo Channel Mapping (Exact Match to `arm_controller.ino`)

Plug servo connectors in with the **brown/black (GND) wire facing OUT/BOTTOM** (matching the `GND` silkscreen row on PCA9685):

| Joint Code | Joint Name | PCA9685 Channel | Home Angle | Notes |
|------------|------------|-----------------|------------|-------|
| `LS` | Left Shoulder | **Channel 0** | `90°` | Software max `180°` |
| `LE` | Left Elbow | **Channel 1** | `0°` | Extended straight at `0°` |
| `RS` | Right Shoulder | **Channel 2** | `90°` | Software max `180°` |
| `RE` | Right Elbow | **Channel 9** ⚠️ | `180°` | **Moved from Ch 8 to Ch 9 in firmware!** |
| `LW` | Left Wrist | **Channel 4** | `90°` | `0–180°` |
| `LG` | Left Gripper | **Channel 5** | `45°` | Keep `0–45°` (SG90 gripper) |
| `RW` | Right Wrist | **Channel 6** | `90°` | `0–180°` |
| `RG` | Right Gripper | **Channel 7** | `45°` | Keep `0–45°` (SG90 gripper) |

---

## 4. Pre-Power Safety Checklist

- [ ] Buck converter(s) verified at **5.0V** with multimeter before attaching electronics.
- [ ] All grounds tied together (Battery `−`, both BTS7960, Buck `OUT−`, ESP32 #1, ESP32 #2, PCA9685, MAX98357A, INMP441).
- [ ] INMP441 `VDD` connected to **3.3V** (NOT 5V) and `L/R` tied to `GND`.
- [ ] MAX98357A `SD` pin tied to `5V`; `BCLK` & `LRC` wires twisted together.
- [ ] BTS7960 `L_EN` and `R_EN` tied to `5V` on both drivers.
- [ ] Electrolytic smoothing capacitor installed on PCA9685 green terminal with correct polarity.
- [ ] Right Elbow servo plugged into **Channel 9** (not Channel 3 or 8).
- [ ] No loose strands or exposed shorts on 12V motor terminals.

---

## 5. Hardware Troubleshooting

| Symptom | Most Likely Cause | Fix |
|---------|-------------------|-----|
| Motors don't move at all | `L_EN` / `R_EN` left unconnected | Tie both `L_EN` and `R_EN` to Buck `5V` on both BTS7960 boards |
| One side spins backward | Motor polarity reversed | Swap `M+` and `M−` wires on that BTS7960 driver |
| ESP32 reboots whenever motors or servos move | Voltage sag / weak ground | Use 16 AWG power wires, add `1000µF` capacitor across 5V rail, check battery >= 11.4V, use a separate buck for servos |
| Speaker completely silent | MAX98357A `SD` pin floating | Tie `SD` to `5V` |
| Mic captures only silence/noise | INMP441 `L/R` floating or damaged by 5V | Tie `L/R` to `GND` and verify `VDD` is `3.3V` |
| Arm servos twitch or don't respond | Wrong I2C pins or missing PCA9685 `V+` | Verify ESP32 #2 `GPIO 21 → SDA`, `GPIO 22 → SCL`, and `5V` on green terminal |
