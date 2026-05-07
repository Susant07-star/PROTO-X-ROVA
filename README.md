# 🤖 PROTO-X-ROVA: Advanced AI Humanoid Assistant

![ROVA Header](./Rova%20image.jpeg)

**ROVA** (Robot with Voice and Vision Analysis) is a state-of-the-art, AI-powered humanoid robotic platform. Developed by a team of visionary students from Takshashila Academy, ROVA integrates high-torque mechanical engineering with a modern, local-first AI software stack.

---

## 🌟 Key Features

- **🗣️ Natural Voice Interaction**: Real-time communication using local or cloud-based Large Language Models (LLMs).
- **👁️ Computer Vision**: Real-time object recognition and obstacle avoidance powered by YOLO.
- **🦾 Precision Control**: Heavy-duty 4-wheel drive system with high-current BTS7960 motor drivers.
- **🌐 Web Dashboard**: Live telemetry, video streaming, and remote control interface.
- **⚡ Local-First Intelligence**: Designed to run entirely on local hardware (Ollama, Whisper, YOLO) for maximum privacy and low latency.

---

## 🛠️ Hardware Stack

| Component | Specification |
|-----------|---------------|
| **Microcontroller** | ESP32 Dev Board |
| **Drive Motors** | 4x GH37-385 (12V DC, 100 RPM, Geared) |
| **Motor Drivers** | 2x BTS7960 (43A High-Current Bridge) |
| **Power System** | 12V LiPo/Lead-acid with LM2596 Buck Converters |
| **Audio Input** | I2S Microphone (INMP441) |
| **Audio Output** | I2S Speaker (MAX98357A) |
| **Vision** | ESP32-CAM / PC-Hosted Camera Node |

---

## 💻 Software Architecture

The ROVA system is divided into two primary layers:

### 1. Firmware (ESP32 / Arduino)
- Real-time motor PWM control.
- Full-duplex I2S audio streaming.
- Low-latency TCP/Serial communication.

### 2. AI Server (Python)
- **STT**: `faster-whisper` (Local) or `Deepgram` (Cloud).
- **Reasoning**: `Ollama (Qwen2.5)` (Local) or `GPT-4o` (Cloud).
- **Vision**: `Ultralytics YOLOv8` for object detection.
- **Interface**: `Aiohttp`-based web dashboard for monitoring.

---

## 📂 Project Structure

```text
.
├── Robot/                  # Firmware and hardware control logic
├── STT_Reasoning_TTS/      # Voice AI server logic (Cloud-based version)
├── Vision/                 # Object detection and camera logic
├── Rova image.jpeg         # Project showcase image
├── .env.example            # Template for API keys and configuration
└── .gitignore              # Professional Git exclusion rules
```

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+
- Arduino IDE / PlatformIO
- [Ollama](https://ollama.com/) (For local AI)

### 2. Installation
```bash
# Clone the repository
git clone https://github.com/yourusername/PROTO-X-ROVA.git
cd PROTO-X-ROVA

# Install dependencies
pip install -r Robot/requirements.txt
```

### 3. Configuration
Copy `.env.example` to `.env` and fill in your credentials:
```bash
cp .env.example .env
```

### 4. Large Files
> [!NOTE]
> The YOLO weights file (`yolov3.weights`) is excluded from this repository due to size limits. You can download it from the official [YOLO website](https://pjreddie.com/darknet/yolo/) and place it in the `Vision/` folder.

---

## 👥 The Team

**Developed at Takshashila Academy, Kathmandu, Nepal.**

- **Team Leader**: Sushant Bhandari
- **Members**: Neema Sherpa, Uttam Shrestha, Nishant Bhandari, Prithivi Raiymajhi, Subash Shrestha
- **Principal**: Mrs. Netra Neupane

---

## 📜 License
This project is licensed under the MIT License - see the [LICENSE](Robot/LICENSE) file for details.
