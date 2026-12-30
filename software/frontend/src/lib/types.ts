export type DriveCommand = 'F' | 'B' | 'L' | 'R' | 'S' | 'X';

export type JointCode = 'LS' | 'LE' | 'LW' | 'LG' | 'RS' | 'RE' | 'RW' | 'RG';

export type GestureName =
  | 'wave'
  | 'hands_up'
  | 'hands_down'
  | 'open_grippers'
  | 'close_grippers'
  | 'salute'
  | 'handshake';

export type AudioInputMode = 'browser' | 'esp32';
export type AudioOutputMode = 'browser' | 'esp32' | 'both';
export type RovaMode = 'simulation' | 'hardware' | 'hybrid';
export type ActiveBackend = 'simulation' | 'hardware' | 'hybrid';

export interface DriveState {
  command: DriveCommand;
  until_ts: number;
}

export type ArmJoints = Record<JointCode, number>;

export interface RobotStateSnapshot {
  mode: RovaMode;
  active_backend: ActiveBackend;
  esp32_chassis_connected: boolean;
  esp32_arm_connected: boolean;
  camera_connected: boolean;
  camera_source: string;
  gemini_connected: boolean;
  vision_enabled: boolean;
  autonomous_mode: boolean;
  autonomous_goal: string;
  audio_input: AudioInputMode;
  audio_output: AudioOutputMode;
  temp_legs_c: number | null;
  temp_arms_c: number | null;
  obstacle_blocked: boolean;
  drive: DriveState;
  joints: ArmJoints;
}

export interface HealthResponse {
  status: 'ok';
  auth_required: boolean;
}

export interface ReminderItem {
  id: string;
  time_24h: string;
  message: string;
  created_at: string;
  dismissed: boolean;
}

export interface JointSpec {
  code: JointCode;
  side: 'left' | 'right';
  label: string;
  channel: number;
  min: number;
  max: number;
  home: number;
  isGripper?: boolean;
}

export const JOINT_SPECS: readonly JointSpec[] = [
  { code: 'LS', side: 'left', label: 'Shoulder', channel: 0, min: 0, max: 180, home: 90 },
  { code: 'LE', side: 'left', label: 'Elbow', channel: 1, min: 0, max: 180, home: 0 },
  { code: 'LW', side: 'left', label: 'Wrist', channel: 4, min: 0, max: 180, home: 90 },
  { code: 'LG', side: 'left', label: 'Gripper', channel: 5, min: 0, max: 45, home: 45, isGripper: true },
  { code: 'RS', side: 'right', label: 'Shoulder', channel: 2, min: 0, max: 180, home: 90 },
  { code: 'RE', side: 'right', label: 'Elbow', channel: 9, min: 0, max: 180, home: 180 },
  { code: 'RW', side: 'right', label: 'Wrist', channel: 6, min: 0, max: 180, home: 90 },
  { code: 'RG', side: 'right', label: 'Gripper', channel: 7, min: 0, max: 45, home: 45, isGripper: true },
] as const;

export interface GestureSpec {
  id: GestureName;
  label: string;
  short: string;
}

export const GESTURES: readonly GestureSpec[] = [
  { id: 'wave', label: 'Wave', short: 'Wave' },
  { id: 'salute', label: 'Salute', short: 'Salute' },
  { id: 'handshake', label: 'Handshake', short: 'Shake' },
  { id: 'hands_up', label: 'Hands Up', short: 'Up' },
  { id: 'hands_down', label: 'Home Pose', short: 'Home' },
  { id: 'open_grippers', label: 'Open Grip', short: 'Open' },
  { id: 'close_grippers', label: 'Close Grip', short: 'Close' },
] as const;

export const DEFAULT_ROBOT_STATE: RobotStateSnapshot = {
  mode: 'hybrid',
  active_backend: 'simulation',
  esp32_chassis_connected: false,
  esp32_arm_connected: false,
  camera_connected: false,
  camera_source: 'none',
  gemini_connected: false,
  vision_enabled: true,
  autonomous_mode: false,
  autonomous_goal: '',
  audio_input: 'browser',
  audio_output: 'both',
  temp_legs_c: null,
  temp_arms_c: null,
  obstacle_blocked: false,
  drive: {
    command: 'S',
    until_ts: 0,
  },
  joints: {
    LS: 90,
    LE: 0,
    LW: 90,
    LG: 45,
    RS: 90,
    RE: 180,
    RW: 90,
    RG: 45,
  },
};

export type LiveServerEvent =
  | { type: 'session_status'; connected: boolean; model: string }
  | { type: 'transcript'; role: 'user' | 'model'; text: string; final: boolean }
  | { type: 'tool_call'; name: string; args: Record<string, unknown>; result: string }
  | { type: 'interrupted' }
  | { type: 'error'; message: string };

export interface LiveFeedEntry {
  id: string;
  kind: 'transcript' | 'tool' | 'error';
  role?: 'user' | 'model';
  text: string;
  toolName?: string;
  toolResult?: string;
  final?: boolean;
  ts: number;
}
