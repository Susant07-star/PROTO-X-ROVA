import type {
  AudioInputMode,
  AudioOutputMode,
  DriveCommand,
  GestureName,
  HealthResponse,
  JointCode,
  ReminderItem,
  RobotStateSnapshot,
} from './types';

const TOKEN_STORAGE_KEY = 'rova_api_token';

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export function getApiToken(): string {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY) ?? '';
  } catch {
    return '';
  }
}

export function setApiToken(token: string): void {
  try {
    const trimmed = token.trim();
    if (trimmed) {
      localStorage.setItem(TOKEN_STORAGE_KEY, trimmed);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage failures in restricted browser modes
  }
}

export function clearApiToken(): void {
  setApiToken('');
}

export function buildWsUrl(path: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const url = new URL(`${protocol}//${window.location.host}${path}`);
  const token = getApiToken();
  if (token) {
    url.searchParams.set('token', token);
  }
  return url.toString();
}

export function buildMediaUrl(path: string): string {
  const url = new URL(path, window.location.origin);
  const token = getApiToken();
  if (token) {
    url.searchParams.set('token', token);
  }
  return url.toString();
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const token = getApiToken();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errData = (await res.json()) as { detail?: string };
      if (errData.detail) detail = errData.detail;
    } catch {
      // Fallback to status message
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => requestJson<HealthResponse>('/api/health'),

  status: () => requestJson<RobotStateSnapshot>('/api/status'),

  move: (cmd: DriveCommand, duration = 0) =>
    requestJson<{ ok: boolean; state: RobotStateSnapshot }>('/api/move', {
      method: 'POST',
      body: JSON.stringify({ cmd, duration }),
    }),

  setArmJoint: (joint: JointCode, angle: number) =>
    requestJson<{ ok: boolean; joint: JointCode; angle: number; state: RobotStateSnapshot }>(
      '/api/arm',
      {
        method: 'POST',
        body: JSON.stringify({ joint, angle: Math.round(angle) }),
      },
    ),

  gesture: (gesture: GestureName) =>
    requestJson<{ ok: boolean; gesture: GestureName }>('/api/gesture', {
      method: 'POST',
      body: JSON.stringify({ gesture }),
    }),

  stop: () =>
    requestJson<{ ok: boolean; stopped: boolean; state: RobotStateSnapshot }>('/api/stop', {
      method: 'POST',
      body: JSON.stringify({}),
    }),

  setAudioRouting: (payload: { input?: AudioInputMode; output?: AudioOutputMode }) =>
    requestJson<{ ok: boolean; state: RobotStateSnapshot }>('/api/audio-routing', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  setVisionEnabled: (enabled: boolean) =>
    requestJson<{ ok: boolean; vision_enabled: boolean; state: RobotStateSnapshot }>(
      '/api/vision/toggle',
      {
        method: 'POST',
        body: JSON.stringify({ enabled }),
      },
    ),

  visionSnapshot: (jpeg_b64?: string, prompt?: string) =>
    requestJson<{ ok: boolean; sent_to_gemini: boolean }>('/api/vision/snapshot', {
      method: 'POST',
      body: JSON.stringify({ jpeg_b64, prompt }),
    }),

  setAutonomous: (enabled: boolean, goal = '') =>
    requestJson<{ ok: boolean; autonomous_mode: boolean; state: RobotStateSnapshot }>(
      '/api/autonomous',
      {
        method: 'POST',
        body: JSON.stringify({ enabled, goal }),
      },
    ),

  reminders: () => requestJson<{ reminders: ReminderItem[] }>('/api/reminders'),

  dismissReminder: (id: string) =>
    requestJson<{ ok: boolean; id: string }>('/api/reminders/dismiss', {
      method: 'POST',
      body: JSON.stringify({ id }),
    }),
};
