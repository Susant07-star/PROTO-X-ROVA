import {
  ArrowDownToLine,
  ArrowUpFromLine,
  Hand,
  Handshake,
  Maximize2,
  Minimize2,
  ShieldCheck,
} from 'lucide-react';
import { useRef, useState } from 'react';
import { api } from '../lib/api';
import {
  GESTURES,
  JOINT_SPECS,
  type GestureName,
  type JointCode,
  type JointSpec,
  type RobotStateSnapshot,
} from '../lib/types';

interface ArmControlsProps {
  state: RobotStateSnapshot;
  onStateUpdate: (next: RobotStateSnapshot) => void;
}

const GESTURE_ICONS: Record<GestureName, typeof Hand> = {
  wave: Hand,
  salute: ShieldCheck,
  handshake: Handshake,
  hands_up: ArrowUpFromLine,
  hands_down: ArrowDownToLine,
  open_grippers: Maximize2,
  close_grippers: Minimize2,
};

export function ArmControls({ state, onStateUpdate }: ArmControlsProps) {
  const [mobileSide, setMobileSide] = useState<'left' | 'right'>('left');
  const [activeGesture, setActiveGesture] = useState<GestureName | null>(null);
  const [localAngles, setLocalAngles] = useState<Partial<Record<JointCode, number>>>({});
  const lastSentRef = useRef<Partial<Record<JointCode, number>>>({});

  const triggerGesture = async (gesture: GestureName) => {
    setActiveGesture(gesture);
    try {
      await api.gesture(gesture);
    } finally {
      window.setTimeout(() => setActiveGesture(null), 500);
    }
  };

  const commitJoint = async (spec: JointSpec, rawAngle: number, force = false) => {
    const clamped = Math.max(spec.min, Math.min(spec.max, Math.round(rawAngle)));
    setLocalAngles((prev) => ({ ...prev, [spec.code]: clamped }));

    const now = Date.now();
    const prevSent = lastSentRef.current[spec.code] ?? 0;
    if (!force && now - prevSent < 75) return;

    lastSentRef.current[spec.code] = now;
    try {
      const res = await api.setArmJoint(spec.code, clamped);
      onStateUpdate(res.state);
    } catch {
      // Telemetry stream keeps sliders synced
    }
  };

  const clearLocalJoint = (code: JointCode) => {
    setLocalAngles((prev) => {
      const next = { ...prev };
      delete next[code];
      return next;
    });
  };

  const leftSpecs = JOINT_SPECS.filter((j) => j.side === 'left');
  const rightSpecs = JOINT_SPECS.filter((j) => j.side === 'right');

  const renderGroup = (title: string, specs: JointSpec[]) => (
    <div className="space-y-3 rounded-2xl border border-[#2A3746] bg-[#131A21] p-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-300">{title}</span>
        <span className="text-[11px] text-slate-500">4-DOF</span>
      </div>
      {specs.map((spec) => {
        const value = localAngles[spec.code] ?? state.joints[spec.code] ?? spec.home;
        return (
          <div key={spec.code} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-1.5">
                <span className="font-medium text-slate-200">{spec.label}</span>
                <span className="rounded bg-[#1F2A35] px-1.5 py-0.5 text-[10px] font-semibold text-slate-400">
                  {spec.code}
                </span>
                {spec.isGripper && (
                  <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                    0–45°
                  </span>
                )}
              </div>
              <span className="font-semibold text-cyan-300 tabular-nums">{value}°</span>
            </div>
            <input
              type="range"
              aria-label={`${spec.side} ${spec.label} (${spec.code})`}
              min={spec.min}
              max={spec.max}
              step={1}
              value={Math.min(spec.max, Math.max(spec.min, value))}
              onChange={(e) => void commitJoint(spec, Number(e.target.value), false)}
              onPointerUp={(e) => {
                void commitJoint(spec, Number((e.target as HTMLInputElement).value), true);
                clearLocalJoint(spec.code);
              }}
              onBlur={() => clearLocalJoint(spec.code)}
              className={`rova-slider w-full ${spec.isGripper ? 'rova-slider-warn' : ''}`}
            />
          </div>
        );
      })}
    </div>
  );

  return (
    <section className="space-y-3 rounded-2xl border border-[#2A3746] bg-[#171F27] p-3">
      {/* One-Tap Gesture Macros */}
      <div className="grid grid-cols-4 gap-1.5 sm:grid-cols-7">
        {GESTURES.map((g) => {
          const Icon = GESTURE_ICONS[g.id];
          const isRunning = activeGesture === g.id;
          return (
            <button
              key={g.id}
              type="button"
              onClick={() => void triggerGesture(g.id)}
              className={`flex h-12 flex-col items-center justify-center gap-0.5 rounded-xl border text-[11px] font-medium transition active:scale-95 ${
                isRunning
                  ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                  : 'border-[#2A3746] bg-[#1F2A35] text-slate-200 hover:border-cyan-400/40'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{g.short}</span>
            </button>
          );
        })}
      </div>

      {/* Mobile Left/Right Arm Switcher (prevents cramped 8-slider scroll) */}
      <div className="grid grid-cols-2 gap-1 rounded-xl bg-[#131A21] p-1 sm:hidden">
        {(['left', 'right'] as const).map((side) => (
          <button
            key={side}
            type="button"
            onClick={() => setMobileSide(side)}
            className={`h-9 rounded-lg text-xs font-semibold transition ${
              mobileSide === side ? 'bg-cyan-500 text-slate-950' : 'text-slate-400'
            }`}
          >
            {side === 'left' ? 'Left Arm' : 'Right Arm'}
          </button>
        ))}
      </div>

      {/* Mobile: 1 side at a time */}
      <div className="sm:hidden">
        {mobileSide === 'left'
          ? renderGroup('Left Arm', leftSpecs)
          : renderGroup('Right Arm', rightSpecs)}
      </div>

      {/* Tablet/Desktop: Both arms side-by-side */}
      <div className="hidden grid-cols-2 gap-3 sm:grid">
        {renderGroup('Left Arm', leftSpecs)}
        {renderGroup('Right Arm', rightSpecs)}
      </div>
    </section>
  );
}
