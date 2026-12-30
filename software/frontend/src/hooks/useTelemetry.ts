import { useEffect, useRef, useState } from 'react';
import { api, ApiError, buildWsUrl } from '../lib/api';
import { DEFAULT_ROBOT_STATE, type RobotStateSnapshot } from '../lib/types';

export interface TelemetryHookResult {
  state: RobotStateSnapshot;
  wsConnected: boolean;
  unauthorized: boolean;
  applyState: (next: RobotStateSnapshot) => void;
}

export function useTelemetry(authVersion: number): TelemetryHookResult {
  const [state, setState] = useState<RobotStateSnapshot>(DEFAULT_ROBOT_STATE);
  const [wsConnected, setWsConnected] = useState(false);
  const [unauthorized, setUnauthorized] = useState(false);
  const retryDelayRef = useRef(1000);

  useEffect(() => {
    let active = true;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;

    const loadInitial = async () => {
      try {
        const snapshot = await api.status();
        if (active) {
          setState(snapshot);
          setUnauthorized(false);
        }
      } catch (err) {
        if (active && err instanceof ApiError && err.status === 401) {
          setUnauthorized(true);
        }
      }
    };

    const connect = () => {
      if (!active) return;
      try {
        ws = new WebSocket(buildWsUrl('/ws/telemetry'));
      } catch {
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        if (!active) return;
        retryDelayRef.current = 1000;
        setWsConnected(true);
        setUnauthorized(false);
      };

      ws.onmessage = (event) => {
        if (!active || typeof event.data !== 'string') return;
        try {
          const snapshot = JSON.parse(event.data) as RobotStateSnapshot;
          setState(snapshot);
        } catch {
          // Ignore malformed frames
        }
      };

      ws.onclose = (event) => {
        if (!active) return;
        setWsConnected(false);
        if (event.code === 4401 || event.code === 1008) {
          setUnauthorized(true);
          return;
        }
        scheduleReconnect();
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    const scheduleReconnect = () => {
      if (!active) return;
      const delay = retryDelayRef.current;
      retryDelayRef.current = Math.min(5000, Math.round(delay * 1.5));
      reconnectTimer = window.setTimeout(connect, delay);
    };

    void loadInitial();
    connect();

    return () => {
      active = false;
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
      }
      ws?.close();
    };
  }, [authVersion]);

  return {
    state,
    wsConnected,
    unauthorized,
    applyState: setState,
  };
}
