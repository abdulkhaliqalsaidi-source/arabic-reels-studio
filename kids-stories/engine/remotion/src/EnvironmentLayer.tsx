import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { EnvId, TimeOfDay, WeatherType } from "./types";

type Props = {
  bg: EnvId;
  time: TimeOfDay;
  weather: WeatherType;
  palettes: Record<TimeOfDay, Record<string, string>>;
  cameraOffsetX: number;
  sceneFrames: number;
};

export const EnvironmentLayer: React.FC<Props> = ({
  bg,
  time,
  weather,
  palettes,
  cameraOffsetX,
  sceneFrames,
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const pal = palettes[time] || palettes.day;
  const horizonY = height * 0.66;
  const isVertical = height > width;

  // Multi-layer gentle parallax scroll anchored to scene progression & camera pan
  const baseDrift = interpolate(frame, [0, Math.max(1, sceneFrames)], [0, -28], {
    extrapolateRight: "clamp",
  });
  const farX = (baseDrift + cameraOffsetX) * 0.25;
  const midX = (baseDrift + cameraOffsetX) * 0.55;
  const foreX = (baseDrift + cameraOffsetX) * 0.9;

  const isIndoor = bg === "house" || bg === "bedroom" || bg === "school";
  const celestialX = width * (time === "day" ? 0.82 : time === "sunset" ? 0.78 : 0.82);
  const celestialY = height * (time === "sunset" ? 0.34 : 0.16);

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        style={{ display: "block" }}
      >
        <defs>
          <linearGradient id={`sky_${bg}_${time}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={pal.skyTop} />
            <stop offset="100%" stopColor={pal.skyBot} />
          </linearGradient>
          <linearGradient id={`gnd_${bg}_${time}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={pal.ground} />
            <stop offset="100%" stopColor={pal.hillMid} />
          </linearGradient>
        </defs>

        {/* Layer 0: Sky / Interior Wall */}
        <rect x={0} y={0} width={width} height={height} fill={`url(#sky_${bg}_${time})`} />

        {/* Night Stars / Space Backdrop */}
        {(time === "night" || bg === "space" || weather === "stars") &&
          Array.from({ length: 24 }).map((_, i) => {
            const sx = ((i * 193 + 80) % (width - 80)) + 40;
            const sy = ((i * 97 + 40) % Math.floor(horizonY * 0.78)) + 30;
            const twinkle = 0.45 + 0.55 * Math.sin(frame * 0.12 + i * 1.4);
            return (
              <circle
                key={`st_${i}`}
                cx={sx}
                cy={sy}
                r={(i % 3) + 2}
                fill={pal.accent}
                opacity={twinkle}
              />
            );
          })}

        {/* Sun / Moon / Space Planet */}
        {!isIndoor && bg !== "space" && (
          <g transform={`translate(${celestialX + farX * 0.2}, ${celestialY})`}>
            <circle r={isVertical ? 54 : 64} fill={time === "night" ? "#FFF59D" : "#FFD54F"} opacity={0.26} />
            <circle r={isVertical ? 36 : 44} fill={time === "night" ? "#FFF59D" : "#FFCA28"} />
            {time === "night" && (
              <circle cx={14} cy={-8} r={isVertical ? 30 : 36} fill={pal.skyTop} />
            )}
          </g>
        )}

        {bg === "space" && (
          <g transform={`translate(${width * 0.22 + farX * 0.4}, ${height * 0.24})`}>
            <circle r={72} fill="#FF8A65" />
            <ellipse
              cx={0}
              cy={4}
              rx={118}
              ry={22}
              transform="rotate(-14)"
              fill="none"
              stroke="#FFE082"
              strokeWidth={10}
              opacity={0.8}
            />
          </g>
        )}

        {/* Drifting Clouds */}
        {!isIndoor && bg !== "space" && time !== "night" &&
          [0.18, 0.52, 0.85].map((cxRatio, idx) => {
            const cx = ((width * cxRatio + frame * (0.45 + idx * 0.18) + farX) % (width + 260)) - 130;
            const cy = height * (0.13 + (idx % 2) * 0.08);
            return (
              <g key={`cld_${idx}`} transform={`translate(${cx}, ${cy})`} opacity={0.82}>
                <ellipse cx={0} cy={10} rx={68} ry={24} fill="#FFFFFF" />
                <circle cx={-26} cy={-2} r={26} fill="#FFFFFF" />
                <circle cx={16} cy={-6} r={32} fill="#FFFFFF" />
              </g>
            );
          })}

        {/* Layer 1: Far Parallax Hills / Interior Wainscoting */}
        {!isIndoor ? (
          <g transform={`translate(${farX}, 0)`}>
            <path
              d={`M -160 ${horizonY + 40} Q ${width * 0.2} ${horizonY - 110}, ${width * 0.48} ${horizonY - 20} T ${width + 180} ${horizonY - 50} L ${width + 180} ${height} L -160 ${height} Z`}
              fill={pal.hillFar}
            />
          </g>
        ) : (
          <g>
            <rect x={0} y={horizonY - 180} width={width} height={180} fill={pal.hillFar} opacity={0.55} />
            <rect x={0} y={horizonY - 188} width={width} height={12} fill={pal.hillMid} />
          </g>
        )}

        {/* Layer 2: Mid Parallax Environment Scenery */}
        <g transform={`translate(${midX}, 0)`}>
          {!isIndoor && (
            <path
              d={`M -180 ${horizonY + 30} Q ${width * 0.28} ${horizonY - 68}, ${width * 0.56} ${horizonY - 6} T ${width + 200} ${horizonY - 38} L ${width + 200} ${height} L -180 ${height} Z`}
              fill={pal.hillMid}
            />
          )}

          {/* Forest & Garden rounded trees & flowers */}
          {(bg === "forest" || bg === "garden") &&
            [0.09, 0.24, 0.78, 0.92].map((r, i) => {
              const tx = width * r;
              const ty = horizonY - 12;
              const s = (isVertical ? 0.85 : 1.1) * (i % 2 === 0 ? 1.0 : 0.88);
              return (
                <g key={`tree_${i}`} transform={`translate(${tx}, ${ty}) scale(${s})`}>
                  <rect x={-16} y={-88} width={32} height={105} rx={10} fill="#795548" />
                  <circle cx={0} cy={-130} r={68} fill={pal.ground} />
                  <circle cx={-42} cy={-105} r={46} fill={pal.hillMid} />
                  <circle cx={42} cy={-105} r={46} fill={pal.hillMid} />
                  {bg === "garden" && (
                    <>
                      <circle cx={-20} cy={-135} r={9} fill="#FF8A80" />
                      <circle cx={24} cy={-115} r={9} fill="#FFD54F" />
                    </>
                  )}
                </g>
              );
            })}

          {/* School Chalkboard & Window */}
          {bg === "school" && (
            <g>
              <rect
                x={width * 0.5 - (isVertical ? 260 : 380)}
                y={horizonY - (isVertical ? 410 : 380)}
                width={isVertical ? 520 : 760}
                height={isVertical ? 260 : 280}
                rx={24}
                fill="#1B5E20"
                stroke="#8D6E63"
                strokeWidth={16}
              />
              <rect
                x={width * 0.12 - 75}
                y={horizonY - 340}
                width={150}
                height={150}
                rx={16}
                fill="#B3E5FC"
                stroke="#FFFFFF"
                strokeWidth={10}
              />
            </g>
          )}

          {/* House & Bedroom Cozy Window + Shelves */}
          {(bg === "house" || bg === "bedroom") && (
            <g>
              <rect
                x={width * 0.5 - 125}
                y={horizonY - 360}
                width={250}
                height={180}
                rx={22}
                fill={time === "night" ? "#1E2B4D" : "#B3E5FC"}
                stroke="#FFFFFF"
                strokeWidth={12}
              />
              <line x1={width * 0.5} y1={horizonY - 360} x2={width * 0.5} y2={horizonY - 180} stroke="#FFFFFF" strokeWidth={8} />
              <line x1={width * 0.5 - 125} y1={horizonY - 270} x2={width * 0.5 + 125} y2={horizonY - 270} stroke="#FFFFFF" strokeWidth={8} />
              {bg === "bedroom" && (
                <g transform={`translate(${width * 0.16}, ${horizonY - 75})`}>
                  <rect x={-110} y={-20} width={220} height={85} rx={18} fill="#7E57C2" />
                  <rect x={-96} y={-44} width={75} height={32} rx={12} fill="#FFF9C4" />
                </g>
              )}
            </g>
          )}

          {/* Beach Sea Waves & Umbrella */}
          {bg === "beach" && (
            <g>
              <rect x={-180} y={horizonY - 75} width={width + 360} height={95} fill={pal.hillFar} />
              <path
                d={`M -160 ${horizonY + 8} Q ${width * 0.25} ${horizonY - 12}, ${width * 0.5} ${horizonY + 8} T ${width + 160} ${horizonY + 8}`}
                fill="none"
                stroke="#FFFFFF"
                strokeWidth={8}
                opacity={0.7}
              />
            </g>
          )}

          {/* Market Colorful Canopies */}
          {bg === "market" &&
            [0.2, 0.8].map((r, i) => (
              <g key={`mkt_${i}`} transform={`translate(${width * r}, ${horizonY - 20})`}>
                <rect x={-110} y={-150} width={220} height={150} fill="#FFF8E1" stroke="#8D6E63" strokeWidth={5} />
                <path d="M -126 -150 L 126 -150 L 106 -196 L -106 -196 Z" fill={i === 0 ? "#FF7043" : "#26A69A"} />
              </g>
            ))}
        </g>

        {/* Layer 3: Foreground Ground / Storybook Path */}
        <g transform={`translate(${foreX * 0.35}, 0)`}>
          <rect x={-120} y={horizonY} width={width + 240} height={height - horizonY + 40} fill={`url(#gnd_${bg}_${time})`} />
          <path
            d={`M ${width * 0.12} ${height} Q ${width * 0.45} ${horizonY + 42}, ${width * 0.56} ${horizonY + 6} L ${width * 0.72} ${horizonY + 6} Q ${width * 0.68} ${horizonY + 68}, ${width * 0.88} ${height} Z`}
            fill={pal.path}
            opacity={0.72}
          />
        </g>

        {/* Gentle Kids Weather Particles (Leaves / Fireflies / Rain / Snow) */}
        {weather === "leaves" &&
          Array.from({ length: 12 }).map((_, i) => {
            const x = ((i * 173 + frame * (2.2 + (i % 3))) % (width + 80)) - 40;
            const y = ((i * 119 + frame * 1.9 + Math.sin(frame * 0.08 + i) * 18) % (horizonY + 80));
            return (
              <ellipse
                key={`lf_${i}`}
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
            const x = ((i * 167 + Math.sin(frame * 0.04 + i) * 38) % (width - 80)) + 40;
            const y = horizonY - 220 + ((i * 47 + Math.cos(frame * 0.05 + i * 2) * 32) % 260);
            const glow = 0.35 + 0.65 * Math.abs(Math.sin(frame * 0.09 + i));
            return (
              <g key={`ff_${i}`} opacity={glow}>
                <circle cx={x} cy={y} r={14} fill="#FFF59D" opacity={0.28} />
                <circle cx={x} cy={y} r={5} fill="#FFF59D" />
              </g>
            );
          })}

        {weather === "snow" &&
          Array.from({ length: 18 }).map((_, i) => {
            const x = ((i * 131 + Math.sin(frame * 0.05 + i) * 22) % width);
            const y = ((i * 89 + frame * 2.4) % height);
            return <circle key={`sn_${i}`} cx={x} cy={y} r={5} fill="#FFFFFF" opacity={0.78} />;
          })}

        {weather === "rain" &&
          Array.from({ length: 20 }).map((_, i) => {
            const x = (i * 113 + frame * 2) % width;
            const y = (i * 97 + frame * 11) % height;
            return (
              <line
                key={`rn_${i}`}
                x1={x}
                y1={y}
                x2={x - 5}
                y2={y + 18}
                stroke="#B3E5FC"
                strokeWidth={3}
                strokeLinecap="round"
                opacity={0.55}
              />
            );
          })}
      </svg>
    </AbsoluteFill>
  );
};
