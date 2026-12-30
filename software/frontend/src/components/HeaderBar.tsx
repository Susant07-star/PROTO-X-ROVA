import { Cpu, OctagonAlert, Thermometer, Wifi, WifiOff, AlertTriangle } from 'lucide-react';
import { useState } from 'react';
import type { RobotStateSnapshot } from '../lib/types';

interface HeaderBarProps {
  state: RobotStateSnapshot;
  wsConnected: boolean;
  onEmergencyStop: () => Promise<void>;
}

export function HeaderBar({ state, wsConnected, onEmergencyStop }: HeaderBarProps) {
  const [stopping, setStopping] = useState(false);

  const handleStop = async () => {
    setStopping(true);
    try {
      await onEmergencyStop();
    } finally {
      window.setTimeout(() => setStopping(false), 350);
    }
  };

  const backendLabel =
    state.active_backend === 'hardware'
      ? 'HW'
      : state.active_backend === 'hybrid'
        ? 'HYB'
        : 'SIM';

  const backendTone =
    state.active_backend === 'simulation'
      ? 'border-cyan-500/35 bg-cyan-500/10 text-cyan-300'
      : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300';

  const maxTemp =
    state.temp_legs_c !== null || state.temp_arms_c !== null
      ? Math.max(state.temp_legs_c ?? -99, state.temp_arms_c ?? -99)
      : null;

  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-2 border-b border-[#2A3746] bg-[#131A21]/95 px-3 backdrop-blur-md lg:px-5">
      {/* Brand + Compact Hardware Status Pills */}
      <div className="flex min-w-0 items-center gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-cyan-400/35 bg-cyan-400/10 text-cyan-300">
            <Cpu className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-slate-100 sm:text-base">
            ROVA
          </span>
        </div>

        {/* Backend Pill */}
        <span
          className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold tabular-nums ${backendTone}`}
          title={`Backend: ${state.active_backend}`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              wsConnected ? 'bg-current' : 'bg-slate-500'
            }`}
          />
          {backendLabel}
        </span>

        {/* ESP32 Chassis / Arm LEDs */}
        <div
          className="hidden items-center gap-1.5 rounded-full border border-[#2A3746] bg-[#171F27] px-2.5 py-1 text-[11px] text-slate-300 sm:flex"
          title="ESP32 #1 Chassis / ESP32 #2 Arms"
        >
          {state.esp32_chassis_connected || state.esp32_arm_connected ? (
            <Wifi className="h-3 w-3 text-emerald-400" />
          ) : (
            <WifiOff className="h-3 w-3 text-slate-500" />
          )}
          <span className="flex items-center gap-1">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                state.esp32_chassis_connected ? 'bg-emerald-400' : 'bg-slate-600'
              }`}
            />
            Base
          </span>
          <span className="text-slate-600">/</span>
          <span className="flex items-center gap-1">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                state.esp32_arm_connected ? 'bg-emerald-400' : 'bg-slate-600'
              }`}
            />
            Arms
          </span>
        </div>

        {/* Live Gemini Pill */}
        {state.gemini_connected && (
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            AI
          </span>
        )}

        {/* Temperature (shown when ESP32 reports it) */}
        {maxTemp !== null && (
          <span
            className={`hidden items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium tabular-nums md:inline-flex ${
              maxTemp >= 65
                ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                : 'border-[#2A3746] bg-[#171F27] text-slate-300'
            }`}
          >
            <Thermometer className="h-3 w-3" />
            {maxTemp.toFixed(0)}°C
          </span>
        )}

        {/* Obstacle warning */}
        {state.obstacle_blocked && (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/45 bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
            <AlertTriangle className="h-3 w-3" />
            <span className="hidden sm:inline">Blocked</span>
          </span>
        )}
      </div>

      {/* Persistent Global E-STOP */}
      <button
        type="button"
        onClick={handleStop}
        aria-label="Emergency Stop"
        className={`flex h-10 shrink-0 items-center gap-1.5 rounded-xl border px-3.5 text-xs font-bold tracking-wide text-white shadow-sm transition active:scale-95 sm:px-4 sm:text-sm ${
          stopping
            ? 'border-red-300 bg-red-500 ring-2 ring-red-400/60'
            : 'border-red-500/80 bg-red-600 hover:bg-red-500'
        }`}
      >
        <OctagonAlert className="h-4 w-4 shrink-0" />
        <span>E-STOP</span>
      </button>
    </header>
  );
}
