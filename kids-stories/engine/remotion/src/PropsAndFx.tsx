import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { AR_PRIMARY_FONT, AR_SOFT_FONT } from "./fonts";
import type { EduPayload, PropItem } from "./types";

const CarrotSvg: React.FC<{ x: number; y: number; scale?: number; rot?: number }> = ({
  x,
  y,
  scale = 1,
  rot = 0,
}) => (
  <g transform={`translate(${x}, ${y}) rotate(${rot}) scale(${scale})`}>
    <path d="M -8 -26 Q -14 -42 -2 -44 Q 0 -30 -2 -24 Z" fill="#66BB6A" stroke="#2E7D32" strokeWidth={2.5} />
    <path d="M 4 -24 Q 14 -42 4 -44 Q 0 -30 2 -24 Z" fill="#81C784" stroke="#2E7D32" strokeWidth={2.5} />
    <path d="M -13 -22 Q 0 -27 13 -22 L 3 26 Q 0 32 -3 26 Z" fill="#FF7043" stroke="#BF360C" strokeWidth={3} />
    <line x1={-6} y1={-8} x2={2} y2={-8} stroke="#FFAB91" strokeWidth={2.5} strokeLinecap="round" />
    <line x1={-4} y1={4} x2={3} y2={4} stroke="#FFAB91" strokeWidth={2.5} strokeLinecap="round" />
  </g>
);

export const PropsAndFxLayer: React.FC<{
  propsList: PropItem[];
  fxList: string[];
  width: number;
  height: number;
}> = ({ propsList, fxList, width, height }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const isVertical = height > width;

  return (
    <g>
      {propsList.map((pr, idx) => {
        const px = (pr.x ?? 0.5) * width;
        const py = (pr.y ?? 0.76) * height * (isVertical ? 0.92 : 1.0);
        const s = (pr.scale ?? 1) * (isVertical ? 0.95 : 1.08);
        const popIn = spring({ frame: Math.max(0, frame - idx * 4), fps, config: { damping: 14, stiffness: 120 } });

        if (pr.kind === "basket") {
          return (
            <g key={`pr_${idx}`} transform={`translate(${px}, ${py}) scale(${s * popIn})`}>
              <CarrotSvg x={-18} y={-28} scale={0.78} rot={-18} />
              <CarrotSvg x={0} y={-34} scale={0.85} rot={4} />
              <CarrotSvg x={20} y={-26} scale={0.76} rot={20} />
              <path d="M -46 -12 L 46 -12 L 34 32 L -34 32 Z" fill="#D7995B" stroke="#6D4C41" strokeWidth={4.5} strokeLinejoin="round" />
              <path d="M -38 -12 Q 0 -58 38 -12" fill="none" stroke="#8D6E63" strokeWidth={7} />
            </g>
          );
        }

        if (pr.kind === "carrot_patch") {
          const count = Math.min(6, pr.count ?? 5);
          return (
            <g key={`pr_${idx}`} transform={`translate(${px}, ${py}) scale(${s * popIn})`}>
              <ellipse cx={0} cy={14} rx={110} ry={22} fill="#6D4C41" opacity={0.45} />
              {Array.from({ length: count }).map((_, ci) => {
                const varyScale = 0.72 + ((ci * 37) % 5) * 0.065;
                const varyRot = ((ci % 2 === 0 ? -1 : 1) * (5 + (ci * 13) % 10));
                const varyY = Math.sin(frame * 0.1 + ci) * 3 + ((ci % 3) - 1) * 5;
                const varyX = (ci - (count - 1) / 2) * 38 + ((ci % 2 === 0 ? -3 : 3));
                return (
                  <CarrotSvg
                    key={`cp_${ci}`}
                    x={varyX}
                    y={varyY}
                    scale={varyScale}
                    rot={varyRot}
                  />
                );
              })}
            </g>
          );
        }

        if (pr.kind === "sharing_platter") {
          return (
            <g key={`pr_${idx}`} transform={`translate(${px}, ${py}) scale(${s * popIn})`}>
              <ellipse cx={0} cy={10} rx={72} ry={18} fill="#FFF8E1" stroke="#FBC02D" strokeWidth={4} />
              <CarrotSvg x={-26} y={-8} scale={0.72} rot={-65} />
              <CarrotSvg x={6} y={-12} scale={0.72} rot={70} />
              <circle cx={26} cy={-4} r={11} fill="#66BB6A" stroke="#2E7D32" strokeWidth={2.5} />
            </g>
          );
        }

        if (pr.kind === "glowing_shell") {
          const glow = 0.45 + 0.55 * Math.abs(Math.sin(frame * 0.14));
          return (
            <g key={`pr_${idx}`} transform={`translate(${px}, ${py}) scale(${s * popIn})`}>
              <circle cx={0} cy={-6} r={46} fill="#FFF59D" opacity={glow * 0.45} />
              <ellipse cx={0} cy={14} rx={36} ry={10} fill="#8D6E63" opacity={0.3} />
              <path d="M -30 8 Q -34 -24 0 -30 Q 34 -24 30 8 Q 0 18 -30 8 Z" fill="#FFD54F" stroke="#E65100" strokeWidth={3.5} />
              <path d="M 0 -28 L 0 12 M -14 -24 L -10 10 M 14 -24 L 10 10" stroke="#F57C00" strokeWidth={2.5} opacity={0.75} />
              <circle cx={-10} cy={-12} r={5} fill="#FFFFFF" opacity={0.85} />
            </g>
          );
        }

        if (pr.kind === "shell_crab") {
          const wiggle = Math.sin(frame * 0.25) * 6;
          const waveClaw = Math.sin(frame * 0.32) * 14;
          return (
            <g key={`pr_${idx}`} transform={`translate(${px}, ${py}) rotate(${wiggle * 0.4}) scale(${s * popIn})`}>
              <ellipse cx={0} cy={16} rx={42} ry={11} fill="#8D6E63" opacity={0.3} />
              {/* Cute tiny sea crab peeking happily out of the golden shell! */}
              <g transform={`translate(-22, -6) rotate(${-20 + waveClaw})`}>
                <path d="M 0 0 Q -18 -14 -24 -26" fill="none" stroke="#FF5252" strokeWidth={6} strokeLinecap="round" />
                <circle cx={-26} cy={-28} r={8} fill="#FF5252" stroke="#B71C1C" strokeWidth={2.5} />
              </g>
              <g transform={`translate(22, -6) rotate(${20 - waveClaw})`}>
                <path d="M 0 0 Q 18 -14 24 -26" fill="none" stroke="#FF5252" strokeWidth={6} strokeLinecap="round" />
                <circle cx={26} cy={-28} r={8} fill="#FF5252" stroke="#B71C1C" strokeWidth={2.5} />
              </g>
              {/* Golden Shell Home on its back */}
              <path d="M -32 4 Q -36 -30 0 -36 Q 36 -30 32 4 Z" fill="#FFD54F" stroke="#E65100" strokeWidth={3.5} />
              <path d="M 0 -34 L 0 2 M -15 -28 L -11 2 M 15 -28 L 11 2" stroke="#F57C00" strokeWidth={2.5} opacity={0.7} />
              {/* Smiling cute crab face */}
              <ellipse cx={0} cy={6} rx={22} ry={13} fill="#FF7043" stroke="#BF360C" strokeWidth={3} />
              <circle cx={-8} cy={-4} r={4.5} fill="#FFFFFF" stroke="#3E2723" strokeWidth={2} />
              <circle cx={8} cy={-4} r={4.5} fill="#FFFFFF" stroke="#3E2723" strokeWidth={2} />
              <circle cx={-8} cy={-4} r={2} fill="#3E2723" />
              <circle cx={8} cy={-4} r={2} fill="#3E2723" />
              <path d="M -6 8 Q 0 14 6 8" fill="none" stroke="#3E2723" strokeWidth={2.5} strokeLinecap="round" />
            </g>
          );
        }

        return null;
      })}

      {/* Cartoon Magical FX: Sparkles, Hearts, Friendly Exclamation */}
      {fxList.includes("sparkles") &&
        Array.from({ length: 8 }).map((_, i) => {
          const sx = width * (0.15 + ((i * 19) % 70) / 100);
          const sy = height * (0.22 + ((i * 23) % 42) / 100) + Math.sin(frame * 0.12 + i) * 14;
          const op = 0.35 + 0.65 * Math.abs(Math.sin(frame * 0.1 + i * 1.1));
          const r = 10 + (i % 3) * 4;
          return (
            <polygon
              key={`spk_${i}`}
              points={`${sx},${sy - r} ${sx + r * 0.35},${sy - r * 0.35} ${sx + r},${sy} ${sx + r * 0.35},${sy + r * 0.35} ${sx},${sy + r} ${sx - r * 0.35},${sy + r * 0.35} ${sx - r},${sy} ${sx - r * 0.35},${sy - r * 0.35}`}
              fill="#FFD54F"
              opacity={op}
            />
          );
        })}

      {fxList.includes("hearts") &&
        Array.from({ length: 5 }).map((_, i) => {
          const hx = width * (0.28 + i * 0.11);
          const hy = height * 0.36 - ((frame * 1.6 + i * 24) % 90);
          const op = 1.0 - (((frame * 1.6 + i * 24) % 90) / 90);
          return (
            <path
              key={`hrt_${i}`}
              d={`M ${hx} ${hy + 8} C ${hx - 16} ${hy - 8}, ${hx - 16} ${hy - 22}, ${hx} ${hy - 12} C ${hx + 16} ${hy - 22}, ${hx + 16} ${hy - 8}, ${hx} ${hy + 8} Z`}
              fill="#FF6B8B"
              opacity={op * 0.85}
            />
          );
        })}
    </g>
  );
};

export const EduShowcaseCard: React.FC<{
  edu?: EduPayload | null;
  width: number;
  height: number;
}> = ({ edu, width, height }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!edu) return null;

  const isVertical = height > width;
  const pop = spring({ frame, fps, config: { damping: 12, stiffness: 110 } });
  const cardW = isVertical ? 820 : 620;
  const cardH = isVertical ? 360 : 410;
  const cardX = isVertical ? (width - cardW) / 2 : width * 0.1;
  const cardY = isVertical ? 235 : 155;

  return (
    <div
      style={{
        position: "absolute",
        left: cardX,
        top: cardY,
        width: cardW,
        height: cardH,
        borderRadius: 36,
        backgroundColor: "rgba(255, 253, 244, 0.94)",
        border: "6px solid #FFA726",
        boxShadow: "0 18px 42px rgba(30, 40, 80, 0.16)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        transform: `scale(${0.86 + 0.14 * pop})`,
        direction: "rtl",
      }}
    >
      <div
        style={{
          fontFamily: AR_PRIMARY_FONT,
          fontSize: isVertical ? 128 : 148,
          color: edu.color_hex || "#1E88E5",
          lineHeight: 1.15,
        }}
      >
        {edu.glyph}
      </div>
      {edu.word && (
        <div
          style={{
            fontFamily: AR_SOFT_FONT,
            fontSize: isVertical ? 46 : 52,
            color: "#3E2723",
            marginTop: 8,
          }}
        >
          {edu.word}
        </div>
      )}
      {edu.kind === "number" && (edu.count ?? 0) > 0 && (
        <div style={{ display: "flex", gap: 18, marginTop: 14 }}>
          {Array.from({ length: Math.min(5, edu.count ?? 0) }).map((_, idx) => (
            <div
              key={`cnt_${idx}`}
              style={{
                width: 34,
                height: 34,
                borderRadius: "50%",
                backgroundColor: "#FF7043",
                border: "3px solid #FFFFFF",
                boxShadow: "0 4px 10px rgba(0,0,0,0.15)",
              }}
            />
          ))}
        </div>
      )}
    </div>
  );
};
