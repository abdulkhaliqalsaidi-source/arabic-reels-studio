import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { EnvId, TimeOfDay, WeatherType } from "./types";

type Props = {
  bg: EnvId;
  time: TimeOfDay;
  weather: WeatherType;
  palettes: Record<TimeOfDay, Record<string, string>>;
  camX: number; // world camera center X (0..3200)
  camY: number;
  camZoom: number;
};

/**
 * 5-Layer Continuous Storybook World (3x wide connected world: Forest -> Stream Bridge -> Carrot Garden -> Cottage)
 * with warm sunbeams, swaying grass, fluttering butterflies, and subtle foreground depth-of-field bokeh!
 */
export const ExtendedWorld: React.FC<Props> = ({
  bg,
  time,
  weather,
  palettes,
  camX,
  camY,
  camZoom,
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const pal = palettes[time] || palettes.day;
  const horizonY = height * 0.65;
  const isVertical = height > width;
  const isIndoor = bg === "bedroom" || bg === "house" || bg === "school";

  // True multi-depth parallax offsets driven by live Virtual Camera camX!
  const farOff = -(camX - width * 0.5) * 0.18;
  const midOff = -(camX - width * 0.5) * 0.45;
  const worldOff = -(camX - width * 0.5) * 1.0;
  const foreOff = -(camX - width * 0.5) * 1.38;

  const sunX = width * 0.78 + farOff * 0.15;
  const sunY = height * (time === "sunset" ? 0.30 : 0.15);

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ display: "block" }}>
        <defs>
          <linearGradient id={`pro_sky_${bg}_${time}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={pal.skyTop} />
            <stop offset="65%" stopColor={pal.skyBot} />
            <stop offset="100%" stopColor={time === "night" ? pal.skyBot : "#FFFDF6"} />
          </linearGradient>
          <linearGradient id={`pro_gnd_${bg}_${time}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={pal.ground} />
            <stop offset="100%" stopColor={pal.hillMid} />
          </linearGradient>
          <radialGradient id={`sun_glow_${time}`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={time === "night" ? "#FFF59D" : "#FFE082"} stopOpacity="0.65" />
            <stop offset="100%" stopColor={time === "night" ? "#FFF59D" : "#FFE082"} stopOpacity="0" />
          </radialGradient>
          <filter id="fg_dof" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3.5" />
          </filter>
        </defs>

        {/* Layer 0: Rich Atmospheric Sky */}
        <rect x={0} y={0} width={width} height={height} fill={`url(#pro_sky_${bg}_${time})`} />

        {/* Night Stars */}
        {(time === "night" || weather === "stars") &&
          Array.from({ length: 30 }).map((_, i) => {
            const sx = ((i * 197 + 60) % (width - 60)) + 30;
            const sy = ((i * 89 + 30) % Math.floor(horizonY * 0.72)) + 25;
            const tw = 0.4 + 0.6 * Math.abs(Math.sin(frame * 0.09 + i * 1.3));
            return <circle key={`pst_${i}`} cx={sx} cy={sy} r={(i % 3) + 1.8} fill="#FFF9C4" opacity={tw} />;
          })}

        {/* Sun / Moon + Volumetric Warm Sunbeams */}
        {!isIndoor && (
          <g>
            <circle cx={sunX} cy={sunY} r={isVertical ? 140 : 175} fill={`url(#sun_glow_${time})`} />
            <circle cx={sunX} cy={sunY} r={isVertical ? 38 : 48} fill={time === "night" ? "#FFF59D" : "#FFCA28"} />
            {time === "night" && <circle cx={sunX + 14} cy={sunY - 8} r={isVertical ? 31 : 40} fill={pal.skyTop} />}
            {time !== "night" && (
              <g opacity={0.14}>
                <polygon points={`${sunX},${sunY} ${sunX - 420},${height} ${sunX - 240},${height}`} fill="#FFF9C4" />
                <polygon points={`${sunX},${sunY} ${sunX - 110},${height} ${sunX + 80},${height}`} fill="#FFF9C4" />
              </g>
            )}
          </g>
        )}

        {/* Drifting Fluffy Clouds */}
        {!isIndoor && time !== "night" &&
          [0.12, 0.44, 0.78, 1.15].map((r, i) => {
            const cx = ((width * r + frame * (0.4 + i * 0.14) + farOff * 0.6) % (width + 320)) - 160;
            const cy = height * (0.12 + (i % 2) * 0.07);
            return (
              <g key={`pcld_${i}`} transform={`translate(${cx}, ${cy})`} opacity={0.86}>
                <ellipse cx={0} cy={12} rx={78} ry={26} fill="#FFFFFF" />
                <circle cx={-30} cy={-2} r={28} fill="#FFFFFF" />
                <circle cx={18} cy={-8} r={35} fill="#FFFFFF" />
              </g>
            );
          })}

        {/* Animated Distant Birds Flying Across Sky */}
        {!isIndoor && time !== "night" &&
          [0, 1, 2].map((b) => {
            const bx = ((frame * 2.2 + b * 290 + farOff) % (width + 200)) - 100;
            const by = height * (0.20 + b * 0.035) + Math.sin(frame * 0.14 + b) * 8;
            const flap = Math.sin(frame * 0.32 + b * 1.5) * 6;
            return (
              <path
                key={`brd_${b}`}
                d={`M ${bx - 12} ${by + flap} Q ${bx - 5} ${by - 5} ${bx} ${by} Q ${bx + 5} ${by - 5} ${bx + 12} ${by + flap}`}
                fill="none"
                stroke="#455A64"
                strokeWidth={2.5}
                strokeLinecap="round"
                opacity={0.55}
              />
            );
          })}

        {/* Layer 1: Far Rolling Mountain & Hill Silhouette */}
        {!isIndoor ? (
          <g transform={`translate(${farOff}, ${-camY * 0.15})`}>
            <path
              d={`M -600 ${horizonY + 40} Q 200 ${horizonY - 140}, 750 ${horizonY - 30} T 1800 ${horizonY - 90} T 3000 ${horizonY - 40} T 4000 ${horizonY - 80} L 4000 ${height + 100} L -600 ${height + 100} Z`}
              fill={pal.hillFar}
            />
          </g>
        ) : (
          <g>
            <rect x={0} y={horizonY - 200} width={width} height={200} fill={pal.hillFar} opacity={0.5} />
            <rect x={0} y={horizonY - 208} width={width} height={12} fill={pal.hillMid} />
          </g>
        )}

        {/* Layer 2: Mid-Distance Trees, Cottage, OR Animated Sunny Beach Ocean & Palms */}
        <g transform={`translate(${midOff}, ${-camY * 0.35})`}>
          {bg === "beach" ? (
            <>
              {/* Shimmering Ocean Sea Band */}
              <rect x={-800} y={horizonY - 125} width={4800} height={155} fill={pal.hillFar} />
              <rect x={-800} y={horizonY - 58} width={4800} height={85} fill={pal.hillMid} opacity={0.85} />
              {/* Animated Rolling White Wave Crests */}
              {[0, 1, 2].map((wi) => {
                const wy = horizonY - 95 + wi * 38;
                const wx = Math.sin(frame * 0.09 + wi * 1.7) * 32;
                return (
                  <path
                    key={`wv_${wi}`}
                    d={`M ${-600 + wx} ${wy} Q ${200 + wx} ${wy - 14}, ${900 + wx} ${wy} T ${2400 + wx} ${wy} T ${3900 + wx} ${wy}`}
                    fill="none"
                    stroke="#FFFFFF"
                    strokeWidth={6}
                    strokeLinecap="round"
                    opacity={0.72 - wi * 0.14}
                  />
                );
              })}
              {/* Swaying Coastal Palm Trees */}
              {[150, 940, 1820, 2680].map((px, i) => {
                const sway = Math.sin(frame * 0.06 + i) * 3.2;
                return (
                  <g key={`plm_${i}`} transform={`translate(${px}, ${horizonY + 12}) rotate(${sway})`}>
                    <path d="M 0 0 Q -18 -95 10 -185" fill="none" stroke="#8D6E63" strokeWidth={20} strokeLinecap="round" />
                    <path d="M 10 -185 Q -55 -215 -92 -170 Q -40 -175 10 -185 Z" fill="#43A047" />
                    <path d="M 10 -185 Q 75 -215 112 -168 Q 55 -175 10 -185 Z" fill="#66BB6A" />
                    <path d="M 10 -185 Q -30 -245 -68 -225 Q -22 -208 10 -185 Z" fill="#66BB6A" />
                    <path d="M 10 -185 Q 48 -245 86 -222 Q 42 -205 10 -185 Z" fill="#43A047" />
                    <circle cx={4} cy={-174} r={8} fill="#6D4C41" />
                    <circle cx={16} cy={-172} r={8} fill="#5D4037" />
                  </g>
                );
              })}
              {/* Colorful Beach Umbrella */}
              <g transform={`translate(1320, ${horizonY + 18})`}>
                <line x1={0} y1={0} x2={-16} y2={-145} stroke="#8D6E63" strokeWidth={8} strokeLinecap="round" />
                <path d="M -98 -120 Q -18 -195 66 -136 Z" fill="#FF7043" stroke="#FFFFFF" strokeWidth={4} />
                <path d="M -52 -126 Q -18 -190 22 -132 Z" fill="#FFCA28" />
              </g>
            </>
          ) : !isIndoor ? (
            <>
              <path
                d={`M -600 ${horizonY + 25} Q 320 ${horizonY - 78}, 920 ${horizonY - 12} T 2100 ${horizonY - 52} T 3400 ${horizonY - 18} L 4000 ${height + 100} L -600 ${height + 100} Z`}
                fill={pal.hillMid}
              />
              {/* Midground Storybook Trees spanning the 3x-wide world */}
              {[140, 480, 960, 1480, 1980, 2460, 2940].map((tx, i) => {
                const s = 0.85 + (i % 3) * 0.14;
                const sway = Math.sin(frame * 0.05 + i) * 1.8;
                return (
                  <g key={`mt_${i}`} transform={`translate(${tx}, ${horizonY - 10}) scale(${s}) rotate(${sway})`}>
                    <rect x={-16} y={-92} width={32} height={106} rx={10} fill="#795548" />
                    <circle cx={0} cy={-132} r={70} fill={pal.ground} />
                    <circle cx={-44} cy={-106} r={46} fill={pal.hillMid} />
                    <circle cx={44} cy={-106} r={46} fill={pal.hillMid} />
                    <circle cx={-16} cy={-144} r={10} fill="#FF8A80" opacity={0.85} />
                    <circle cx={26} cy={-118} r={9} fill="#FFD54F" opacity={0.9} />
                  </g>
                );
              })}
              {/* Cozy Forest Cottage on the right meadow */}
              <g transform={`translate(2260, ${horizonY - 18})`}>
                <rect x={-82} y={-115} width={164} height={115} rx={12} fill="#FFF3E0" stroke="#8D6E63" strokeWidth={5} />
                <polygon points="-98,-112 0,-182 98,-112" fill="#E65100" stroke="#6D4C41" strokeWidth={5} strokeLinejoin="round" />
                <rect x={-22} y={-62} width={44} height={62} rx={20} fill="#8D6E63" />
                <circle cx={44} cy={-64} r={18} fill={time === "night" ? "#FFE082" : "#B3E5FC"} stroke="#FFFFFF" strokeWidth={4} />
              </g>
            </>
          ) : (
            <g transform={`translate(${width * 0.5}, ${horizonY - 260})`}>
              <rect x={-130} y={-100} width={260} height={190} rx={24} fill={time === "night" ? "#1B2848" : "#B3E5FC"} stroke="#FFFFFF" strokeWidth={12} />
              <line x1={0} y1={-100} x2={0} y2={90} stroke="#FFFFFF" strokeWidth={8} />
              <line x1={-130} y1={-5} x2={130} y2={-5} stroke="#FFFFFF" strokeWidth={8} />
            </g>
          )}
        </g>

        {/* Layer 3: Main Playable Ground Plane + Curved Storybook Path + Swaying Grass */}
        <g transform={`translate(${worldOff}, ${-camY})`}>
          <rect x={-800} y={horizonY} width={4800} height={height - horizonY + 180} fill={`url(#pro_gnd_${bg}_${time})`} />
          {!isIndoor && (
            <>
              {/* Winding sunny footpath connecting Forest -> Garden -> Cottage */}
              <path
                d={`M -400 ${horizonY + 150} Q 600 ${horizonY + 75}, 1350 ${horizonY + 140} T 2800 ${horizonY + 120} L 2800 ${horizonY + 280} Q 1800 ${horizonY + 310}, 1250 ${horizonY + 265} T -400 ${horizonY + 290} Z`}
                fill={pal.path}
                opacity={0.78}
              />
              {/* Living swaying grass tufts */}
              {Array.from({ length: 26 }).map((_, i) => {
                const gx = -200 + i * 135;
                const gy = horizonY + 34 + (i % 3) * 26;
                const sw = Math.sin(frame * 0.1 + i) * 6;
                return (
                  <path
                    key={`gr_${i}`}
                    d={`M ${gx} ${gy} Q ${gx - 8 + sw} ${gy - 18} ${gx - 12 + sw} ${gy - 28} M ${gx} ${gy} Q ${gx + 6 + sw} ${gy - 22} ${gx + 10 + sw} ${gy - 30}`}
                    fill="none"
                    stroke={pal.ground}
                    strokeWidth={4}
                    strokeLinecap="round"
                  />
                );
              })}
            </>
          )}
        </g>

        {/* Fluttering Colorful Butterflies (Living World Polish!) */}
        {!isIndoor && time !== "night" &&
          [0, 1, 2].map((bi) => {
            const bx = ((frame * 1.9 + bi * 340 + midOff * 0.4) % (width + 120)) - 60;
            const by = horizonY - 120 + Math.sin(frame * 0.12 + bi * 2.1) * 44;
            const wing = 6 + Math.abs(Math.sin(frame * 0.45 + bi)) * 8;
            const col = bi === 0 ? "#FFCA28" : bi === 1 ? "#FF8A80" : "#80DEEA";
            return (
              <g key={`bf_${bi}`} transform={`translate(${bx}, ${by})`}>
                <ellipse cx={-wing * 0.6} cy={-3} rx={wing} ry={6} fill={col} opacity={0.9} />
                <ellipse cx={wing * 0.6} cy={-3} rx={wing} ry={6} fill={col} opacity={0.9} />
                <line x1={0} y1={-6} x2={0} y2={6} stroke="#3E2723" strokeWidth={2.5} />
              </g>
            );
          })}

        {/* Weather Particles (Leaves / Fireflies) */}
        {weather === "leaves" &&
          Array.from({ length: 12 }).map((_, i) => {
            const x = ((i * 173 + frame * (2.2 + (i % 3))) % (width + 80)) - 40;
            const y = ((i * 119 + frame * 1.8 + Math.sin(frame * 0.08 + i) * 18) % (horizonY + 120));
            return (
              <ellipse
                key={`plf_${i}`}
                cx={x}
                cy={y}
                rx={10}
                ry={5}
                transform={`rotate(${(frame * 2 + i * 35) % 360} ${x} ${y})`}
                fill={i % 2 === 0 ? "#FFA726" : "#81C784"}
                opacity={0.85}
              />
            );
          })}

        {weather === "fireflies" &&
          Array.from({ length: 14 }).map((_, i) => {
            const x = ((i * 167 + Math.sin(frame * 0.04 + i) * 42) % (width - 80)) + 40;
            const y = horizonY - 220 + ((i * 47 + Math.cos(frame * 0.05 + i * 2) * 34) % 260);
            const glow = 0.35 + 0.65 * Math.abs(Math.sin(frame * 0.09 + i));
            return (
              <g key={`pff_${i}`} opacity={glow}>
                <circle cx={x} cy={y} r={14} fill="#FFF59D" opacity={0.28} />
                <circle cx={x} cy={y} r={5} fill="#FFF59D" />
              </g>
            );
          })}

        {/* Layer 5: Foreground Depth-of-Field Bokeh Bushes (gives true cinematic camera depth!) */}
        {!isIndoor && (
          <g transform={`translate(${foreOff}, 0)`} filter="url(#fg_dof)" opacity={0.48}>
            {[-80, 620, 1480, 2320, 3150].map((fx, i) => (
              <g key={`fgb_${i}`} transform={`translate(${fx}, ${height + 10})`}>
                <circle cx={0} cy={-26} r={74} fill={pal.ground} />
                <circle cx={68} cy={-16} r={54} fill={pal.hillMid} />
              </g>
            ))}
          </g>
        )}
      </svg>
    </AbsoluteFill>
  );
};
