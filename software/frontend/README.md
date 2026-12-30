# ROVA v2 Web Dashboard (Frontend)

The v2 Web Dashboard is built with **React + TypeScript + Vite + Tailwind CSS**.

## How It Runs

- **Development Mode:** `npm run dev` starts Vite on `http://localhost:5173` and proxies `/api`, `/ws`, and `/video_feed` to the FastAPI backend (`http://localhost:8080`).
- **Demo / Production Mode (Single-Origin):** `npm run build` outputs the compiled bundle into `software/frontend/dist/`, which FastAPI serves directly on port `8080` (`http://localhost:8080` or `https://<LAPTOP_IP>:8080`). Your brothers only run **one** server!

## Planned Feature Modules

- **Live AI Studio:** Start/Stop Gemini Live session, Voice-Only vs. Continuous Live Vision toggle, 1-tap "Look Now" snapshot, Autonomous Mode toggle with safety badge, Audio Input selector (`Browser` / `Robot Mic`), Audio Output selector (`Phone/Laptop` / `Robot Speaker` / `Both`), real-time audio level meter, live transcripts, and Gemini tool-call activity feed.
- **2D Robot Simulator Visualizer:** Live SVG/Canvas top-down 4WD chassis motion vector + dual 8-DOF arm pose synced in real time via `/ws/telemetry`.
- **Phone & Desktop Manual Controls:** Mobile-first touch D-pad + desktop WASD/Arrow driving, 8-DOF arm joint sliders with safe angle bounds, 1-tap gesture macros (`Wave`, `Hands Up`, `Hands Down`, `Salute`, `Handshake`, `Open/Close Grippers`), live camera preview, and a persistent global **E-STOP** button.

> [!NOTE]
> The legacy static `index.html`, `script.js`, and `style.css` currently in this directory are kept as UI reference from v1 and will be replaced by the React + TypeScript + Vite + Tailwind CSS app in **Phase 3** of [docs/roadmap.md](../../docs/roadmap.md).
