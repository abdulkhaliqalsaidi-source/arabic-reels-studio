import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Action, BibleCharacter, Emotion, MouthFrame, VisemeType } from "./types";

export type KeyframePose = {
  t: number; // normalized 0..1 of scene OR frame-based
  x: number; // world X in px
  y: number; // world Y in px
  scale?: number;
  flip?: boolean;
  action?: Action | "pickup" | "hold_carrot" | "sit" | "turn";
  emotion?: Emotion;
  lookAtX?: number;
  lookAtY?: number;
};

type Props = {
  character: BibleCharacter;
  x: number;
  y: number;
  vx?: number; // horizontal velocity px/frame (drives true non-sliding stride & ear follow-through!)
  scale?: number;
  flip?: boolean;
  emotion: Emotion;
  action: Action | "pickup" | "hold_carrot" | "sit" | "turn";
  isSpeaking: boolean;
  mouthFrame?: MouthFrame;
  lookAtX?: number;
  lookAtY?: number;
  holdingCarrot?: boolean;
  holdingBasket?: boolean;
  staticPose?: boolean;
};

/** 2-Bone analytical 2D Inverse Kinematics (shoulder->elbow->wrist OR hip->knee->ankle) */
function solveTwoBoneIK(
  ax: number,
  ay: number,
  tx: number,
  ty: number,
  l1: number,
  l2: number,
  bendDir: 1 | -1
): { jx: number; jy: number; ex: number; ey: number } {
  const dx = tx - ax;
  const dy = ty - ay;
  const rawD = Math.hypot(dx, dy);
  const maxD = Math.max(0.01, l1 + l2 - 0.5);
  const minD = Math.abs(l1 - l2) + 0.5;
  const d = Math.max(minD, Math.min(maxD, rawD));
  const baseAng = Math.atan2(dy, dx);
  const cosA = Math.max(-1, Math.min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)));
  const angA = Math.acos(cosA);
  const jointAng = baseAng + bendDir * angA;
  const jx = ax + Math.cos(jointAng) * l1;
  const jy = ay + Math.sin(jointAng) * l1;
  const ex = ax + (dx / Math.max(0.01, rawD)) * d;
  const ey = ay + (dy / Math.max(0.01, rawD)) * d;
  return { jx, jy, ex, ey };
}

const renderMouthV2 = (
  viseme: VisemeType,
  openness: number,
  emotion: Emotion,
  isSpeaking: boolean,
  outline: string,
  cy: number
) => {
  const open = isSpeaking ? openness : 0;
  if (!isSpeaking || open < 0.08 || viseme === "closed") {
    if (emotion === "sad") {
      return <path d={`M -11 ${cy + 6} Q 0 ${cy - 2} 11 ${cy + 6}`} fill="none" stroke={outline} strokeWidth={4} strokeLinecap="round" />;
    }
    if (emotion === "angry") {
      return <path d={`M -10 ${cy + 4} L 10 ${cy + 4}`} fill="none" stroke={outline} strokeWidth={4} strokeLinecap="round" />;
    }
    if (emotion === "surprised") {
      return <ellipse cx={0} cy={cy + 2} rx={6.5} ry={8.5} fill="#8E2430" stroke={outline} strokeWidth={3} />;
    }
    if (emotion === "thinking") {
      return <path d={`M -8 ${cy + 3} Q 2 ${cy + 1} 9 ${cy - 1}`} fill="none" stroke={outline} strokeWidth={3.8} strokeLinecap="round" />;
    }
    return <path d={`M -13 ${cy - 2} Q 0 ${cy + 11} 13 ${cy - 2}`} fill="none" stroke={outline} strokeWidth={4} strokeLinecap="round" />;
  }
  if (viseme === "round") {
    const r = 5 + open * 6.5;
    return <ellipse cx={0} cy={cy + 2} rx={r} ry={r * 1.15} fill="#8E2430" stroke={outline} strokeWidth={3} />;
  }
  if (viseme === "wide") {
    const ry = 5 + open * 9.5;
    return (
      <g>
        <ellipse cx={0} cy={cy + 2} rx={12.5} ry={ry} fill="#8E2430" stroke={outline} strokeWidth={3} />
        <ellipse cx={0} cy={cy + ry * 0.5} rx={6.5} ry={3.2} fill="#FF8A80" />
      </g>
    );
  }
  if (viseme === "smile") {
    const h = 4 + open * 6.5;
    return <path d={`M -14 ${cy - 2} Q 0 ${cy + h + 9} 14 ${cy - 2} Q 0 ${cy + 2} -14 ${cy - 2} Z`} fill="#FFFFFF" stroke={outline} strokeWidth={3} />;
  }
  if (viseme === "dental") {
    return (
      <g>
        <ellipse cx={0} cy={cy + 2} rx={11} ry={4 + open * 5} fill="#8E2430" stroke={outline} strokeWidth={3} />
        <rect x={-7} y={cy - 1} width={14} height={4} rx={1.5} fill="#FFFFFF" />
      </g>
    );
  }
  return <ellipse cx={0} cy={cy + 2} rx={9.5} ry={4 + open * 6} fill="#8E2430" stroke={outline} strokeWidth={3} />;
};

export const CharacterRigV2: React.FC<Props> = ({
  character,
  x,
  y,
  vx = 0,
  scale = 1,
  flip = false,
  emotion,
  action,
  isSpeaking,
  mouthFrame,
  lookAtX,
  lookAtY,
  holdingCarrot = false,
  holdingBasket = false,
  staticPose = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = character.palette;
  const viseme = mouthFrame?.v ?? "closed";
  const openness = mouthFrame?.o ?? 0;
  const emphasis = mouthFrame?.e ?? 0;

  const isMoving = action === "walk" || action === "run" || Math.abs(vx) > 0.4;
  const isRun = action === "run" || Math.abs(vx) > 5.5;
  const speedFreq = isRun ? 0.42 : 0.25;
  const phase = staticPose ? 0 : frame * speedFreq;

  // 4-Pose Classic Walk/Run Cycle + Jump Anticipation/Follow-Through
  let hipBob = Math.sin(frame * 0.085) * 2.2;
  let torsoLean = Math.max(-14, Math.min(14, vx * 1.4));
  let stretchY = 1.0;
  let headBob = 0;

  // Foot target coordinates in local rig space (origin = ground contact between feet)
  let lFootX = -17;
  let lFootY = -2;
  let rFootX = 17;
  let rFootY = -2;

  if (isMoving && !staticPose) {
    const stride = isRun ? 38 : 26;
    const lift = isRun ? 24 : 15;
    lFootX = -10 + Math.sin(phase) * stride;
    lFootY = -2 - Math.max(0, Math.cos(phase)) * lift;
    rFootX = 10 + Math.sin(phase + Math.PI) * stride;
    rFootY = -2 - Math.max(0, Math.cos(phase + Math.PI)) * lift;
    // Classic double-bounce hip bob (down on contact, up on passing!)
    hipBob = -Math.abs(Math.sin(phase)) * (isRun ? 13 : 7) + (isRun ? 4 : 2);
    torsoLean += isRun ? 11 : 5;
  } else if (action === "jump" && !staticPose) {
    const cyc = (frame % 32) / 32;
    if (cyc < 0.22) {
      // Anticipation crouch!
      const c = cyc / 0.22;
      hipBob = 14 * c;
      stretchY = 1 - 0.14 * c;
      torsoLean = 8 * c;
    } else if (cyc < 0.78) {
      // Airborne parabolic arc!
      const air = (cyc - 0.22) / 0.56;
      const arc = Math.sin(air * Math.PI);
      hipBob = -arc * 68;
      stretchY = 1 + 0.12 * arc;
      lFootY = -2 - arc * 16;
      rFootY = -2 - arc * 12;
      lFootX = -22;
      rFootX = 22;
    } else {
      // Landing squash & settle!
      const land = (cyc - 0.78) / 0.22;
      const sq = Math.sin(land * Math.PI);
      hipBob = 12 * sq;
      stretchY = 1 - 0.12 * sq;
    }
  } else if (action === "pickup" && !staticPose) {
    // Smooth bend forward to grab carrot!
    const bend = Math.sin(Math.min(1, frame / 28) * Math.PI);
    torsoLean = 26 * bend;
    hipBob = 16 * bend;
  } else if (action === "sit") {
    hipBob = 22;
    lFootX = -26;
    rFootX = 26;
  } else if (isSpeaking && !staticPose) {
    hipBob = -openness * 4 - emphasis * 5;
    headBob = emphasis * 4;
  }

  // Owl gentle hovering wingbeat when speaking/waving
  const isOwl = character.species === "owl";
  if (isOwl && !staticPose) {
    hipBob = Math.sin(frame * 0.11) * 7;
  }

  const squashX = 1.0 / Math.sqrt(Math.max(0.82, stretchY));

  // Hip anchor & 2-bone IK leg solve (hip -> knee -> ankle)
  const hipY = -58 + hipBob;
  const lLeg = solveTwoBoneIK(-16, hipY, lFootX, lFootY, 30, 29, 1);
  const rLeg = solveTwoBoneIK(16, hipY, rFootX, rFootY, 30, 29, 1);

  // Shoulder anchors & 2-bone IK arm targets (driven by action!)
  const shY = hipY - 62;
  let lHandX = -48;
  let lHandY = hipY - 12;
  let rHandX = 48;
  let rHandY = hipY - 12;

  if (isMoving && !staticPose) {
    const armSwing = isRun ? 30 : 20;
    lHandX = -32 - Math.sin(phase) * armSwing;
    lHandY = hipY - 14 - Math.abs(Math.sin(phase)) * 8;
    rHandX = 32 + Math.sin(phase) * armSwing;
    rHandY = hipY - 14 - Math.abs(Math.sin(phase)) * 8;
  } else if (action === "wave" && !staticPose) {
    rHandX = 56 + Math.sin(frame * 0.34) * 18;
    rHandY = shY - 46 + Math.cos(frame * 0.34) * 10;
    lHandX = -46;
    lHandY = hipY - 14;
  } else if (action === "point" && !staticPose) {
    rHandX = 76;
    rHandY = shY - 12 + Math.sin(frame * 0.2) * 5;
  } else if (action === "pickup" && !staticPose) {
    const bend = Math.sin(Math.min(1, frame / 28) * Math.PI);
    rHandX = 42 + 18 * bend;
    rHandY = hipY - 10 + 48 * bend;
    lHandX = -24 + 26 * bend;
    lHandY = hipY - 10 + 42 * bend;
  } else if (action === "hug" && !staticPose) {
    rHandX = 64;
    rHandY = shY + 6;
    lHandX = -56;
    lHandY = shY + 8;
  } else if (holdingCarrot || action === "hold_carrot") {
    rHandX = 52;
    rHandY = shY - 14 + Math.sin(frame * 0.14) * 4;
  } else if (isSpeaking && !staticPose) {
    rHandX = 52 + openness * 12;
    rHandY = shY - 10 - emphasis * 18;
    lHandX = -48 - openness * 6;
    lHandY = shY + 4 - emphasis * 10;
  }

  const lArm = solveTwoBoneIK(-34, shY, lHandX, lHandY, 29, 27, -1);
  const rArm = solveTwoBoneIK(34, shY, rHandX, rHandY, 29, 27, 1);

  // Secondary follow-through lag on floppy ears & tail!
  const earLag = staticPose ? 0 : Math.max(-22, Math.min(22, -vx * 2.4 - hipBob * 0.35 + Math.sin(frame * 0.14) * 4));
  const tailLag = staticPose ? 0 : Math.sin(frame * 0.18) * 14 - vx * 1.8;

  // Dynamic Eye Gaze vector toward target (lookAtX, lookAtY)
  let gazeX = 0;
  let gazeY = 0;
  if (lookAtX !== undefined && lookAtY !== undefined) {
    const dirSign = flip ? -1 : 1;
    const dx = (lookAtX - x) * dirSign;
    const dy = lookAtY - (y - 165 * scale);
    const len = Math.max(1, Math.hypot(dx, dy));
    gazeX = (dx / len) * 3.2;
    gazeY = (dy / len) * 2.4;
  }

  const blinkClosed = emotion === "sleepy" || (!staticPose && frame % 102 >= 99);
  const browTilt = emotion === "angry" ? 6 : emotion === "sad" ? -8 : emotion === "thinking" ? -4 : emphasis * -5;
  const enter = staticPose ? 1 : spring({ frame, fps, config: { damping: 14, stiffness: 110, mass: 0.9 } });
  const hasSharingBadge = character.evolution?.current_badges?.includes("sharing_star_pin");
  const shadowScale = Math.max(0.55, 1.0 + hipBob * 0.006);

  return (
    <g transform={`translate(${x}, ${y}) scale(${(flip ? -1 : 1) * scale * enter}, ${scale * enter})`}>
      {/* Soft Ground Contact Shadow (shrinks dynamically when jumping!) */}
      <ellipse cx={0} cy={4} rx={52 * shadowScale} ry={12 * shadowScale} fill="#1E293B" opacity={0.2 * shadowScale} />

      {/* Back Articulated Arm (behind torso) */}
      {!isOwl && (
        <g stroke={p.outline} strokeWidth={15} strokeLinecap="round" strokeLinejoin="round" fill="none">
          <path d={`M -34 ${shY} L ${lArm.jx} ${lArm.jy} L ${lArm.ex} ${lArm.ey}`} />
          <path d={`M -34 ${shY} L ${lArm.jx} ${lArm.jy} L ${lArm.ex} ${lArm.ey}`} stroke={p.skin_or_fur} strokeWidth={8} />
        </g>
      )}

      {/* Articulated 2-Bone IK Legs (hip -> knee -> ankle -> shoe) */}
      {!isOwl && (
        <g>
          {/* Left Leg */}
          <path d={`M -16 ${hipY} L ${lLeg.jx} ${lLeg.jy} L ${lLeg.ex} ${lLeg.ey}`} stroke={p.outline} strokeWidth={20} strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <path d={`M -16 ${hipY} L ${lLeg.jx} ${lLeg.jy} L ${lLeg.ex} ${lLeg.ey}`} stroke={character.outfit.bottom} strokeWidth={12} strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <ellipse cx={lLeg.ex + 4} cy={lLeg.ey + 1} rx={15} ry={7.5} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={3.5} />

          {/* Right Leg */}
          <path d={`M 16 ${hipY} L ${rLeg.jx} ${rLeg.jy} L ${rLeg.ex} ${rLeg.ey}`} stroke={p.outline} strokeWidth={20} strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <path d={`M 16 ${hipY} L ${rLeg.jx} ${rLeg.jy} L ${rLeg.ex} ${rLeg.ey}`} stroke={character.outfit.bottom} strokeWidth={12} strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <ellipse cx={rLeg.ex + 4} cy={rLeg.ey + 1} rx={15} ry={7.5} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={3.5} />
        </g>
      )}

      {/* Animated Follow-Through Tail (Cat & Bunny Puff Tail) */}
      {character.species === "cat" && (
        <path
          d={`M -36 ${hipY - 8} Q ${-78 + tailLag} ${hipY - 38} ${-66 + tailLag * 0.7} ${hipY - 76}`}
          fill="none"
          stroke={p.primary}
          strokeWidth={13}
          strokeLinecap="round"
        />
      )}
      {character.species === "rabbit" && (
        <circle cx={-40 + tailLag * 0.12} cy={hipY - 8} r={13} fill="#FFFFFF" stroke={p.outline} strokeWidth={3.5} />
      )}

      {/* Torso + Head Squash/Stretch & Lean Group */}
      <g transform={`translate(0, ${hipY}) rotate(${torsoLean}) scale(${squashX}, ${stretchY})`}>
        {character.species === "girl" ? (
          <g>
            <path d="M -32 -76 L 32 -76 L 48 8 L -48 8 Z" fill={p.primary} stroke={p.outline} strokeWidth={4.5} strokeLinejoin="round" />
            <polygon points="0,-52 6,-39 20,-38 9,-28 12,-15 0,-22 -12,-15 -9,-28 -20,-38 -6,-39" fill={p.secondary} />
          </g>
        ) : isOwl ? (
          <g>
            <ellipse cx={0} cy={-26} rx={52} ry={66} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
            <ellipse cx={0} cy={-14} rx={34} ry={44} fill="#EFEBE9" />
            <path d="M -42 -68 Q 0 -46 42 -68 L 36 -46 Q 0 -26 -36 -46 Z" fill={p.primary} stroke={p.outline} strokeWidth={3.5} />
            {/* Flapping Owl Wings */}
            <ellipse
              cx={-48}
              cy={-26}
              rx={16}
              ry={34}
              transform={`rotate(${14 + Math.sin(frame * 0.24) * (isSpeaking ? 18 : 6)} -42 -42)`}
              fill={p.skin_or_fur}
              stroke={p.outline}
              strokeWidth={4}
            />
            <ellipse
              cx={48}
              cy={-26}
              rx={16}
              ry={34}
              transform={`rotate(${-14 - Math.sin(frame * 0.24) * (isSpeaking ? 18 : 6)} 42 -42)`}
              fill={p.skin_or_fur}
              stroke={p.outline}
              strokeWidth={4}
            />
            <path d="M -18 36 L -12 48 M -18 36 L -24 48 M 18 36 L 12 48 M 18 36 L 24 48" stroke={p.secondary} strokeWidth={5} strokeLinecap="round" />
          </g>
        ) : (
          <g>
            <rect x={-38} y={-76} width={76} height={82} rx={24} fill={p.primary} stroke={p.outline} strokeWidth={4.5} />
            {/* Subtle warm rim highlight on torso for depth */}
            <path d="M -30 -64 L -30 -10" stroke="#FFFFFF" strokeWidth={4} strokeLinecap="round" opacity={0.22} />
            {character.species === "rabbit" && (
              <>
                <rect x={-28} y={-76} width={56} height={18} rx={8} fill="#FFFFFF" stroke={p.outline} strokeWidth={3.5} />
                <rect x={-16} y={-44} width={32} height={28} rx={8} fill="#3B79BC" stroke={p.outline} strokeWidth={3} />
                <path d="M -4 -38 L 5 -38 L 0.5 -20 Z" fill={p.accent} />
                <circle cx={-24} cy={-58} r={5} fill={p.secondary} />
                <circle cx={24} cy={-58} r={5} fill={p.secondary} />
              </>
            )}
            {character.species === "child" && <rect x={-38} y={-42} width={76} height={14} fill={p.secondary} />}
            {character.species === "cat" && (
              <>
                <rect x={-36} y={-78} width={72} height={14} rx={7} fill={p.secondary} stroke={p.outline} strokeWidth={3.5} />
                <circle cx={0} cy={-60} r={8} fill="#FFCA28" stroke={p.outline} strokeWidth={3} />
              </>
            )}
            {character.species === "grandparents" && <rect x={-9} y={-74} width={18} height={38} rx={8} fill="#FFFFFF" />}
          </g>
        )}

        {hasSharingBadge && (
          <g transform="translate(24, -52)">
            <circle r={11} fill="#FFF8E1" stroke="#FFA000" strokeWidth={2.5} />
            <polygon points="0,-7 2,-2 7,-2 3,1 4,6 0,3 -4,6 -3,1 -7,-2 -2,-2" fill="#FFB300" />
          </g>
        )}

        {/* Articulated Head with Follow-Through Ears & Live Eye Gaze */}
        <g transform={`translate(0, ${-114 + headBob}) rotate(${-torsoLean * 0.35 + headBob * 0.5})`}>
          {character.species === "rabbit" && (
            <g>
              <g transform={`rotate(${-12 + earLag} -20 -36)`}>
                <ellipse cx={-20} cy={-68} rx={14} ry={42} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
                <ellipse cx={-20} cy={-64} rx={7} ry={27} fill={p.cheeks} />
              </g>
              <g transform={`rotate(${10 + earLag * 0.85} 20 -36)`}>
                <ellipse cx={20} cy={-68} rx={14} ry={42} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
                <ellipse cx={20} cy={-64} rx={7} ry={27} fill={p.cheeks} />
              </g>
            </g>
          )}
          {character.species === "cat" && (
            <g>
              <polygon points="-38,-20 -46,-54 -14,-34" fill={p.primary} stroke={p.outline} strokeWidth={4.5} />
              <polygon points="38,-20 46,-54 14,-34" fill={p.primary} stroke={p.outline} strokeWidth={4.5} />
            </g>
          )}
          {isOwl && (
            <g>
              <polygon points="-36,-22 -48,-48 -18,-32" fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4} />
              <polygon points="36,-22 48,-48 18,-32" fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4} />
            </g>
          )}
          {character.species === "girl" && (
            <g>
              <circle cx={-44} cy={-24} r={16} fill="#4A3228" />
              <circle cx={44} cy={-24} r={16} fill="#4A3228" />
              <rect x={-50} y={-36} width={14} height={9} rx={4} fill={p.accent} />
              <rect x={36} y={-36} width={14} height={9} rx={4} fill={p.accent} />
            </g>
          )}

          {/* Base Head with subtle directional light */}
          <circle cx={0} cy={0} r={46} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
          <path d="M -32 -24 A 38 38 0 0 1 12 -36" fill="none" stroke="#FFFFFF" strokeWidth={5} strokeLinecap="round" opacity={0.28} />

          {character.species === "girl" && <path d="M -44 -6 Q 0 -54 44 -6 Q 22 -24 0 -18 Q -22 -24 -44 -6 Z" fill="#4A3228" />}
          {character.species === "child" && <path d="M -44 -8 Q -18 -54 32 -36 Q 44 -22 44 -8 Q 4 -26 -44 -8 Z" fill="#3B2820" />}
          {isOwl && (
            <>
              <circle cx={-18} cy={-4} r={20} fill="#FFFFFF" stroke={p.secondary} strokeWidth={4.5} />
              <circle cx={18} cy={-4} r={20} fill="#FFFFFF" stroke={p.secondary} strokeWidth={4.5} />
              <line x1={-1} y1={-4} x2={1} y2={-4} stroke={p.secondary} strokeWidth={4} />
            </>
          )}

          <ellipse cx={-25} cy={12} rx={8.5} ry={5.5} fill={p.cheeks} opacity={0.72} />
          <ellipse cx={25} cy={12} rx={8.5} ry={5.5} fill={p.cheeks} opacity={0.72} />

          <line x1={-26} y1={-17 + browTilt * 0.4} x2={-10} y2={-17 - browTilt * 0.4} stroke={p.outline} strokeWidth={3.5} strokeLinecap="round" />
          <line x1={10} y1={-17 - browTilt * 0.4} x2={26} y2={-17 + browTilt * 0.4} stroke={p.outline} strokeWidth={3.5} strokeLinecap="round" />

          {blinkClosed ? (
            <>
              <path d="M -23 -3 Q -17 3 -11 -3" fill="none" stroke={p.outline} strokeWidth={3.8} strokeLinecap="round" />
              <path d="M 11 -3 Q 17 3 23 -3" fill="none" stroke={p.outline} strokeWidth={3.8} strokeLinecap="round" />
            </>
          ) : (
            <>
              <circle cx={-17 + gazeX} cy={-4 + gazeY} r={emotion === "surprised" ? 8 : 6.8} fill={p.outline} />
              <circle cx={17 + gazeX} cy={-4 + gazeY} r={emotion === "surprised" ? 8 : 6.8} fill={p.outline} />
              <circle cx={-15 + gazeX} cy={-6 + gazeY} r={2.4} fill="#FFFFFF" />
              <circle cx={19 + gazeX} cy={-6 + gazeY} r={2.4} fill="#FFFFFF" />
            </>
          )}

          {character.species === "rabbit" && <ellipse cx={0} cy={8} rx={5.5} ry={4} fill={p.cheeks} />}
          {character.species === "cat" && <polygon points="-5,5 5,5 0,12" fill={p.accent} />}
          {isOwl && (
            <g transform={`translate(0, ${isSpeaking ? openness * 3.5 : 0})`}>
              <polygon points="-7,6 7,6 0,19" fill={p.secondary} stroke={p.outline} strokeWidth={2.5} />
            </g>
          )}
          {!isOwl && renderMouthV2(viseme, openness, emotion, isSpeaking, p.outline, 21)}
        </g>
      </g>

      {/* Front Articulated Arm + Interactive Held Props (Carrot / Woven Basket!) */}
      {!isOwl && (
        <g>
          <path d={`M 34 ${shY} L ${rArm.jx} ${rArm.jy} L ${rArm.ex} ${rArm.ey}`} stroke={p.outline} strokeWidth={15} strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <path d={`M 34 ${shY} L ${rArm.jx} ${rArm.jy} L ${rArm.ex} ${rArm.ey}`} stroke={p.skin_or_fur} strokeWidth={8} strokeLinecap="round" strokeLinejoin="round" fill="none" />

          {holdingCarrot && (
            <g transform={`translate(${rArm.ex + 4}, ${rArm.ey - 4}) rotate(-22)`}>
              <path d="M -6 -22 Q -12 -36 -1 -38 Q 1 -26 -1 -20 Z" fill="#66BB6A" stroke="#2E7D32" strokeWidth={2} />
              <path d="M 3 -20 Q 12 -36 3 -38 Q 0 -26 2 -20 Z" fill="#81C784" stroke="#2E7D32" strokeWidth={2} />
              <path d="M -11 -18 Q 0 -22 11 -18 L 2 22 Q 0 28 -2 22 Z" fill="#FF7043" stroke="#BF360C" strokeWidth={2.5} />
            </g>
          )}

          {holdingBasket && (
            <g transform={`translate(${rArm.ex + 10}, ${rArm.ey + 18})`}>
              <path d="M -22 -4 Q 0 -30 22 -4" fill="none" stroke="#8D6E63" strokeWidth={5} />
              <path d="M -28 -4 L 28 -4 L 20 22 L -20 22 Z" fill="#D7995B" stroke="#6D4C41" strokeWidth={3.5} strokeLinejoin="round" />
              <path d="M -12 -4 L -4 -22 L 4 -4 Z" fill="#FF7043" />
              <path d="M 2 -4 L 10 -20 L 16 -4 Z" fill="#FF7043" />
            </g>
          )}
        </g>
      )}
    </g>
  );
};
