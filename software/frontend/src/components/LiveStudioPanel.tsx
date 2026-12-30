import {
  Camera,
  Eye,
  EyeOff,
  Mic,
  MicOff,
  Power,
  Send,
  SlidersHorizontal,
  Sparkles,
  SwitchCamera,
  Video,
  VideoOff,
  Volume2,
  VolumeX,
  Wrench,
  X,
} from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import type { LiveSessionController } from '../hooks/useLiveSession';
import { buildMediaUrl } from '../lib/api';
import type { AudioOutputMode, RobotStateSnapshot } from '../lib/types';
import { hasCameraSupport } from '../lib/webcam';

interface LiveStudioPanelProps {
  state: RobotStateSnapshot;
  live: LiveSessionController;
}

export function LiveStudioPanel({ state, live }: LiveStudioPanelProps) {
  const [textInput, setTextInput] = useState('');
  const [goalInput, setGoalInput] = useState(state.autonomous_goal || '');
  const [showRouting, setShowRouting] = useState(false);
  const feedEndRef = useRef<HTMLDivElement | null>(null);
  const mediaSupported = hasCameraSupport();

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [live.feed.length]);

  useEffect(() => {
    if (state.autonomous_goal && !goalInput) {
      setGoalInput(state.autonomous_goal);
    }
  }, [state.autonomous_goal, goalInput]);

  const handleSendText = (e: FormEvent) => {
    e.preventDefault();
    if (!textInput.trim()) return;
    live.sendText(textInput);
    setTextInput('');
  };

  const handleSessionToggle = () => {
    if (live.sessionConnected) {
      void live.stopLive();
    } else {
      void live.startLive({
        visionEnabled: state.vision_enabled,
        autonomousMode: state.autonomous_mode,
        goal: goalInput,
      });
    }
  };

  const handleAutoToggle = () => {
    void live.toggleAutonomous(!state.autonomous_mode, goalInput.trim());
  };

  // Show remote /video_feed whenever another phone (2-phone setup) or ESP32-CAM is streaming
  const showRemoteMjpeg = !live.cameraActive && state.camera_connected;

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {/* Primary Live Control Strip */}
      <section className="rounded-2xl border border-[#2A3746] bg-[#171F27] p-3">
        <div className="flex items-center gap-2.5">
          {/* Main Connect / Live Toggle */}
          <button
            type="button"
            onClick={handleSessionToggle}
            disabled={!live.wsReady || live.connecting}
            className={`relative flex h-12 flex-1 items-center justify-center gap-2 rounded-xl border text-sm font-semibold transition active:scale-[0.98] disabled:opacity-60 ${
              live.sessionConnected
                ? 'border-cyan-400/60 bg-cyan-500/15 text-cyan-200 shadow-[0_0_20px_rgba(34,211,238,0.16)]'
                : 'border-cyan-400/40 bg-cyan-500 text-slate-950 hover:bg-cyan-400'
            }`}
          >
            <Power className="h-4 w-4 shrink-0" />
            <span>
              {live.connecting ? 'Connecting…' : live.sessionConnected ? 'End Live' : 'Start Live'}
            </span>
            {live.sessionConnected && (
              <span className="ml-1 flex items-end gap-0.5">
                {[0.3, 0.65, 1].map((mult, idx) => (
                  <span
                    key={idx}
                    className="w-1 rounded-full bg-cyan-300 transition-all duration-75"
                    style={{
                      height: `${Math.max(4, Math.round(live.micLevel * 18 * mult))}px`,
                    }}
                  />
                ))}
              </span>
            )}
          </button>

          {/* Mic Toggle */}
          <button
            type="button"
            onClick={() => void live.toggleMic()}
            aria-label={live.micActive ? 'Mute microphone' : 'Enable microphone'}
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border transition active:scale-95 ${
              live.micActive
                ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-300'
                : 'border-[#2A3746] bg-[#1F2A35] text-slate-300 hover:border-slate-500'
            }`}
          >
            {live.micActive ? <Mic className="h-5 w-5" /> : <MicOff className="h-5 w-5" />}
          </button>

          {/* Barge-in / Cut Speech */}
          {live.sessionConnected && (
            <button
              type="button"
              onClick={live.interrupt}
              aria-label="Interrupt speech"
              title="Interrupt ROVA"
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-[#2A3746] bg-[#1F2A35] text-slate-300 transition hover:border-amber-400/50 hover:text-amber-300 active:scale-95"
            >
              <VolumeX className="h-5 w-5" />
            </button>
          )}

          {/* Audio Routing Drawer Toggle */}
          <button
            type="button"
            onClick={() => setShowRouting((prev) => !prev)}
            aria-label="Audio settings"
            title="Audio routing & mic mode"
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border transition active:scale-95 ${
              showRouting
                ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-300'
                : 'border-[#2A3746] bg-[#1F2A35] text-slate-300 hover:border-slate-500'
            }`}
          >
            <SlidersHorizontal className="h-5 w-5" />
          </button>
        </div>

        {/* Quick Mode Bar: Vision / Look / Auto / Cam */}
        <div className="mt-2.5 grid grid-cols-4 gap-2">
          <button
            type="button"
            onClick={() => void live.toggleVision(!state.vision_enabled)}
            className={`flex h-10 items-center justify-center gap-1.5 rounded-xl border text-xs font-medium transition active:scale-95 ${
              state.vision_enabled
                ? 'border-cyan-400/45 bg-cyan-500/12 text-cyan-200'
                : 'border-[#2A3746] bg-[#1F2A35] text-slate-400'
            }`}
          >
            {state.vision_enabled ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
            <span>Vision</span>
          </button>

          <button
            type="button"
            onClick={() => void live.lookNow()}
            className="flex h-10 items-center justify-center gap-1.5 rounded-xl border border-[#2A3746] bg-[#1F2A35] text-xs font-medium text-slate-200 transition hover:border-cyan-400/45 hover:text-cyan-200 active:scale-95"
          >
            <Camera className="h-4 w-4" />
            <span>Look</span>
          </button>

          <button
            type="button"
            onClick={handleAutoToggle}
            className={`flex h-10 items-center justify-center gap-1.5 rounded-xl border text-xs font-medium transition active:scale-95 ${
              state.autonomous_mode
                ? 'border-amber-400/60 bg-amber-500/15 text-amber-300'
                : 'border-[#2A3746] bg-[#1F2A35] text-slate-300'
            }`}
          >
            <Sparkles className="h-4 w-4" />
            <span>Auto</span>
          </button>

          <button
            type="button"
            onClick={() => void live.toggleCamera()}
            className={`flex h-10 items-center justify-center gap-1.5 rounded-xl border text-xs font-medium transition active:scale-95 ${
              live.cameraActive
                ? 'border-emerald-400/45 bg-emerald-500/15 text-emerald-300'
                : 'border-[#2A3746] bg-[#1F2A35] text-slate-300'
            }`}
          >
            {live.cameraActive ? <Video className="h-4 w-4" /> : <VideoOff className="h-4 w-4" />}
            <span>Cam</span>
          </button>
        </div>

        {/* Hold-to-Talk bar when PTT enabled */}
        {live.pttMode && live.micActive && (
          <button
            type="button"
            onPointerDown={() => live.setPttHeld(true)}
            onPointerUp={() => live.setPttHeld(false)}
            onPointerCancel={() => live.setPttHeld(false)}
            onPointerLeave={() => live.setPttHeld(false)}
            className={`mt-2.5 flex h-12 w-full select-none items-center justify-center gap-2 rounded-xl border text-sm font-semibold transition ${
              live.pttHeld
                ? 'border-emerald-400 bg-emerald-500/25 text-emerald-200'
                : 'border-[#2A3746] bg-[#1F2A35] text-slate-200'
            }`}
            style={{ touchAction: 'none' }}
          >
            <Mic className="h-4 w-4" />
            <span>{live.pttHeld ? 'Listening…' : 'Hold to Talk'}</span>
          </button>
        )}

        {/* Compact Speaker Routing & Mic Mode Panel */}
        {showRouting && (
          <div className="mt-2.5 space-y-2 rounded-xl border border-[#2A3746] bg-[#131A21] p-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs text-slate-400">
                <Volume2 className="h-3.5 w-3.5" /> Speaker
              </span>
              <div className="grid grid-cols-3 gap-1 rounded-lg bg-[#1F2A35] p-0.5">
                {(['browser', 'esp32', 'both'] as AudioOutputMode[]).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => void live.setAudioRouting('browser', mode)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                      state.audio_output === mode
                        ? 'bg-cyan-500 text-slate-950'
                        : 'text-slate-300 hover:text-white'
                    }`}
                  >
                    {mode === 'browser' ? 'Phone' : mode === 'esp32' ? 'Robot' : 'Both'}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs text-slate-400">
                <Mic className="h-3.5 w-3.5" /> Mic Mode
              </span>
              <div className="grid grid-cols-2 gap-1 rounded-lg bg-[#1F2A35] p-0.5">
                <button
                  type="button"
                  onClick={() => live.setPttMode(false)}
                  className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                    !live.pttMode ? 'bg-cyan-500 text-slate-950' : 'text-slate-300'
                  }`}
                >
                  Hands-Free
                </button>
                <button
                  type="button"
                  onClick={() => live.setPttMode(true)}
                  className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                    live.pttMode ? 'bg-cyan-500 text-slate-950' : 'text-slate-300'
                  }`}
                >
                  Push-to-Talk
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs text-slate-400">
                <VolumeX className="h-3.5 w-3.5" /> This Device
              </span>
              <div className="grid grid-cols-2 gap-1 rounded-lg bg-[#1F2A35] p-0.5">
                <button
                  type="button"
                  onClick={() => {
                    if (live.localSpeakerMuted) live.toggleLocalSpeakerMute();
                  }}
                  className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                    !live.localSpeakerMuted ? 'bg-cyan-500 text-slate-950' : 'text-slate-300'
                  }`}
                >
                  Audio On
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (!live.localSpeakerMuted) live.toggleLocalSpeakerMute();
                  }}
                  className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                    live.localSpeakerMuted ? 'bg-amber-400 text-slate-950' : 'text-slate-300'
                  }`}
                >
                  Mute Phone
                </button>
              </div>
            </div>

            <p className="text-[11px] text-slate-500">
              During motion, speech plays on Phone speaker. Mute camera-only phone in 2-phone mode.
            </p>
          </div>
        )}

        {/* Autonomous Goal Strip (only when Auto is active) */}
        {state.autonomous_mode && (
          <div className="mt-2.5 flex items-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-2">
            <Sparkles className="h-4 w-4 shrink-0 text-amber-300" />
            <input
              type="text"
              value={goalInput}
              onChange={(e) => setGoalInput(e.target.value)}
              placeholder="Goal (e.g. Greet visitors)"
              className="min-w-0 flex-1 bg-transparent text-xs text-amber-100 placeholder:text-amber-300/60 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => void live.toggleAutonomous(true, goalInput.trim())}
              className="rounded-lg bg-amber-400 px-2.5 py-1 text-xs font-semibold text-slate-950"
            >
              Set
            </button>
          </div>
        )}

        {/* Short Error / HTTPS Notice */}
        {(live.lastError || !mediaSupported) && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-amber-500/35 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-200">
            <span className="truncate">
              {live.lastError || 'Use HTTPS on phone LAN for mic & camera'}
            </span>
            {live.lastError && (
              <button
                type="button"
                onClick={live.clearError}
                className="shrink-0 text-amber-300 hover:text-white"
                aria-label="Dismiss"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        )}
      </section>

      {/* Compact Live Camera Feed (only shown when active) */}
      {(live.cameraActive || showRemoteMjpeg) && (
        <section className="relative overflow-hidden rounded-2xl border border-[#2A3746] bg-black">
          <div className="aspect-video max-h-48 w-full sm:max-h-56">
            {live.cameraActive ? (
              <video
                ref={live.setVideoElement}
                autoPlay
                playsInline
                muted
                className="h-full w-full object-cover"
              />
            ) : (
              <img
                src={buildMediaUrl('/video_feed')}
                alt="Robot camera"
                className="h-full w-full object-cover"
              />
            )}
          </div>
          <div className="absolute top-2 left-2 flex items-center gap-1.5 rounded-full bg-black/65 px-2.5 py-1 text-[11px] font-medium text-slate-100 backdrop-blur">
            <span
              className={`h-2 w-2 rounded-full ${
                state.vision_enabled ? 'animate-pulse bg-cyan-400' : 'bg-slate-400'
              }`}
            />
            {state.vision_enabled ? '1 FPS Live' : 'Preview'}
          </div>
          {live.cameraActive && (
            <button
              type="button"
              onClick={() => void live.flipCamera()}
              aria-label="Switch camera"
              className="absolute top-2 right-2 flex h-9 w-9 items-center justify-center rounded-full bg-black/65 text-white backdrop-blur transition active:scale-95"
            >
              <SwitchCamera className="h-4 w-4" />
            </button>
          )}
        </section>
      )}

      {/* Live Transcript + Tool Activity Feed */}
      <section className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border border-[#2A3746] bg-[#171F27]">
        <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-3">
          {live.feed.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
              <p className="text-xs text-slate-400">
                {live.sessionConnected ? 'Listening…' : 'Tap Start Live or send a message'}
              </p>
              <div className="flex flex-wrap justify-center gap-1.5">
                {['Wave hello', 'Status check', 'Look around'].map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => live.sendText(chip)}
                    className="rounded-full border border-[#2A3746] bg-[#1F2A35] px-3 py-1 text-xs text-slate-300 transition hover:border-cyan-400/40 hover:text-cyan-200"
                  >
                    {chip}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {live.feed.map((item) => {
                if (item.kind === 'tool') {
                  return (
                    <div key={item.id} className="flex justify-center">
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-200">
                        <Wrench className="h-3 w-3" />
                        <span>{item.toolName}</span>
                        {item.text && <span className="text-cyan-300/75">({item.text})</span>}
                      </span>
                    </div>
                  );
                }
                if (item.kind === 'error') {
                  return (
                    <div key={item.id} className="flex justify-center">
                      <span className="rounded-xl border border-red-500/35 bg-red-500/10 px-3 py-1 text-xs text-red-200">
                        {item.text}
                      </span>
                    </div>
                  );
                }
                const isUser = item.role === 'user';
                return (
                  <div
                    key={item.id}
                    className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-sm leading-snug ${
                        isUser
                          ? 'rounded-br-md bg-[#243240] text-slate-100'
                          : 'rounded-bl-md border border-cyan-500/20 bg-cyan-500/10 text-slate-100'
                      }`}
                    >
                      {item.text}
                    </div>
                  </div>
                );
              })}
              <div ref={feedEndRef} />
            </>
          )}
        </div>

        {/* Bottom Text Input */}
        <form
          onSubmit={handleSendText}
          className="flex items-center gap-2 border-t border-[#2A3746] bg-[#131A21] p-2"
        >
          <input
            type="text"
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            placeholder="Message ROVA…"
            className="h-10 min-w-0 flex-1 rounded-xl border border-[#2A3746] bg-[#1F2A35] px-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/60 focus:outline-none"
          />
          <button
            type="submit"
            disabled={!textInput.trim()}
            aria-label="Send message"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-cyan-500 text-slate-950 transition hover:bg-cyan-400 active:scale-95 disabled:opacity-40"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </section>
    </div>
  );
}
