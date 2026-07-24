<div align="center">
  <img src="docs/hero_banner.png" alt="ROVA - AI Robot Banner" width="100%" />
  
  # 🤖 ROVA: Advanced AI-Powered Autonomous Robot
  
  **Voice Interaction • Computer Vision • Autonomous Navigation • IoT Robotics**
  
  [![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
  [![C++](https://img.shields.io/badge/C++-ESP32-green.svg)](https://isocpp.org/)
  [![Ollama](https://img.shields.io/badge/AI-Ollama%20Local-orange.svg)](https://ollama.ai/)
  [![YOLO](https://img.shields.io/badge/Vision-YOLOv8-yellow.svg)](https://ultralytics.com/)
</div>

---

## 🌟 Overview

**ROVA** is an open-source, locally-hosted, AI-powered robotics platform. Designed to run completely autonomously without relying on cloud APIs, ROVA combines local Large Language Models (LLMs), real-time computer vision, and edge computing (ESP32) to create a robot that can see, hear, speak, and interact with its environment.

### ✨ Key Features
- **🗣️ Natural Voice Interaction:** Uses `faster-whisper` for offline Speech-to-Text and `pyttsx3` for Text-to-Speech.
- **🧠 Local AI Brain:** Powered by local models via **Ollama**, ensuring complete privacy and zero API costs.
- **👁️ Real-Time Vision:** Utilizes `ultralytics` YOLO models for object detection and obstacle avoidance via a smartphone IP webcam.
- **🦾 Advanced Motor Control:** Dual ESP32 architecture for controlling multi-axis servo arms and main chassis motors.
- **🌐 Web Dashboard:** A sleek local web interface for manual control, configuration, and monitoring the robot's POV.

---

## 🏗️ Architecture

ROVA operates on a decentralized, microservice-like architecture designed for low-latency robotics:

```mermaid
graph TD
    subgraph "Main Server (Laptop/PC)"
        A[Voice & Brain Node\n'esp_voice_server.py']
        B[Vision Node\n'vision_node.py']
        O[Ollama Server\nLLM Engine]
    end

    subgraph "Edge Hardware (ESP32)"
        C[Chassis & Audio ESP32\n'sketch_jan13a.ino']
        D[Arm Controller ESP32\n'arm_controller.ino']
    end
    
    subgraph "External Sensors"
        P[Smartphone\nIP Webcam App]
    end

    A <-->|Audio Stream & TCP Commands| C
    A <-->|TCP Commands| D
    A <-->|Prompts & Responses| O
    P -->|Video Stream| B
    B -->|Obstacle/Detection Events| A
```

---

## 🛠️ Hardware Requirements

To build your own ROVA, you will need:
- **Microcontrollers:** 2x ESP32 Development Boards (one for chassis/audio, one for arms).
- **Audio:** I2S Microphone (e.g., INMP441) and I2S Amplifier (e.g., MAX98357A) + Speaker.
- **Motors:** 
  - 4x DC Motors + BTS7960 Motor Drivers (Chassis)
  - SG90/MG996R Servos + PCA9685 PWM Controller (Arms)
- **Vision:** An old smartphone running an "IP Webcam" app to act as the robot's eyes.
- **Compute Server:** A decent laptop/PC (Windows/Linux) to run the Python server, YOLO, and Ollama.

---

## 🚀 Getting Started

Follow these instructions to set up the software environment for ROVA.

### 1. Clone the Repository
```bash
git clone https://github.com/yourusername/ROVA.git
cd ROVA
```

### 2. Python Environment Setup
It is highly recommended to use a virtual environment.
```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Environment Configuration
ROVA uses a `.env.local` file to manage IP addresses securely without hardcoding them into the repository.

```bash
# Copy the template file
cp .env.example .env.local
```

Open `.env.local` in a text editor and fill in your specific IP addresses:
- `CONTROL_NODE_IP`: The IP of the laptop running the Python server.
- `PHONE_CAM_URL`: The URL of your smartphone's IP Webcam app.
- `OLLAMA_IP`: The IP of the machine running the Ollama server.

### 4. Install Ollama (The Brain)
1. Download and install [Ollama](https://ollama.ai/).
2. Pull a lightweight model suitable for edge inference (e.g., Qwen or Llama3):
   ```bash
   ollama run qwen:0.5b
   ```

---

## 💻 Running the System

You must start the system in a specific order to ensure all nodes connect successfully.

### Step 1: Start the Voice & Brain Server
This is the central hub of ROVA.
```bash
python esp_voice_server.py
```
*You should see a message indicating the TCP server is listening on port 4000.*

### Step 2: Start the Vision Node
In a new terminal window (with your virtual environment activated), start the vision processing node:
```bash
python vision_node.py
```
*Ensure your smartphone IP Webcam app is running before starting this script.*

### Step 3: Power on the Robot
Turn on the ESP32 microcontrollers. They will automatically connect to your WiFi network and then connect to the Python server via TCP.

### Step 4: Open the Web Dashboard
Once the server is running, open your web browser and navigate to:
```
http://localhost:8080
```
Here you can manually drive the robot, view the live camera feed, and interact with the AI via text.

---

## 🔌 Flashing the ESP32 Firmware

Before powering on the robot, you must flash the C++ firmware to the ESP32 boards using the Arduino IDE.

1. Open `sketch_jan13a/sketch_jan13a.ino` (Main Chassis) in the Arduino IDE.
2. Ensure you have the **ESP32 Board Manager** installed.
3. Update the WiFi configuration at the top of the file:
   ```cpp
   const char *ssid     = "YOUR_WIFI_SSID";
   const char *password = "YOUR_WIFI_PASSWORD";
   const char *serverIP = "YOUR_LAPTOP_IP"; // Must match CONTROL_NODE_IP
   ```
4. Compile and Upload to your primary ESP32.
5. Repeat the process for the `arm_controller/arm_controller.ino` sketch for your secondary ESP32.

---

## 🛡️ Security Note

> [!WARNING]
> ROVA is designed to run on a **trusted, secure local network (LAN)**. The web interface and TCP sockets currently do not implement strict authentication. **Do not port-forward ROVA to the public internet** without implementing a reverse proxy (like Nginx) with SSL and Basic Authentication.

---

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.
When submitting code, please ensure you do not commit any personal IP addresses, API keys, or private `.env` files.

## 📝 License

This project is open-source and available under the [MIT License](LICENSE).
