import type { RobotStateSnapshot } from '../lib/types';

interface RobotVisualizer2DProps {
  state: RobotStateSnapshot;
  compact?: boolean;
}

function degToRad(deg: number): number {
  return (deg * Math.PI) / 180;
}

export function RobotVisualizer2D({ state, compact = false }: RobotVisualizer2DProps) {
  const { joints, drive, vision_enabled, autonomous_mode, obstacle_blocked } = state;

  // Map 8-DOF angles to intuitive top-down SVG kinematics
  // Left shoulder: 90 = neutral side (-165°), 0 = raised forward (-95°), 180 = back (-210°)
  const leftShoulderDeg = -165 + (90 - joints.LS) * 0.78;
  // Left elbow: 0 = straight, 90 = bent inward
  const leftElbowDeg = leftShoulderDeg + joints.LE * 0.65;

  // Right shoulder (mirrored): 90 = neutral side (-15°), 180 = raised forward (-85°), 0 = back (+30°)
  const rightShoulderDeg = -15 - (joints.RS - 90) * 0.78;
  // Right elbow (mirrored): 180 = straight, 90 = bent inward
  const rightElbowDeg = rightShoulderDeg - (180 - joints.RE) * 0.65;

  const upperLen = 40;
  const foreLen = 36;

  // Left arm coordinates
  const lsX = 112;
  const lsY = 128;
  const leX = lsX + Math.cos(degToRad(leftShoulderDeg)) * upperLen;
  const leY = lsY + Math.sin(degToRad(leftShoulderDeg)) * upperLen;
  const lwX = leX + Math.cos(degToRad(leftElbowDeg)) * foreLen;
  const lwY = leY + Math.sin(degToRad(leftElbowDeg)) * foreLen;

  // Right arm coordinates
  const rsX = 208;
  const rsY = 128;
  const reX = rsX + Math.cos(degToRad(rightShoulderDeg)) * upperLen;
  const reY = rsY + Math.sin(degToRad(rightShoulderDeg)) * upperLen;
  const rwX = reX + Math.cos(degToRad(rightElbowDeg)) * foreLen;
  const rwY = reY + Math.sin(degToRad(rightElbowDeg)) * foreLen;

  // Gripper jaw spread (0° = closed, 45° = open)
  const lgSpread = 5 + (Math.min(45, joints.LG) / 45) * 28;
  const rgSpread = 5 + (Math.min(45, joints.RG) / 45) * 28;

  const renderGripper = (x: number, y: number, angleDeg: number, spread: number) => {
    const jawLen = 14;
    const a1 = degToRad(angleDeg - spread);
    const a2 = degToRad(angleDeg + spread);
    return (
      <g stroke="#F59E0B" strokeWidth="3" strokeLinecap="round">
        <line x1={x} y1={y} x2={x + Math.cos(a1) * jawLen} y2={y + Math.sin(a1) * jawLen} />
        <line x1={x} y1={y} x2={x + Math.cos(a2) * jawLen} y2={y + Math.sin(a2) * jawLen} />
      </g>
    );
  };

  const cmd = drive.command;
  const driving = cmd !== 'S';

  return (
    <section className="rounded-2xl border border-[#2A3746] bg-[#171F27] p-3">
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="font-semibold text-slate-200">2D Live Pose</span>
        <span className="rounded-full border border-[#2A3746] bg-[#131A21] px-2 py-0.5 text-[11px] font-medium text-cyan-300 tabular-nums">
          Drive: {cmd}
        </span>
      </div>

      <div className="relative overflow-hidden rounded-xl border border-[#2A3746] bg-[#0F1419]">
        <svg
          viewBox="0 0 320 230"
          className={`w-full ${compact ? 'max-h-44' : 'max-h-60'}`}
          role="img"
          aria-label="2D top-down robot visualizer"
        >
          {/* Subtle technical grid */}
          <defs>
            <pattern id="rova-grid" width="24" height="24" patternUnits="userSpaceOnUse">
              <path
                d="M 24 0 L 0 0 0 24"
                fill="none"
                stroke="#1E2936"
                strokeWidth="1"
              />
            </pattern>
          </defs>
          <rect width="320" height="230" fill="url(#rova-grid)" />

          {/* Vision cone */}
          {vision_enabled && (
            <path
              d="M 160 88 L 96 14 L 224 14 Z"
              fill={autonomous_mode ? 'rgba(245,158,11,0.12)' : 'rgba(34,211,238,0.10)'}
              stroke={autonomous_mode ? 'rgba(245,158,11,0.35)' : 'rgba(34,211,238,0.28)'}
              strokeDasharray="4 4"
            />
          )}

          {/* Drive Vector Arrow */}
          {cmd === 'F' && (
            <path d="M160 54 L148 70 H155 V84 H165 V70 H172 Z" fill="#22D3EE" />
          )}
          {cmd === 'B' && (
            <path d="M160 218 L148 202 H155 V188 H165 V202 H172 Z" fill="#22D3EE" />
          )}
          {cmd === 'L' && (
            <path
              d="M 122 86 A 54 54 0 0 0 112 150"
              fill="none"
              stroke="#22D3EE"
              strokeWidth="4"
              strokeLinecap="round"
            />
          )}
          {cmd === 'R' && (
            <path
              d="M 198 86 A 54 54 0 0 1 208 150"
              fill="none"
              stroke="#22D3EE"
              strokeWidth="4"
              strokeLinecap="round"
            />
          )}

          {/* 4WD Wheels */}
          {[
            { x: 100, y: 100 },
            { x: 206, y: 100 },
            { x: 100, y: 152 },
            { x: 206, y: 152 },
          ].map((w, i) => (
            <rect
              key={i}
              x={w.x}
              y={w.y}
              width="14"
              height="30"
              rx="4"
              fill={driving ? '#164E63' : '#1F2A35'}
              stroke={driving ? '#22D3EE' : '#475569'}
              strokeWidth="1.5"
            />
          ))}

          {/* Chassis Body */}
          <rect
            x="116"
            y="92"
            width="88"
            height="94"
            rx="16"
            fill="#171F27"
            stroke={obstacle_blocked ? '#EF4444' : autonomous_mode ? '#F59E0B' : '#38BDF8'}
            strokeWidth="2"
          />

          {/* Head / Camera Module */}
          <rect
            x="138"
            y="84"
            width="44"
            height="18"
            rx="7"
            fill="#0F1419"
            stroke="#22D3EE"
            strokeWidth="1.5"
          />
          <circle cx="152" cy="93" r="3" fill={vision_enabled ? '#22D3EE' : '#475569'} />
          <circle cx="168" cy="93" r="3" fill={vision_enabled ? '#22D3EE' : '#475569'} />

          {/* Left Arm */}
          <g>
            <line
              x1={lsX}
              y1={lsY}
              x2={leX}
              y2={leY}
              stroke="#94A3B8"
              strokeWidth="7"
              strokeLinecap="round"
            />
            <line
              x1={leX}
              y1={leY}
              x2={lwX}
              y2={lwY}
              stroke="#CBD5E1"
              strokeWidth="5"
              strokeLinecap="round"
            />
            <circle cx={lsX} cy={lsY} r="5.5" fill="#22D3EE" />
            <circle cx={leX} cy={leY} r="4.5" fill="#38BDF8" />
            <circle cx={lwX} cy={lwY} r="3.5" fill="#F59E0B" />
            {renderGripper(lwX, lwY, leftElbowDeg, lgSpread)}
          </g>

          {/* Right Arm */}
          <g>
            <line
              x1={rsX}
              y1={rsY}
              x2={reX}
              y2={reY}
              stroke="#94A3B8"
              strokeWidth="7"
              strokeLinecap="round"
            />
            <line
              x1={reX}
              y1={reY}
              x2={rwX}
              y2={rwY}
              stroke="#CBD5E1"
              strokeWidth="5"
              strokeLinecap="round"
            />
            <circle cx={rsX} cy={rsY} r="5.5" fill="#22D3EE" />
            <circle cx={reX} cy={reY} r="4.5" fill="#38BDF8" />
            <circle cx={rwX} cy={rwY} r="3.5" fill="#F59E0B" />
            {renderGripper(rwX, rwY, rightElbowDeg, rgSpread)}
          </g>

          {/* Center label */}
          <text
            x="160"
            y="144"
            textAnchor="middle"
            fill="#64748B"
            fontSize="10"
            fontWeight="700"
            letterSpacing="1.5"
          >
            ROVA
          </text>
        </svg>
      </div>

      {/* Compact Joint Telemetry Readout */}
      <div className="mt-2 grid grid-cols-4 gap-1.5 text-center text-[11px] tabular-nums">
        {(['LS', 'LE', 'LG', 'RS', 'RE', 'RG', 'LW', 'RW'] as const).map((code) => (
          <div key={code} className="rounded-lg bg-[#131A21] px-1.5 py-1">
            <span className="text-slate-500">{code} </span>
            <span className="font-semibold text-slate-200">{joints[code]}°</span>
          </div>
        ))}
      </div>
    </section>
  );
}
