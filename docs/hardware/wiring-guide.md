# ⚡ PROTO-X-ROVA Easy Step-by-Step Wiring Guide

Beginner-friendly, stage-by-stage hardware wiring guide verified directly against [`chassis_audio.ino`](../../firmware/chassis_audio/chassis_audio.ino) and [`arm_controller.ino`](../../firmware/arm_controller/arm_controller.ino).

> [!IMPORTANT]
> **What changed in v2 (Much Simpler Wiring!):**
> - **NO robot microphone needed!** Your **phone or laptop mic** handles all voice input over the web app. Do **NOT** wire an INMP441 mic.
> - **Phone camera works out of the box** (ESP32-CAM is completely optional).
> - **Smart Speaker Protection:** While the robot is driving or moving its arms, voice automatically plays on the **phone speaker** and pauses the robot speaker so **ESP32 #1** never gets overloaded.

---

## 🛑 5-Second Safety Rules (Read Before Touching Any Wire!)

1. **UNPLUG THE 12V BATTERY** whenever you connect or move any wire.
2. **SET BOTH BUCK CONVERTERS TO `5.0V` FIRST** using a multimeter *before* plugging them into any ESP32, speaker amp, or PCA9685 board.
3. **ALL GROUNDS (`GND` / `−`) MUST CONNECT TOGETHER** (Battery `−`, both Bucks `OUT−`, both BTS7960s, ESP32 #1, ESP32 #2, PCA9685, and MAX98357A).
4. **USE THICK WIRE (16 AWG)** for 12V battery & motor cables; use thin jumper wires (22 AWG) only for signals & 5V logic.
5. **WIRE ONE STAGE AT A TIME** — finish Stage 1 → test voltage → finish Stage 2 → test motors → then add Speaker & Arms!

---

## 🗺️ Big Picture (2 Separate ESP32 Boards — Zero Pin Confusion)

Put a piece of tape on each ESP32 board and label them **#1** and **#2** right now!

- **ESP32 #1 (`BASE + SPEAKER`, TCP Port `4000`):** Controls the **4 wheels** (via 2× BTS7960) + **robot speaker** (via MAX98357A).
- **ESP32 #2 (`ARMS`, TCP Port `4001`):** Controls all **8 arm servos** (via 1× PCA9685 board over just 2 I2C wires!).

```text
                      ROVA TOP VIEW
                         [FRONT]
                  M1 (FL) ◉═══◉ M3 (FR)
                          │   │
        LEFT [BTS7960 #1] │   │ [BTS7960 #2] RIGHT
                          │   │
                  M2 (RL) ◉═══◉ M4 (RR)
                         [BACK]

                  POWER FLOW (12V → 5V)
             ┌──────────────────────────────┐
             │  12V Battery ──► Switch/20A  │
             └──────────────┬───────────────┘
          ┌─────────────────┼─────────────────┐
          ▼                 ▼                 ▼
    [BTS7960 #1 & #2]   [Buck #1: 5.0V]   [Buck #2: 5.0V]
     (12V Motor Power)   (Brains & Audio)  (Dedicated Servos)
          │                 │                 │
     M1+M2  M3+M4     ┌─────┼─────┐      PCA9685 V+
                      ▼     ▼     ▼    (+ 1000µF Cap!)
                   ESP32  ESP32  MAX98357A
                    #1     #2   + BTS VCC/EN
```

---

## Stage 1 — Power Distribution (Do This First!)

### Step 1.1: Tune Both LM2596 Buck Converters to `5.0V`
1. Connect **ONLY** the 12V battery to **Buck #1** (`IN+` = Red, `IN−` = Black).
2. Touch your multimeter probes to `OUT+` and `OUT−`.
3. Turn the tiny brass screw on the blue box until it reads **`5.00V`** *(may take 10–15 turns counter-clockwise)*.
4. Repeat for **Buck #2** (`5.00V`, or up to `5.5V` max for strong MG996R arms — **`5.0V` is safest**).
5. **Disconnect the 12V battery** before moving to Step 1.2!

> [!TIP]
> **Why 2 Buck Converters?** The 8 arm servos pull big current spikes when moving. Giving the PCA9685 servos their own **Buck #2** prevents the ESP32 boards from randomly rebooting when the arms wave!

### Step 1.2: Wire the 12V Power Bus (Thick 16 AWG Wire)

| From | To | Pin | Wire Color |
|------|----|-----|------------|
| 12V Battery **+** | Main Rocker Switch → 20A Inline Fuse → **12V+ Split** | — | Red (16 AWG) |
| **12V+ Split** | BTS7960 #1 (Left) | **B+** | Red (16 AWG) |
| **12V+ Split** | BTS7960 #2 (Right) | **B+** | Red (16 AWG) |
| **12V+ Split** | Buck #1 & Buck #2 | **IN+** | Red (16 AWG) |
| 12V Battery **−** | **Common GND Bus** → BTS #1 `B−`, BTS #2 `B−`, Buck #1 `IN−`, Buck #2 `IN−` | **B− / IN−** | Black (16 AWG) |

### Step 1.3: Wire the 5V Logic Bus (Buck #1 `OUT+ = 5.0V`)

| From (Buck #1) | To (Board) | Pin | Notes |
|----------------|------------|-----|-------|
| **OUT+ (5.0V)** | ESP32 #1 (`BASE`) | **5V / VIN** | Powers ESP32 #1 |
| **OUT+ (5.0V)** | ESP32 #2 (`ARMS`) | **5V / VIN** | Powers ESP32 #2 |
| **OUT+ (5.0V)** | BTS7960 #1 (Left) | **VCC**, **L_EN**, **R_EN** | Bridge all 3 pins together to 5V! |
| **OUT+ (5.0V)** | BTS7960 #2 (Right) | **VCC**, **L_EN**, **R_EN** | Bridge all 3 pins together to 5V! |
| **OUT+ (5.0V)** | MAX98357A Speaker Amp | **VIN** and **SD** | Bridge `VIN` + `SD` together to 5V! |
| **OUT− (GND)** | **Every board's GND** | **GND** | ESP32 #1, ESP32 #2, BTS #1, BTS #2, MAX98357A, PCA9685 |

> [!CAUTION]
> **USB Upload Rule:** When plugging an ESP32 into a laptop USB cable to flash code, **turn OFF the 12V main switch** (or unplug the ESP32's `5V/VIN` jumper) so USB 5V and Buck 5V never fight each other.

---

## Stage 2 — ESP32 #1 (`BASE`) → 4WD Chassis Motors

Only **4 signal wires** go from **ESP32 #1** to the two BTS7960 motor drivers!

### A. Signal Wires (ESP32 #1 → BTS7960)

| ESP32 #1 Pin | Motor Driver | BTS7960 Pin | Suggested Color | Action |
|--------------|--------------|-------------|-----------------|--------|
| **GPIO 13** | BTS7960 #1 (**LEFT**) | **L_PWM** | Yellow | Left wheels FORWARD |
| **GPIO 12** ⚠️ | BTS7960 #1 (**LEFT**) | **R_PWM** | Orange | Left wheels REVERSE |
| **GPIO 14** | BTS7960 #2 (**RIGHT**) | **L_PWM** | Green | Right wheels FORWARD |
| **GPIO 27** | BTS7960 #2 (**RIGHT**) | **R_PWM** | Blue | Right wheels REVERSE |

> [!NOTE]
> **BTS7960 Enable Pins (Easy Mistake!):** Don't forget `VCC`, `L_EN`, and `R_EN` on **both** BTS7960 boards must be connected to **Buck #1 `5.0V`**, and `GND` to **Common GND**. You can leave `L_IS` and `R_IS` unconnected.
>
> **GPIO 12 Tip:** On ESP32, `GPIO 12` is a boot strapping pin. If ESP32 #1 ever refuses to upload code while wired, simply unplug the single **GPIO 12** jumper while flashing, then plug it back in.

### B. Thick Motor Wires (16 AWG — Parallel Pairs)

- **BTS7960 #1 `M+` / `M−`** → Connect **Front-Left (M1)** and **Rear-Left (M2)** motors in parallel (both reds to `M+`, both blacks to `M−`).
- **BTS7960 #2 `M+` / `M−`** → Connect **Front-Right (M3)** and **Rear-Right (M4)** motors in parallel.

### ✅ Stage 2 Quick Test (Before Wiring Anything Else!)
1. Place the robot on a **box/stand so all 4 wheels hang in the air**.
2. Flash [`firmware/tests/motor_test/motor_test.ino`](../../firmware/tests/motor_test/motor_test.ino) to **ESP32 #1**.
3. Turn on the 12V switch: Left should spin forward → reverse, Right forward → reverse, then all 4 forward.
4. If one side spins backward, just **swap `M+` and `M−`** on that BTS7960 green screw terminal!

---

## Stage 3 — ESP32 #1 (`BASE`) → Robot Speaker (MAX98357A)

*(Optional for Day 1 — you can skip this initially and use your phone speaker, then add it in 2 minutes!)*

Because we use the **phone/laptop mic**, there is **NO INMP441 microphone** and **NO wire splitting** — just **5 direct wires**!

| MAX98357A Pin | Connect To | Wire Color | Notes |
|---------------|------------|------------|-------|
| **BCLK** | ESP32 #1 **GPIO 26** | Purple | I2S Clock |
| **LRC** | ESP32 #1 **GPIO 22** | White | I2S Left/Right Clock |
| **DIN** | ESP32 #1 **GPIO 25** | Grey | I2S Audio Data |
| **VIN** | Buck #1 **5.0V** | Red | Amplifier Power |
| **SD** | Buck #1 **5.0V** | Red | **CRITICAL:** Must tie to 5V or speaker stays silent! |
| **GND** | Common **GND** | Black | Ground |
| **Speaker `+` / `−`** | **3W 4Ω Speaker** | Red / Black | Screw directly into MAX98357A blue/green terminal |

> [!TIP]
> Twist the **BCLK (GPIO 26)** and **LRC (GPIO 22)** wires gently around each other to eliminate background static/hum.

### Optional Front IR Obstacle Sensor (Skip if Not Installed Yet)

| IR Sensor Pin | Connect To | Notes |
|---------------|------------|-------|
| **VCC** | ESP32 #1 **3.3V** | Use `3.3V` (safer for ESP32 input pin) |
| **GND** | Common **GND** | Ground |
| **OUT** | ESP32 #1 **GPIO 35** | Input-only pin; triggers auto-stop if obstacle detected |

---

## Stage 4 — ESP32 #2 (`ARMS`) → PCA9685 + 8 Arm Servos

Only **4 logic wires** connect **ESP32 #2** to the **PCA9685** servo driver!

### A. Logic Wires (ESP32 #2 → PCA9685 Side Header)

| ESP32 #2 Pin | PCA9685 Side Pin | Wire Color | Purpose |
|--------------|------------------|------------|---------|
| **3.3V** | **VCC** | Red | Powers PCA9685 logic chip |
| **GND** | **GND** | Black | Common ground |
| **GPIO 21** | **SDA** | Yellow | I2C Data |
| **GPIO 22** | **SCL** | Green | I2C Clock |

*(Leave `OE` unconnected; `V+` on the side header is left empty because servo power goes to the green screw terminal!)*

### B. Servo Power (Buck #2 → PCA9685 Green Screw Terminal)

1. Connect **Buck #2 `OUT+ (5.0V)`** → PCA9685 Green Terminal **`V+`**.
2. Connect **Buck #2 `OUT− (GND)`** → PCA9685 Green Terminal **`GND`** *(also tied to Common GND!)*.
3. **Install the `1000µF–2200µF` Electrolytic Capacitor** directly into the same green screw terminal:
   - **Long leg (`+`)** → **`V+`**
   - **Short leg with white minus stripe (`−`)** → **`GND`** *(Double-check polarity — reversed capacitors pop!)*

### C. Plug In the 8 Servos (Watch the Plug Orientation & Channel 9!)

Look at the 3-row pins on the PCA9685 board — match the servo plug colors like this:
```text
   TOP ROW    [ Yellow / Orange ] = PWM (Signal)
   MIDDLE ROW [ Red             ] = V+  (5V)
   BOTTOM ROW [ Brown / Black   ] = GND (Ground)  <-- Dark wire goes on GND row!
```

```text
PCA9685 CHANNEL MAP (Exact match to arm_controller.ino):
┌────┬────┬────┬────┬────┬────┬────┬────┬────┬────┬────┐
│ 0  │ 1  │ 2  │ 3  │ 4  │ 5  │ 6  │ 7  │ 8  │ 9  │10..│
├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
│ LS │ LE │ RS │ -- │ LW │ LG │ RW │ RG │ -- │ RE │ -- │
└────┴────┴────┴────┴────┴────┴────┴────┴────┴────┴────┘
  ▲    ▲    ▲         ▲    ▲    ▲    ▲         ▲
  │    │    │         │    │    │    │         └── RIGHT ELBOW IS ON CH 9 (NOT 3 or 8!)
  │    │    │         │    │    │    └── Right Gripper (SG90, max 45°)
  │    │    │         │    │    └── Right Wrist (MG996R)
  │    │    │         │    └── Left Gripper (SG90, max 45°)
  │    │    │         └── Left Wrist (MG996R)
  │    │    └── Right Shoulder (MG996R)
  │    └── Left Elbow (MG996R)
  └── Left Shoulder (MG996R)
```

| Channel | Code | Joint Name | Servo Type | Safe Range | Home Angle |
|---------|------|------------|------------|------------|------------|
| **Ch 0** | `LS` | Left Shoulder | MG996R | `0° – 180°` | `90°` |
| **Ch 1** | `LE` | Left Elbow | MG996R | `0° – 180°` | `0°` |
| **Ch 2** | `RS` | Right Shoulder | MG996R | `0° – 180°` | `90°` |
| **Ch 9** ⚠️ | `RE` | Right Elbow | MG996R | `0° – 180°` | `180°` |
| **Ch 4** | `LW` | Left Wrist | MG996R | `0° – 180°` | `90°` |
| **Ch 5** | `LG` | Left Gripper | SG90 | **`0° – 45°` MAX** | `45°` |
| **Ch 6** | `RW` | Right Wrist | MG996R | `0° – 180°` | `90°` |
| **Ch 7** | `RG` | Right Gripper | SG90 | **`0° – 45°` MAX** | `45°` |

> [!WARNING]
> **Protect the 3D-Printed Grippers (`LG` & `RG`):** Never command more than `45°` on Ch 5 or Ch 7 (our software enforces this limit automatically, and we will lock it in firmware too in Phase 4). Always test arms using [`arm_calibration.py`](../../software/tools/arm_calibration.py) before running full gestures!

---

## Stage 5 — Camera (Easiest Option: Zero Wiring!)

- **Recommended (Zero Wiring):** Mount a smartphone on the robot's head/chest and open the ROVA v2 Web Dashboard (`https://<LAPTOP_IP>:8080`) — your phone automatically provides **Camera + Mic + Backup Speaker**!
- **Optional ESP32-CAM:** If using an ESP32-CAM module instead, power it from **Buck #1 `5.0V` → `5V` pin** and **`GND` → Common `GND`**, and follow Step 4 of [`firmware-flashing.md`](firmware-flashing.md).

---

## ✅ 60-Second Pre-Power Checklist (Verify Before Turning Switch ON!)

- [ ] Both LM2596 buck converters tested at **`5.0V`** with a multimeter.
- [ ] **All GNDs connected together** (Battery `−`, Buck #1 `OUT−`, Buck #2 `OUT−`, BTS #1, BTS #2, ESP32 #1, ESP32 #2, MAX98357A, PCA9685).
- [ ] Both BTS7960s have **`VCC` + `L_EN` + `R_EN` tied to `5.0V`**.
- [ ] MAX98357A has **`SD` tied to `5.0V`** (if speaker is installed).
- [ ] PCA9685 capacitor has **long leg (`+`) on `V+`** and **white stripe (`−`) on `GND`**.
- [ ] All 8 servo plugs have their **Brown/Black wire on the `GND` row**.
- [ ] Right Elbow (`RE`) is plugged into **Channel 9** (not Channel 3 or 8).
- [ ] Robot wheels are **lifted off the floor** for the first power-on test!

---

## 🛠️ Quick Troubleshooting Table

| Problem | Most Likely Cause | Quick Fix |
|---------|-------------------|-----------|
| Motors don't spin at all | `L_EN` / `R_EN` not connected to 5V | Bridge `VCC`, `L_EN`, `R_EN` together to Buck #1 `5.0V` on both BTS7960s |
| One side spins backward | `M+` / `M−` swapped | Swap the two motor wires on that BTS7960 green terminal |
| ESP32 #1 won't upload code | `GPIO 12` strapping pin pulled high | Unplug the `GPIO 12` jumper during USB upload, then plug it back |
| ESP32 reboots when moving | Shared buck / weak ground / low battery | Keep Servos on separate **Buck #2**, add `1000µF` cap, check battery `>= 11.4V` |
| Robot speaker is completely silent | MAX98357A `SD` pin left floating | Tie `SD` to `5.0V` (also note: speaker auto-mutes while driving and uses phone speaker) |
| Arm servos don't move or twitch | Missing PCA9685 `V+` or reversed plug | Check Buck #2 `5.0V` on green terminal, verify `GPIO 21→SDA` & `GPIO 22→SCL`, ensure Brown/Black wire is on `GND` row |
