import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Square } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { DriveCommand, RobotStateSnapshot } from '../lib/types';

interface DrivePadProps {
  state: RobotStateSnapshot;
  onStateUpdate: (next: RobotStateSnapshot) => void;
}

type DriveMode = 'hold' | 'step';

export function DrivePad({ state, onStateUpdate }: DrivePadProps) {
  const [driveMode, setDriveMode] = useState<DriveMode>('hold');
  const [pressedCmd, setPressedCmd] = useState<DriveCommand | null>(null);
  const activeKeyRef = useRef<DriveCommand | null>(null);

  const sendDrive = useCallback(
    async (cmd: DriveCommand, duration = 0) => {
      try {
        const res = await api.move(cmd, duration);
        onStateUpdate(res.state);
      } catch {
        // State stays synchronized via telemetry WS
      }
    },
    [onStateUpdate],
  );

  const handlePress = useCallback(
    (cmd: DriveCommand) => {
      if (cmd === 'S') {
        setPressedCmd(null);
        void sendDrive('S', 0);
        return;
      }
      setPressedCmd(cmd);
      if (driveMode === 'step') {
        void sendDrive(cmd, 800);
        window.setTimeout(() => setPressedCmd(null), 220);
      } else {
        void sendDrive(cmd, 0);
      }
    },
    [driveMode, sendDrive],
  );

  const handleRelease = useCallback(() => {
    if (driveMode === 'hold' && pressedCmd !== null) {
      setPressedCmd(null);
      void sendDrive('S', 0);
    }
  }, [driveMode, pressedCmd, sendDrive]);

  // Desktop keyboard driving (WASD / Arrow keys / Space)
  useEffect(() => {
    const mapKey = (key: string): DriveCommand | null => {
      const k = key.toLowerCase();
      if (k === 'w' || k === 'arrowup') return 'F';
      if (k === 's' || k === 'arrowdown') return 'B';
      if (k === 'a' || k === 'arrowleft') return 'L';
      if (k === 'd' || k === 'arrowright') return 'R';
      if (k === ' ') return 'S';
      return null;
    };

    const isEditable = (target: EventTarget | null): boolean => {
      if (!(target instanceof HTMLElement)) return false;
      const tag = target.tagName;
      return tag === 'INPUT' || tag === 'TEXTAREA' || target.isContentEditable;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.repeat || isEditable(e.target)) return;
      const cmd = mapKey(e.key);
      if (!cmd) return;
      e.preventDefault();
      activeKeyRef.current = cmd;
      setPressedCmd(cmd === 'S' ? null : cmd);
      void sendDrive(cmd, 0);
    };

    const onKeyUp = (e: KeyboardEvent) => {
      if (isEditable(e.target)) return;
      const cmd = mapKey(e.key);
      if (!cmd || cmd === 'S') return;
      if (activeKeyRef.current === cmd) {
        activeKeyRef.current = null;
        setPressedCmd(null);
        void sendDrive('S', 0);
      }
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    };
  }, [sendDrive]);

  const activeCmd = pressedCmd ?? state.drive.command;

  const padBtnClass = (cmd: DriveCommand) =>
    `flex h-20 w-20 sm:h-[68px] sm:w-[68px] select-none flex-col items-center justify-center rounded-2xl border text-xs font-semibold transition active:scale-95 ${
      activeCmd === cmd
        ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200 shadow-[0_0_20px_rgba(34,211,238,0.2)]'
        : 'border-[#2A3746] bg-[#1F2A35] text-slate-200 hover:border-slate-500'
    }`;

  return (
    <section className="flex flex-col items-center justify-between gap-3 rounded-2xl border border-[#2A3746] bg-[#171F27] p-3.5">
      {/* Mode Switch + Live Command Indicator */}
      <div className="flex w-full items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              activeCmd === 'S' ? 'bg-slate-500' : 'animate-pulse bg-cyan-400'
            }`}
          />
          <span className="text-xs font-semibold text-slate-300 tabular-nums">
            {activeCmd === 'F'
              ? 'Forward'
              : activeCmd === 'B'
                ? 'Reverse'
                : activeCmd === 'L'
                  ? 'Left'
                  : activeCmd === 'R'
                    ? 'Right'
                    : 'Stopped'}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-1 rounded-xl bg-[#131A21] p-1">
          {(['hold', 'step'] as DriveMode[]).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => setDriveMode(mode)}
              className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                driveMode === mode
                  ? 'bg-cyan-500 text-slate-950'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {mode === 'hold' ? 'Hold' : 'Step'}
            </button>
          ))}
        </div>
      </div>

      {/* Tactile 3x3 D-Pad */}
      <div
        className="grid grid-cols-3 gap-3 py-2"
        style={{ touchAction: 'none' }}
        onContextMenu={(e) => e.preventDefault()}
      >
        <div />
        <button
          type="button"
          aria-label="Drive Forward"
          onPointerDown={() => handlePress('F')}
          onPointerUp={handleRelease}
          onPointerCancel={handleRelease}
          onPointerLeave={handleRelease}
          className={padBtnClass('F')}
        >
          <ArrowUp className="h-7 w-7" />
          <span className="mt-0.5 hidden text-[10px] text-slate-400 sm:inline">W</span>
        </button>
        <div />

        <button
          type="button"
          aria-label="Turn Left"
          onPointerDown={() => handlePress('L')}
          onPointerUp={handleRelease}
          onPointerCancel={handleRelease}
          onPointerLeave={handleRelease}
          className={padBtnClass('L')}
        >
          <ArrowLeft className="h-7 w-7" />
          <span className="mt-0.5 hidden text-[10px] text-slate-400 sm:inline">A</span>
        </button>

        <button
          type="button"
          aria-label="Stop Motors"
          onClick={() => handlePress('S')}
          className="flex h-20 w-20 select-none flex-col items-center justify-center rounded-2xl border border-red-500/45 bg-red-500/15 text-red-300 transition hover:bg-red-500/25 active:scale-95 sm:h-[68px] sm:w-[68px]"
        >
          <Square className="h-6 w-6 fill-current" />
        </button>

        <button
          type="button"
          aria-label="Turn Right"
          onPointerDown={() => handlePress('R')}
          onPointerUp={handleRelease}
          onPointerCancel={handleRelease}
          onPointerLeave={handleRelease}
          className={padBtnClass('R')}
        >
          <ArrowRight className="h-7 w-7" />
          <span className="mt-0.5 hidden text-[10px] text-slate-400 sm:inline">D</span>
        </button>

        <div />
        <button
          type="button"
          aria-label="Drive Backward"
          onPointerDown={() => handlePress('B')}
          onPointerUp={handleRelease}
          onPointerCancel={handleRelease}
          onPointerLeave={handleRelease}
          className={padBtnClass('B')}
        >
          <ArrowDown className="h-7 w-7" />
          <span className="mt-0.5 hidden text-[10px] text-slate-400 sm:inline">S</span>
        </button>
        <div />
      </div>

      <p className="hidden text-[11px] text-slate-500 sm:block">
        WASD or Arrow keys · Space to stop
      </p>
    </section>
  );
}
