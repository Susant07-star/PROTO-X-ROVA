# ROVA v2 Web Dashboard (Frontend)

Mobile-first **React + TypeScript + Vite + Tailwind CSS** control dashboard for **PROTO-X-ROVA v2**.

## Commands

```powershell
cd software/frontend
npm install
npm run dev        # Dev server (:5173) proxying /api, /ws, /video_feed -> FastAPI (:8080)
npm run typecheck  # Strict TypeScript verification
npm run build      # Production bundle -> software/frontend/dist/ (served by FastAPI on :8080)
```

## Layout & Features

- **Mobile-First Tabs:** Focused bottom navigation (`Live`, `Drive`, `Arms`, and optional `2D Sim`) with thumb-sized touch targets and a persistent top-right **E-STOP**.
- **Live AI Studio:** One-tap Start/Stop Gemini Live (`v1beta`), `16 kHz` PCM mic capture + `24 kHz` streaming playback with instant barge-in flush, Hands-Free / Push-to-Talk, Voice ↔ Continuous Vision (`~1 FPS <= 640px`), 1-tap **Look**, Autonomous Mode toggle + goal, Dual Audio Routing (`Phone` / `Robot` / `Both`), live transcripts, and tool-call pills.
- **Manual & Arm Control:** Hold/Step touch D-pad + desktop WASD/Arrow keys, 8-DOF arm sliders (`LG`/`RG` strictly clamped `0–45°`), and one-tap gesture macros (`Wave`, `Salute`, `Handshake`, `Hands Up`, `Home`, `Open/Close Grippers`).
- **Optional 2D Robot Visualizer:** Live top-down SVG 4WD + 8-DOF pose synced via `/ws/telemetry` (dedicated optional tab on phones, toggleable panel on desktop).
