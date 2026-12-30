# 🎬 Demo Day Playbook

This guide is designed to help operators run a smooth, memorable, and safe live demonstration of **PROTO-X-ROVA (v2 — Online Gemini Edition)** for judges, teachers, and visitors.

---

## 1. Pre-Demo Checklist

### 30 Minutes Before Demo
- [ ] **Internet + Hotspot:** Connect laptop to reliable mobile internet (for Gemini Cloud API) and enable **2.4 GHz Mobile Hotspot** (or connect laptop + ESP32s to a dedicated 2.4 GHz router).
- [ ] **API Verification:** Start the ROVA server, open `http://localhost:8080`, and confirm Gemini Live responds to *"Hello ROVA, status check."*
- [ ] **Battery Check (Hardware Mode):** Measure 12V battery with a multimeter — must be **>= 11.4V** (fully charged 3S LiPo is `12.6V`). Check LM2596 buck converter output is steady at `5.0V`.
- [ ] **E-STOP Test:** Click the red **E-STOP** button on the dashboard and confirm immediate motor stop & audio mute.
- [ ] **Arm Clearance:** Test `hands_down` and `wave` gestures to ensure no servo wires snag or pinch.

### 5 Minutes Before Demo
- [ ] Clear a `2m × 2m` floor space free of cables and stairs.
- [ ] Check camera angle (ensure the camera faces the presenter and table clearly).
- [ ] Set volume loud enough for the room, OR connect a small Bluetooth/AUX speaker near ROVA so Gemini's voice projects clearly without drowning the mic.
- [ ] Have one person ready on the **Web Dashboard** (laptop/tablet) with a finger near **E-STOP** at all times.

---

## 2. Suggested 5-Minute Live Demo Script

### Act 1 — Multilingual Human-Like Introduction (~45s)
- **Presenter:** *"Hey ROVA, we have judges here today. Please introduce yourself and wave hello!"*
- **What happens:** Gemini Live speaks naturally **while simultaneously** calling `perform_gesture("wave")`, explaining that it is ROVA (Robotic Omni-Vehicle Assistant), created by students at Takshashila Academy, Kathmandu.
- **Bonus Flex (Nepali!):** *"रोभा, नेपालीमा पनि स्वागत गर न!"* (*"ROVA, welcome them in Nepali too!"*) — Gemini switches seamlessly to Nepali!

### Act 2 — Live Multimodal Vision (~90s)
Hold up 2–3 everyday objects (a water bottle, notebook, ID card, or a judge's item) in front of the camera:
- **Presenter:** *"ROVA, what am I holding right now? Can you read what's written on it?"*
- **Presenter:** *"How many people are standing in front of you, and what colors are they wearing?"*
- **Why judges love this:** Unlike fixed 80-class YOLO object detectors, Gemini Live genuinely *understands* arbitrary objects, text, gestures, and context in real time.

### Act 3 — Natural Voice-to-Physics Control (~90s)
- **Presenter:** *"Move forward a little bit, turn right 90 degrees, and raise both hands!"*
- **What happens:** Gemini invokes structured `move_robot`, `turn_robot`, and `perform_gesture("hands_up")` tools safely with clamped speeds/durations.
- **Natural Barge-In Demo:** Ask ROVA a longer question (*"Explain how a 4-wheel robot turns in place"*), then interrupt mid-sentence: *"Okay stop, just give me a one-sentence summary."* — ROVA stops speaking immediately and adapts!

### Act 4 — Interactive Control Dashboard & Software-First Architecture (~60s)
- Show the Web Dashboard on the laptop/projector:
  - Live camera feed & live transcripts.
  - Real-time **tool-call log** showing Gemini calling `move_robot` / `perform_gesture`.
  - Live **telemetry** (chassis & arm ESP32 temperatures) + manual override D-pad and 8-DOF arm sliders.
  - Highlight the **dual-ESP32 + Hardware Abstraction Layer** design (software works identically in simulation and physical hardware!).

---

## 3. Emergency Fallback Plan (Never Freeze on Stage!)

| If This Happens... | Do This Immediately |
|--------------------|---------------------|
| **Robot drives near a table edge or person** | Hit **E-STOP** on dashboard (or flip the main 12V battery rocker switch). |
| **Room is too noisy for voice mic** | Switch to the **Chat Text Box** in the dashboard — Gemini still replies out loud with voice and executes all robot tools! |
| **ESP32 loses WiFi mid-demo** | `hybrid` mode keeps the software & 2D simulator alive with zero crash. Explain the live simulator while a teammate power-cycles the ESP32 (it auto-reconnects in ~3 seconds). |
| **Internet slows down or drops** | Switch to the **Manual Control Tab** (D-pad + 8-DOF Arm Sliders + Gesture buttons) — manual hardware control runs 100% over local WiFi with zero internet required! |
| **Audio echo / self-interruption** | Switch from open-mic continuous VAD to **Push-to-Talk** button on the dashboard. |
