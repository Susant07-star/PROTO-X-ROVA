# ROVA v2 Backend Package

This folder holds the modular Python backend for **PROTO-X-ROVA v2** (Online Gemini Live Edition).

## Planned Module Layout

```text
software/backend/
├── app/
│   ├── core/        # Typed settings (.env), logging, robot state store, profile loader
│   ├── gemini/      # Gemini Live WebSocket session, audio/video streaming, tool schemas & dispatcher
│   ├── hardware/    # Hardware Abstraction Layer (Base interface, Simulator, ESP32 Chassis/Arm TCP bridges)
│   ├── vision/      # Camera frame manager (Browser WebSocket frames, local webcam, IP/ESP32-CAM MJPEG)
│   └── api/         # FastAPI app, REST endpoints (/api/move, /api/arm, /api/status), WebSockets (/ws/live, /ws/telemetry)
└── tests/           # Unit & integration tests (mock Gemini + simulated hardware)
```

See [docs/architecture.md](../../docs/architecture.md) and [docs/roadmap.md](../../docs/roadmap.md) for the full design and implementation plan.
