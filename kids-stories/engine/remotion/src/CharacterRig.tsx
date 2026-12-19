import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Action, BibleCharacter, Emotion, MouthFrame, VisemeType } from "./types";

type Props = {
  character: BibleCharacter;
  x: number;
  y: number;
  scale?: number;
  flip?: boolean;
  emotion: Emotion;
  action: Action;
  isSpeaking: boolean;
  mouthFrame?: MouthFrame;
  isLightBg?: boolean;
  staticPose?: boolean;
};

const renderMouth = (
  viseme: VisemeType,
  openness: number,
  emotion: Emotion,
  isSpeaking: boolean,
  outline: string,
  cy: number
) => {
  const open = isSpeaking ? openness : 0;
  if (!isSpeaking || open < 0.08 || viseme === "closed") {
    if (emotion === "sad" || emotion === "angry") {
      return <path d={`M -11 ${cy + 5} Q 0 ${cy - 3} 11 ${cy + 5}`} fill="none" stroke={outline} strokeWidth={4} strokeLinecap="round" />;
    }
    if (emotion === "surprised") {
      return <ellipse cx={0} cy={cy + 1} rx={6} ry={8} fill="#7B2D26" stroke={outline} strokeWidth={3} />;
    }
    if (emotion === "thinking") {
      return <line x1={-8} y1={cy + 2} x2={8} y2={cy} stroke={outline} strokeWidth={4} strokeLinecap="round" />;
    }
    return <path d={`M -12 ${cy - 2} Q 0 ${cy + 10} 12 ${cy - 2}`} fill="none" stroke={outline} strokeWidth={4} strokeLinecap="round" />;
  }

  // v2 + v1 progressive Arabic visemes
  if (viseme === "round") {
    const r = 5 + open * 6;
    return <ellipse cx={0} cy={cy + 1} rx={r} ry={r * 1.15} fill="#8E2430" stroke={outline} strokeWidth={3} />;
  }
  if (viseme === "wide") {
    const ry = 5 + open * 9;
    return (
      <g>
        <ellipse cx={0} cy={cy + 1} rx={12} ry={ry} fill="#8E2430" stroke={outline} strokeWidth={3} />
        <ellipse cx={0} cy={cy + ry * 0.45} rx={6} ry={3} fill="#FF8A80" />
      </g>
    );
  }
  if (viseme === "smile") {
    const h = 4 + open * 6;
    return (
      <path
        d={`M -14 ${cy - 2} Q 0 ${cy + h + 8} 14 ${cy - 2} Q 0 ${cy + 2} -14 ${cy - 2} Z`}
        fill="#FFFFFF"
        stroke={outline}
        strokeWidth={3}
      />
    );
  }
  if (viseme === "dental") {
    return (
      <g>
        <ellipse cx={0} cy={cy + 1} rx={11} ry={4 + open * 5} fill="#8E2430" stroke={outline} strokeWidth={3} />
        <rect x={-7} y={cy - 2} width={14} height={4} rx={1.5} fill="#FFFFFF" />
      </g>
    );
  }
  // default mid
  return <ellipse cx={0} cy={cy + 1} rx={9} ry={4 + open * 6} fill="#8E2430" stroke={outline} strokeWidth={3} />;
};

export const CharacterRig: React.FC<Props> = ({
  character,
  x,
  y,
  scale = 1,
  flip = false,
  emotion,
  action,
  isSpeaking,
  mouthFrame,
  staticPose = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = character.palette;
  const viseme = mouthFrame?.v ?? "closed";
  const openness = mouthFrame?.o ?? 0;
  const emphasis = mouthFrame?.e ?? 0;

  // Cartoon entrance squash & stretch spring
  const enter = staticPose ? 1 : spring({ frame, fps, config: { damping: 14, stiffness: 105, mass: 0.9 } });
  let hopY = 0;
  let stretchY = 1.0 + Math.sin(frame * 0.08) * 0.015;
  let tiltDeg = 0;
  let armWaveDeg = 0;

  if (action === "jump") {
    const cycle = (frame % 26) / 26;
    const arc = Math.sin(cycle * Math.PI);
    hopY = -arc * 42;
    stretchY = arc > 0.25 ? 1.08 : 0.92;
  } else if (action === "walk" || action === "run") {
    const spd = action === "run" ? 0.36 : 0.22;
    hopY = -Math.abs(Math.sin(frame * spd)) * 12;
    tiltDeg = Math.sin(frame * spd) * 4;
  } else if (action === "wave") {
    armWaveDeg = -45 + Math.sin(frame * 0.28) * 28;
  } else if (action === "point") {
    armWaveDeg = -58;
  } else if (action === "hug") {
    armWaveDeg = -25;
  } else if (action === "talk" || isSpeaking) {
    // v3 expressive emphasis bob
    hopY = -openness * 4 - emphasis * 5;
    tiltDeg = Math.sin(frame * 0.14) * (isSpeaking ? 2.5 : 1.0);
    armWaveDeg = -18 + openness * 16;
  }

  const squashX = 1.0 / Math.sqrt(Math.max(0.85, stretchY));
  const breath = Math.sin(frame * 0.09) * 1.8;
  const blinkClosed = emotion === "sleepy" || frame % 96 >= 93;
  const browTilt = emotion === "angry" ? 6 : emotion === "sad" ? -8 : emotion === "thinking" ? -4 : emphasis * -5;
  const headNod = isSpeaking ? emphasis * 3 : 0;
  const hasSharingBadge = character.evolution?.current_badges?.includes("sharing_star_pin");
  const legSwing = action === "walk" || action === "run" ? Math.sin(frame * (action === "run" ? 0.36 : 0.22)) * 14 : 0;

  return (
    <g
      transform={`translate(${x}, ${y + hopY}) scale(${(flip ? -1 : 1) * scale * enter * squashX}, ${scale * enter * stretchY}) rotate(${tiltDeg})`}
    >
      {/* Ground Contact Shadow */}
      <ellipse cx={0} cy={-hopY / scale + 6} rx={50} ry={11} fill="#000000" opacity={0.18} />

      {/* Legs / Feet */}
      {character.species !== "owl" && (
        <g>
          <rect
            x={-26}
            y={-46}
            width={20}
            height={44}
            rx={10}
            transform={`rotate(${legSwing} -16 -46)`}
            fill={character.outfit.bottom}
            stroke={p.outline}
            strokeWidth={4}
          />
          <rect
            x={6}
            y={-46}
            width={20}
            height={44}
            rx={10}
            transform={`rotate(${-legSwing} 16 -46)`}
            fill={character.outfit.bottom}
            stroke={p.outline}
            strokeWidth={4}
          />
          <ellipse cx={-16} cy={-4} rx={15} ry={7} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={3.5} />
          <ellipse cx={16} cy={-4} rx={15} ry={7} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={3.5} />
        </g>
      )}

      {/* Cat Tail (Mishmish) */}
      {character.species === "cat" && (
        <path
          d={`M 36 -55 Q ${76 + Math.sin(frame * 0.14) * 12} -82 64 -118`}
          fill="none"
          stroke={p.primary}
          strokeWidth={13}
          strokeLinecap="round"
        />
      )}

      {/* Torso / Character Bible Signature Outfit */}
      <g transform={`translate(0, ${breath})`}>
        {character.species === "girl" ? (
          <g>
            <path d="M -32 -128 L 32 -128 L 48 -36 L -48 -36 Z" fill={p.primary} stroke={p.outline} strokeWidth={4.5} strokeLinejoin="round" />
            <polygon points="0,-102 6,-89 20,-88 9,-78 12,-65 0,-72 -12,-65 -9,-78 -20,-88 -6,-89" fill={p.secondary} />
          </g>
        ) : character.species === "owl" ? (
          <g>
            <ellipse cx={0} cy={-74} rx={52} ry={66} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
            <ellipse cx={0} cy={-62} rx={34} ry={44} fill="#EFEBE9" />
            <path d="M -42 -118 Q 0 -95 42 -118 L 36 -96 Q 0 -76 -36 -96 Z" fill={p.primary} stroke={p.outline} strokeWidth={3.5} />
            <path d="M -18 -14 L -12 -2 M -18 -14 L -24 -2 M 18 -14 L 12 -2 M 18 -14 L 24 -2" stroke={p.secondary} strokeWidth={5} strokeLinecap="round" />
          </g>
        ) : (
          <g>
            <rect x={-38} y={-126} width={76} height={84} rx={24} fill={p.primary} stroke={p.outline} strokeWidth={4.5} />
            {character.species === "rabbit" && (
              <>
                <rect x={-28} y={-126} width={56} height={18} rx={8} fill="#FFFFFF" stroke={p.outline} strokeWidth={3.5} />
                <rect x={-16} y={-92} width={32} height={28} rx={8} fill="#3B79BC" stroke={p.outline} strokeWidth={3} />
                <path d="M -4 -86 L 5 -86 L 0.5 -68 Z" fill={p.accent} />
                <circle cx={-24} cy={-108} r={5} fill={p.secondary} />
                <circle cx={24} cy={-108} r={5} fill={p.secondary} />
              </>
            )}
            {character.species === "child" && (
              <rect x={-38} y={-92} width={76} height={14} fill={p.secondary} />
            )}
            {character.species === "cat" && (
              <>
                <rect x={-36} y={-128} width={72} height={14} rx={7} fill={p.secondary} stroke={p.outline} strokeWidth={3.5} />
                <circle cx={0} cy={-110} r={8} fill="#FFCA28" stroke={p.outline} strokeWidth={3} />
              </>
            )}
            {character.species === "grandparents" && (
              <rect x={-9} y={-124} width={18} height={38} rx={8} fill="#FFFFFF" />
            )}
          </g>
        )}

        {/* Evolution Earned Sharing Star Pin Badge */}
        {hasSharingBadge && (
          <g transform="translate(24, -102)">
            <circle r={11} fill="#FFF8E1" stroke="#FFA000" strokeWidth={2.5} />
            <polygon points="0,-7 2,-2 7,-2 3,1 4,6 0,3 -4,6 -3,1 -7,-2 -2,-2" fill="#FFB300" />
          </g>
        )}

        {/* Articulated Left & Right Arms / Wings */}
        <g transform={`translate(-38, -112) rotate(${-15 - armWaveDeg * 0.4})`}>
          <rect x={-12} y={0} width={20} height={46} rx={10} fill={character.species === "owl" ? p.skin_or_fur : p.skin_or_fur} stroke={p.outline} strokeWidth={4} />
        </g>
        <g transform={`translate(38, -112) rotate(${armWaveDeg})`}>
          <rect x={-8} y={0} width={20} height={46} rx={10} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4} />
        </g>
      </g>

      {/* Head Group (With ears, face, blinking eyes & synced v1/v2/v3 mouth) */}
      <g transform={`translate(0, ${-166 + breath * 1.1 + headNod}) rotate(${headNod * 0.6})`}>
        {/* Species-specific Ears / Hair */}
        {character.species === "rabbit" && (
          <g>
            <g transform={`rotate(${-10 + Math.sin(frame * 0.11) * 4} -22 -36)`}>
              <ellipse cx={-22} cy={-66} rx={14} ry={40} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
              <ellipse cx={-22} cy={-62} rx={7} ry={26} fill={p.cheeks} />
            </g>
            <g transform={`rotate(${10 - Math.sin(frame * 0.11) * 4} 22 -36)`}>
              <ellipse cx={22} cy={-66} rx={14} ry={40} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />
              <ellipse cx={22} cy={-62} rx={7} ry={26} fill={p.cheeks} />
            </g>
          </g>
        )}
        {character.species === "cat" && (
          <g>
            <polygon points="-38,-20 -46,-54 -14,-34" fill={p.primary} stroke={p.outline} strokeWidth={4.5} />
            <polygon points="38,-20 46,-54 14,-34" fill={p.primary} stroke={p.outline} strokeWidth={4.5} />
          </g>
        )}
        {character.species === "owl" && (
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

        {/* Base Head Shape */}
        <circle cx={0} cy={0} r={46} fill={p.skin_or_fur} stroke={p.outline} strokeWidth={4.5} />

        {/* Hair / Specs */}
        {character.species === "girl" && (
          <path d="M -44 -6 Q 0 -54 44 -6 Q 22 -24 0 -18 Q -22 -24 -44 -6 Z" fill="#4A3228" />
        )}
        {character.species === "child" && (
          <path d="M -44 -8 Q -18 -54 32 -36 Q 44 -22 44 -8 Q 4 -26 -44 -8 Z" fill="#3B2820" />
        )}
        {character.species === "grandparents" && (
          <>
            <path d="M -44 -14 Q 0 -46 44 -14" fill="none" stroke="#ECEFF1" strokeWidth={13} strokeLinecap="round" />
            <circle cx={-16} cy={0} r={14} fill="none" stroke={p.accent} strokeWidth={3.5} />
            <circle cx={16} cy={0} r={14} fill="none" stroke={p.accent} strokeWidth={3.5} />
            <line x1={-2} y1={0} x2={2} y2={0} stroke={p.accent} strokeWidth={3.5} />
          </>
        )}
        {character.species === "owl" && (
          <>
            <circle cx={-18} cy={-4} r={20} fill="#FFFFFF" stroke={p.secondary} strokeWidth={4.5} />
            <circle cx={18} cy={-4} r={20} fill="#FFFFFF" stroke={p.secondary} strokeWidth={4.5} />
            <line x1={-1} y1={-4} x2={1} y2={-4} stroke={p.secondary} strokeWidth={4} />
          </>
        )}

        {/* Cheeks */}
        <ellipse cx={-25} cy={12} rx={8.5} ry={5.5} fill={p.cheeks} opacity={0.7} />
        <ellipse cx={25} cy={12} rx={8.5} ry={5.5} fill={p.cheeks} opacity={0.7} />

        {/* Expressive Eyebrows */}
        <line
          x1={-26}
          y1={-17 + browTilt * 0.4}
          x2={-10}
          y2={-17 - browTilt * 0.4}
          stroke={p.outline}
          strokeWidth={3.5}
          strokeLinecap="round"
        />
        <line
          x1={10}
          y1={-17 - browTilt * 0.4}
          x2={26}
          y2={-17 + browTilt * 0.4}
          stroke={p.outline}
          strokeWidth={3.5}
          strokeLinecap="round"
        />

        {/* Eyes (Blinking & Emotional) */}
        {blinkClosed ? (
          <>
            <path d="M -23 -3 Q -17 3 -11 -3" fill="none" stroke={p.outline} strokeWidth={3.8} strokeLinecap="round" />
            <path d="M 11 -3 Q 17 3 23 -3" fill="none" stroke={p.outline} strokeWidth={3.8} strokeLinecap="round" />
          </>
        ) : (
          <>
            <circle cx={-17} cy={-4} r={emotion === "surprised" ? 8 : 6.5} fill={p.outline} />
            <circle cx={17} cy={-4} r={emotion === "surprised" ? 8 : 6.5} fill={p.outline} />
            <circle cx={-15} cy={-6} r={2.3} fill="#FFFFFF" />
            <circle cx={19} cy={-6} r={2.3} fill="#FFFFFF" />
          </>
        )}

        {/* Nose / Beak */}
        {character.species === "rabbit" && <ellipse cx={0} cy={8} rx={5.5} ry={4} fill={p.cheeks} />}
        {character.species === "cat" && <polygon points="-5,5 5,5 0,12" fill={p.accent} />}
        {character.species === "owl" && (
          <g transform={`translate(0, ${isSpeaking ? openness * 3 : 0})`}>
            <polygon points="-7,6 7,6 0,19" fill={p.secondary} stroke={p.outline} strokeWidth={2.5} />
          </g>
        )}
        {character.species === "grandparents" && (
          <path d="M -18 18 Q 0 28 18 18" fill="#ECEFF1" stroke={p.outline} strokeWidth={2.5} />
        )}

        {/* Progressive Synced Lip-Sync Mouth (v1+v2+v3) */}
        {character.species !== "owl" && renderMouth(viseme, openness, emotion, isSpeaking, p.outline, 21)}
      </g>
    </g>
  );
};
