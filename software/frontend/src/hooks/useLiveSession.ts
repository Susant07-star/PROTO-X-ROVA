import { useCallback, useEffect, useRef, useState } from 'react';
import { api, buildWsUrl } from '../lib/api';
import { RovaAudioEngine } from '../lib/audioEngine';
import type {
  AudioInputMode,
  AudioOutputMode,
  LiveFeedEntry,
  LiveServerEvent,
  RobotStateSnapshot,
} from '../lib/types';
import {
  captureJpegBase64,
  startCameraStream,
  stopCameraStream,
  type CameraFacing,
} from '../lib/webcam';

const MAX_FEED_ITEMS = 40;

export interface LiveSessionController {
  wsReady: boolean;
  connecting: boolean;
  sessionConnected: boolean;
  modelName: string;
  micActive: boolean;
  micLevel: number;
  pttMode: boolean;
  pttHeld: boolean;
  localSpeakerMuted: boolean;
  cameraActive: boolean;
  cameraFacing: CameraFacing;
  cameraStream: MediaStream | null;
  feed: LiveFeedEntry[];
  lastError: string | null;
  setVideoElement: (el: HTMLVideoElement | null) => void;
  startLive: (opts?: { visionEnabled?: boolean; autonomousMode?: boolean; goal?: string }) => Promise<void>;
  stopLive: () => Promise<void>;
  toggleMic: () => Promise<void>;
  setPttMode: (enabled: boolean) => void;
  setPttHeld: (held: boolean) => void;
  toggleLocalSpeakerMute: () => void;
  toggleCamera: () => Promise<void>;
  flipCamera: () => Promise<void>;
  toggleVision: (enabled: boolean) => Promise<void>;
  lookNow: (prompt?: string) => Promise<void>;
  toggleAutonomous: (enabled: boolean, goal?: string) => Promise<void>;
  setAudioRouting: (input?: AudioInputMode, output?: AudioOutputMode) => Promise<void>;
  sendText: (text: string) => void;
  interrupt: () => void;
  flushLocalAudio: () => void;
  clearError: () => void;
}

export function useLiveSession(
  robotState: RobotStateSnapshot,
  authVersion: number,
  onUnauthorized?: () => void,
): LiveSessionController {
  const [wsReady, setWsReady] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [sessionConnected, setSessionConnected] = useState(false);
  const [modelName, setModelName] = useState('');
  const [micActive, setMicActive] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [pttMode, setPttModeState] = useState(false);
  const [pttHeld, setPttHeldState] = useState(false);
  const [localSpeakerMuted, setLocalSpeakerMuted] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraFacing, setCameraFacing] = useState<CameraFacing>('environment');
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null);
  const [feed, setFeed] = useState<LiveFeedEntry[]>([]);
  const [lastError, setLastError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const audioRef = useRef<RovaAudioEngine | null>(null);
  const videoElRef = useRef<HTMLVideoElement | null>(null);
  const cameraStreamRef = useRef<MediaStream | null>(null);
  const pttModeRef = useRef(false);
  const localSpeakerMutedRef = useRef(false);
  const stateRef = useRef(robotState);
  stateRef.current = robotState;

  if (!audioRef.current) {
    audioRef.current = new RovaAudioEngine();
  }

  const pushFeed = useCallback((entry: Omit<LiveFeedEntry, 'id' | 'ts'>) => {
    setFeed((prev) => {
      if (entry.kind === 'transcript' && entry.role) {
        const last = prev[prev.length - 1];
        if (last && last.kind === 'transcript' && last.role === entry.role && !last.final) {
          const mergedText = entry.final
            ? entry.text
            : `${last.text}${entry.text}`;
          const updated = [...prev];
          updated[updated.length - 1] = {
            ...last,
            text: mergedText,
            final: entry.final,
            ts: Date.now(),
          };
          return updated;
        }
      }
      const next: LiveFeedEntry = {
        ...entry,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        ts: Date.now(),
      };
      return [...prev.slice(-(MAX_FEED_ITEMS - 1)), next];
    });
  }, []);

  const sendJson = useCallback((payload: Record<string, unknown>): boolean => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      return false;
    }
    ws.send(JSON.stringify(payload));
    return true;
  }, []);

  // Maintain persistent /ws/live connection
  useEffect(() => {
    let active = true;
    let reconnectTimer: number | null = null;
    let delay = 1000;

    const connect = () => {
      if (!active) return;
      const ws = new WebSocket(buildWsUrl('/ws/live'));
      ws.binaryType = 'arraybuffer';
      wsRef.current = ws;

      ws.onopen = () => {
        if (!active) return;
        delay = 1000;
        setWsReady(true);
      };

      ws.onmessage = (event) => {
        if (!active) return;
        if (event.data instanceof ArrayBuffer) {
          if (!localSpeakerMutedRef.current) {
            audioRef.current?.playPcm24k(event.data);
          }
          return;
        }
        if (typeof event.data !== 'string') return;
        try {
          const msg = JSON.parse(event.data) as LiveServerEvent;
          if (msg.type === 'session_status') {
            setConnecting(false);
            setSessionConnected(msg.connected);
            setModelName(msg.model);
          } else if (msg.type === 'transcript') {
            const text = msg.text.trim();
            if (text) {
              pushFeed({
                kind: 'transcript',
                role: msg.role,
                text,
                final: msg.final,
              });
            }
          } else if (msg.type === 'tool_call') {
            const argSummary = Object.entries(msg.args)
              .map(([k, v]) => `${k}=${String(v)}`)
              .join(', ');
            pushFeed({
              kind: 'tool',
              toolName: msg.name,
              toolResult: msg.result,
              text: argSummary || 'executed',
            });
          } else if (msg.type === 'interrupted') {
            audioRef.current?.flushPlayback();
          } else if (msg.type === 'error') {
            setConnecting(false);
            setLastError(msg.message);
            pushFeed({ kind: 'error', text: msg.message });
          }
        } catch {
          // Ignore invalid JSON frames
        }
      };

      ws.onclose = (event) => {
        if (!active) return;
        setWsReady(false);
        setConnecting(false);
        setSessionConnected(false);
        if (event.code === 4401 || event.code === 1008) {
          onUnauthorized?.();
          return;
        }
        reconnectTimer = window.setTimeout(connect, delay);
        delay = Math.min(5000, Math.round(delay * 1.5));
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();

    return () => {
      active = false;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [authVersion, onUnauthorized, pushFeed]);

  // Dispose media resources on unmount
  useEffect(() => {
    return () => {
      audioRef.current?.dispose();
      stopCameraStream(cameraStreamRef.current);
      cameraStreamRef.current = null;
    };
  }, []);

  // Stream ~1 FPS camera frames to VisionHub whenever Cam is ON (supports 2-phone setup:
  // Phone A streams camera to /video_feed & Look snapshots; backend gates Gemini vision_enabled).
  useEffect(() => {
    if (!cameraActive) return;
    const sendFrame = () => {
      const jpeg = captureJpegBase64(videoElRef.current, 640, 0.72);
      if (jpeg) {
        sendJson({ type: 'video_frame', jpeg_b64: jpeg });
      }
    };
    const initial = window.setTimeout(sendFrame, 350);
    const timer = window.setInterval(sendFrame, 1000);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(timer);
    };
  }, [cameraActive, sendJson]);

  const setVideoElement = useCallback((el: HTMLVideoElement | null) => {
    videoElRef.current = el;
    if (el && cameraStreamRef.current && el.srcObject !== cameraStreamRef.current) {
      el.srcObject = cameraStreamRef.current;
      void el.play().catch(() => {});
    }
  }, []);

  const startMicInternal = useCallback(async () => {
    const engine = audioRef.current;
    if (!engine) return;
    engine.setMicMuted(pttModeRef.current);
    await engine.startMic(
      (chunk) => {
        const ws = wsRef.current;
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(chunk);
        }
      },
      (lvl) => setMicLevel(lvl),
    );
    setMicActive(true);
  }, []);

  const stopMicInternal = useCallback(() => {
    audioRef.current?.stopMic();
    setMicActive(false);
    setMicLevel(0);
    setPttHeldState(false);
  }, []);

  const startCameraInternal = useCallback(async (facing: CameraFacing) => {
    stopCameraStream(cameraStreamRef.current);
    const stream = await startCameraStream(facing);
    cameraStreamRef.current = stream;
    setCameraStream(stream);
    setCameraActive(true);
    if (videoElRef.current) {
      videoElRef.current.srcObject = stream;
      void videoElRef.current.play().catch(() => {});
    }
  }, []);

  const stopCameraInternal = useCallback(() => {
    stopCameraStream(cameraStreamRef.current);
    cameraStreamRef.current = null;
    setCameraStream(null);
    setCameraActive(false);
    if (videoElRef.current) {
      videoElRef.current.srcObject = null;
    }
    sendJson({ type: 'camera_stop' });
  }, [sendJson]);

  const startLive = useCallback(
    async (opts?: { visionEnabled?: boolean; autonomousMode?: boolean; goal?: string }) => {
      if (connecting) return;
      setLastError(null);
      setConnecting(true);
      try {
        await audioRef.current?.unlockPlayback();
      } catch {
        // Ignore if browser delays audio unlock
      }

      const visionEnabled = opts?.visionEnabled ?? stateRef.current.vision_enabled;
      const autonomousMode = opts?.autonomousMode ?? stateRef.current.autonomous_mode;

      const sent = sendJson({
        type: 'session_start',
        vision_enabled: visionEnabled,
        autonomous_mode: autonomousMode,
        goal: opts?.goal ?? stateRef.current.autonomous_goal,
      });
      if (!sent) {
        setConnecting(false);
        setLastError('Live socket offline');
        return;
      }

      if (stateRef.current.audio_input === 'browser') {
        audioRef.current?.setMicMuted(pttModeRef.current);
        if (!micActive) {
          try {
            await startMicInternal();
          } catch (err) {
            setLastError(err instanceof Error ? err.message : 'Mic unavailable');
          }
        }
      }
    },
    [connecting, micActive, sendJson, startMicInternal],
  );

  const stopLive = useCallback(async () => {
    setConnecting(false);
    sendJson({ type: 'session_stop' });
    stopMicInternal();
    audioRef.current?.flushPlayback();
  }, [sendJson, stopMicInternal]);

  const toggleMic = useCallback(async () => {
    setLastError(null);
    if (micActive) {
      stopMicInternal();
      return;
    }
    try {
      await startMicInternal();
    } catch (err) {
      setLastError(err instanceof Error ? err.message : 'Mic unavailable');
    }
  }, [micActive, startMicInternal, stopMicInternal]);

  const setPttMode = useCallback((enabled: boolean) => {
    pttModeRef.current = enabled;
    setPttModeState(enabled);
    setPttHeldState(false);
    audioRef.current?.setMicMuted(enabled);
  }, []);

  const setPttHeld = useCallback(
    (held: boolean) => {
      if (!pttModeRef.current) return;
      setPttHeldState(held);
      audioRef.current?.setMicMuted(!held);
      if (!held) {
        sendJson({ type: 'audio_end' });
      }
    },
    [sendJson],
  );

  const toggleLocalSpeakerMute = useCallback(() => {
    setLocalSpeakerMuted((prev) => {
      const next = !prev;
      localSpeakerMutedRef.current = next;
      if (next) {
        audioRef.current?.flushPlayback();
      }
      return next;
    });
  }, []);

  const toggleCamera = useCallback(async () => {
    setLastError(null);
    if (cameraActive) {
      stopCameraInternal();
      return;
    }
    try {
      await startCameraInternal(cameraFacing);
      // Turning the camera ON should also enable Live Vision automatically so Gemini sees you immediately
      if (!stateRef.current.vision_enabled) {
        if (!sendJson({ type: 'set_vision_enabled', enabled: true })) {
          await api.setVisionEnabled(true);
        }
      }
    } catch (err) {
      setLastError(err instanceof Error ? err.message : 'Camera unavailable');
    }
  }, [cameraActive, cameraFacing, sendJson, startCameraInternal, stopCameraInternal]);

  const flipCamera = useCallback(async () => {
    const nextFacing: CameraFacing = cameraFacing === 'environment' ? 'user' : 'environment';
    setCameraFacing(nextFacing);
    if (cameraActive) {
      try {
        await startCameraInternal(nextFacing);
      } catch (err) {
        setLastError(err instanceof Error ? err.message : 'Cannot switch camera');
      }
    }
  }, [cameraActive, cameraFacing, startCameraInternal]);

  const toggleVision = useCallback(
    async (enabled: boolean) => {
      setLastError(null);
      if (!sendJson({ type: 'set_vision_enabled', enabled })) {
        await api.setVisionEnabled(enabled);
      }
      // Only auto-start this device's camera if no other camera (e.g. Phone A / ESP32-CAM) is already live
      if (enabled && !cameraActive && !stateRef.current.camera_connected) {
        try {
          await startCameraInternal(cameraFacing);
        } catch {
          // Camera may come from another phone / ESP32-CAM or user declined
        }
      }
    },
    [cameraActive, cameraFacing, sendJson, startCameraInternal],
  );

  const lookNow = useCallback(
    async (prompt?: string) => {
      setLastError(null);
      const jpeg = captureJpegBase64(videoElRef.current, 640, 0.78);
      if (jpeg && sendJson({ type: 'vision_snapshot', jpeg_b64: jpeg, prompt })) {
        pushFeed({ kind: 'tool', toolName: 'vision_snapshot', text: 'Sent 1 frame' });
        return;
      }
      try {
        await api.visionSnapshot(jpeg ?? undefined, prompt);
        pushFeed({ kind: 'tool', toolName: 'vision_snapshot', text: 'Sent 1 frame' });
      } catch (err) {
        setLastError(err instanceof Error ? err.message : 'No camera frame');
      }
    },
    [pushFeed, sendJson],
  );

  const toggleAutonomous = useCallback(
    async (enabled: boolean, goal = '') => {
      setLastError(null);
      if (!sendJson({ type: 'set_autonomous_mode', enabled, goal })) {
        await api.setAutonomous(enabled, goal);
      }
      if (enabled && !cameraActive && !stateRef.current.camera_connected) {
        try {
          await startCameraInternal(cameraFacing);
        } catch {
          // Ignore if another phone or hardware camera is used instead
        }
      }
    },
    [cameraActive, cameraFacing, sendJson, startCameraInternal],
  );

  const setAudioRouting = useCallback(
    async (input?: AudioInputMode, output?: AudioOutputMode) => {
      setLastError(null);
      if (!sendJson({ type: 'set_audio_routing', input, output })) {
        await api.setAudioRouting({ input, output });
      }
    },
    [sendJson],
  );

  const sendText = useCallback(
    (text: string) => {
      const cleaned = text.trim();
      if (!cleaned) return;
      setLastError(null);
      void audioRef.current?.unlockPlayback().catch(() => {});
      pushFeed({ kind: 'transcript', role: 'user', text: cleaned, final: true });
      if (!sendJson({ type: 'text', text: cleaned })) {
        setLastError('Live socket offline');
      }
    },
    [pushFeed, sendJson],
  );

  const interrupt = useCallback(() => {
    audioRef.current?.flushPlayback();
    sendJson({ type: 'interrupt' });
  }, [sendJson]);

  const flushLocalAudio = useCallback(() => {
    audioRef.current?.flushPlayback();
  }, []);

  const clearError = useCallback(() => setLastError(null), []);

  return {
    wsReady,
    connecting,
    sessionConnected,
    modelName,
    micActive,
    micLevel,
    pttMode,
    pttHeld,
    localSpeakerMuted,
    cameraActive,
    cameraFacing,
    cameraStream,
    feed,
    lastError,
    setVideoElement,
    startLive,
    stopLive,
    toggleMic,
    setPttMode,
    setPttHeld,
    toggleLocalSpeakerMute,
    toggleCamera,
    flipCamera,
    toggleVision,
    lookNow,
    toggleAutonomous,
    setAudioRouting,
    sendText,
    interrupt,
    flushLocalAudio,
    clearError,
  };
}
