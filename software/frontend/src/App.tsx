import { Bot, Gamepad2, Hand, Mic, Eye, EyeOff } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { ArmControls } from './components/ArmControls';
import { AuthModal } from './components/AuthModal';
import { DrivePad } from './components/DrivePad';
import { HeaderBar } from './components/HeaderBar';
import { LiveStudioPanel } from './components/LiveStudioPanel';
import { RobotVisualizer2D } from './components/RobotVisualizer2D';
import { useLiveSession } from './hooks/useLiveSession';
import { useTelemetry } from './hooks/useTelemetry';
import { api, getApiToken, setApiToken } from './lib/api';

type MobileTab = 'live' | 'drive' | 'arms' | 'sim';
type DesktopControlTab = 'drive' | 'arms';

export default function App() {
  const [mobileTab, setMobileTab] = useState<MobileTab>('live');
  const [desktopTab, setDesktopTab] = useState<DesktopControlTab>('drive');
  const [showDesktopSim, setShowDesktopSim] = useState(true);

  const [authRequired, setAuthRequired] = useState(false);
  const [authVersion, setAuthVersion] = useState(0);
  const [authError, setAuthError] = useState<string | null>(null);

  const telemetry = useTelemetry(authVersion);

  const handleUnauthorized = useCallback(() => {
    setAuthRequired(true);
    setAuthError('Invalid or missing token');
  }, []);

  const live = useLiveSession(telemetry.state, authVersion, handleUnauthorized);

  useEffect(() => {
    let active = true;
    const checkHealth = async () => {
      try {
        const res = await api.health();
        if (active && res.auth_required && !getApiToken()) {
          setAuthRequired(true);
        }
      } catch {
        // Server will reconnect via WS hooks
      }
    };
    void checkHealth();
    return () => {
      active = false;
    };
  }, []);

  const showAuthModal = (authRequired && !getApiToken()) || telemetry.unauthorized;

  const handleAuthSubmit = (token: string) => {
    setApiToken(token);
    setAuthError(null);
    setAuthRequired(false);
    setAuthVersion((v) => v + 1);
  };

  const handleEmergencyStop = async () => {
    live.flushLocalAudio();
    try {
      const res = await api.stop();
      telemetry.applyState(res.state);
    } catch {
      // Fallback interrupt via live WS
      live.interrupt();
    }
  };

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-[#0F1419] text-slate-100">
      <HeaderBar
        state={telemetry.state}
        wsConnected={telemetry.wsConnected}
        onEmergencyStop={handleEmergencyStop}
      />

      {/* Mobile-First View (< 1024px): Single focused tab, 2D Sim optional */}
      <main className="min-h-0 flex-1 overflow-y-auto p-3 lg:hidden">
        {mobileTab === 'live' && (
          <div className="h-full">
            <LiveStudioPanel state={telemetry.state} live={live} />
          </div>
        )}
        {mobileTab === 'drive' && (
          <div className="mx-auto max-w-md space-y-3">
            <DrivePad state={telemetry.state} onStateUpdate={telemetry.applyState} />
          </div>
        )}
        {mobileTab === 'arms' && (
          <div className="mx-auto max-w-lg space-y-3">
            <ArmControls state={telemetry.state} onStateUpdate={telemetry.applyState} />
          </div>
        )}
        {mobileTab === 'sim' && (
          <div className="mx-auto max-w-lg space-y-3">
            <RobotVisualizer2D state={telemetry.state} />
          </div>
        )}
      </main>

      {/* Desktop Studio View (>= 1024px) */}
      <main className="hidden min-h-0 flex-1 grid-cols-12 gap-4 overflow-hidden p-4 lg:grid">
        <div className="col-span-7 flex min-h-0 flex-col">
          <LiveStudioPanel state={telemetry.state} live={live} />
        </div>

        <div className="col-span-5 flex min-h-0 flex-col gap-3 overflow-y-auto pr-1">
          <div className="flex items-center justify-between gap-2">
            <div className="grid grid-cols-2 gap-1 rounded-xl border border-[#2A3746] bg-[#171F27] p-1">
              <button
                type="button"
                onClick={() => setDesktopTab('drive')}
                className={`flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  desktopTab === 'drive'
                    ? 'bg-cyan-500 text-slate-950'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                <Gamepad2 className="h-3.5 w-3.5" />
                Drive
              </button>
              <button
                type="button"
                onClick={() => setDesktopTab('arms')}
                className={`flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  desktopTab === 'arms'
                    ? 'bg-cyan-500 text-slate-950'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                <Hand className="h-3.5 w-3.5" />
                Arms & Gestures
              </button>
            </div>

            <button
              type="button"
              onClick={() => setShowDesktopSim((v) => !v)}
              className="flex items-center gap-1.5 rounded-xl border border-[#2A3746] bg-[#171F27] px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-cyan-400/40 hover:text-cyan-200"
            >
              {showDesktopSim ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              2D Sim
            </button>
          </div>

          {showDesktopSim && <RobotVisualizer2D state={telemetry.state} compact />}

          {desktopTab === 'drive' ? (
            <DrivePad state={telemetry.state} onStateUpdate={telemetry.applyState} />
          ) : (
            <ArmControls state={telemetry.state} onStateUpdate={telemetry.applyState} />
          )}
        </div>
      </main>

      {/* Mobile Bottom Tab Bar */}
      <nav
        aria-label="Primary navigation"
        className="pb-safe grid shrink-0 grid-cols-4 border-t border-[#2A3746] bg-[#131A21]/95 px-2 pt-1.5 backdrop-blur-md lg:hidden"
      >
        {(
          [
            { id: 'live', label: 'Live', icon: Mic },
            { id: 'drive', label: 'Drive', icon: Gamepad2 },
            { id: 'arms', label: 'Arms', icon: Hand },
            { id: 'sim', label: '2D Sim', icon: Bot },
          ] as const
        ).map(({ id, label, icon: Icon }) => {
          const active = mobileTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setMobileTab(id)}
              className={`flex flex-col items-center justify-center gap-0.5 rounded-xl py-1.5 text-[11px] font-medium transition ${
                active ? 'text-cyan-300' : 'text-slate-400'
              }`}
            >
              <Icon className={`h-5 w-5 ${active ? 'stroke-[2.25]' : ''}`} />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      <AuthModal open={showAuthModal} error={authError} onSubmit={handleAuthSubmit} />
    </div>
  );
}
