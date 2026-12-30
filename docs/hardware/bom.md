# 📦 Bill of Materials (BOM)

Consolidated hardware & mechanical components list for **PROTO-X-ROVA**, compiled from the Takshashila Academy project build records.

---

## 1. Compute & Microcontrollers

| Component | Qty | Role in ROVA |
|-----------|-----|--------------|
| **ESP32 DevKit V1** | 2 | ESP32 #1: Chassis + Speaker (`:4000`); ESP32 #2: 8-DOF Arm Controller (`:4001`) |
| **ESP32-CAM + MB Programmer Board + IPEX Antenna** | 1 *(Optional)* | Onboard WiFi camera module (alternative to smartphone IP Webcam or laptop webcam) |
| **Laptop / PC** | 1 | Hosts the Python v2 FastAPI + Gemini Live server and Web Dashboard |

---

## 2. Drive System (4WD Chassis)

| Component | Qty | Specifications / Notes |
|-----------|-----|------------------------|
| **GH37-385 DC Geared Motors** | 4 | 12V DC, 100 RPM high-torque geared motors (replaced earlier 775 drill motors) |
| **BTS7960 Motor Drivers** | 2 | 43A high-current H-bridge drivers (1 for Left pair, 1 for Right pair; upgraded from L298N) |
| **Large Omni Wheels** | 4 | Mounted on the 4 GH37-385 motor shafts |

---

## 3. Dual Robotic Arms & Grippers (8-DOF)

| Component | Qty | Specifications / Notes |
|-----------|-----|------------------------|
| **PCA9685 16-Channel PWM Servo Driver** | 1 | I2C driver (`SDA=GPIO 21`, `SCL=GPIO 22` on ESP32 #2) |
| **MG996R Metal-Gear Servos** | 6 | High-torque servos for Shoulders (`LS`, `RS`), Elbows (`LE`, `RE`), and Wrists (`LW`, `RW`) |
| **SG90 Micro Servos** | 2 | Gripper actuation (`LG`, `RG`) |
| **3D-Printed Servo Gripper Parts** | 2 sets | Print from [`hardware/cad/servo-gripper/`](../../hardware/cad/servo-gripper/) (`.stl`, `.step`, `.f3d`) |
| **Electrolytic Capacitor (1000µF–2200µF)** | 1–2 | Installed on PCA9685 `V+`/`GND` green terminal for power smoothing |

---

## 4. Audio & Vision Peripherals

| Component | Qty | Specifications / Notes |
|-----------|-----|------------------------|
| **Smartphone or Laptop** | 1 | Primary **microphone**, **camera**, and **backup speaker** (via ROVA v2 Web Dashboard — zero audio/camera mic wiring!) |
| **MAX98357A I2S Amplifier** | 1 *(Optional)* | Onboard Class-D digital audio DAC + 3W amp (`SD` pulled HIGH to 5V) on ESP32 #1 |
| **3W 4Ω Speaker** | 1 *(Optional)* | Connected directly to MAX98357A output terminals |

---

## 5. Power Distribution & Wiring

| Component | Qty | Specifications / Notes |
|-----------|-----|------------------------|
| **12V Battery + Charger** | 1–2 | 3S LiPo or 12V lead-acid (3000mAh+ recommended) |
| **LM2596 Buck Converters (12V → 5.0V)** | 2 | #1 for ESP32s + Logic/Audio; #2 dedicated to PCA9685 servo rail |
| **Main Rocker Switch & 20A Inline Fuse** | 1 each | Hardware emergency power cutoff & short-circuit protection |
| **XT60 Connectors** | 2–3 | High-current battery quick-disconnects |
| **16 AWG Wire (Red/Black)** | ~4 m | Battery, BTS7960, and motor power lines |
| **20–22 AWG Wire & Dupont Jumpers** | Assorted | Logic, PWM, I2C, and I2S signals |
| **M3 Screws (3mm, 6mm, 8mm) & Fasteners** | Assorted | Frame, motor brackets, and gripper assembly |

---

## 6. Optional / Future Expansion Sensors

*(Purchased during initial prototyping — ready to integrate in future firmware updates):*
- **IR Obstacle Sensor** (1× wired to ESP32 #1 `GPIO 35`)
- **HC-SR04 Ultrasonic Sensors** (for multi-directional obstacle avoidance)
- **FSR-402 Force Sensitive Resistors** (for gripper touch feedback)
- **I2C Character LCD Display** (for onboard IP/status readout)
