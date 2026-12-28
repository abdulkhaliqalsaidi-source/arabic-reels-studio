import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { AR_PRIMARY_FONT, AR_SOFT_FONT } from "./fonts";
import type { TransitionType, WordCue } from "./types";

export const SceneTransitionOverlay: React.FC<{
  type: TransitionType;
  frames: number;
  transitionFrames: number;
}> = ({ type, frames, transitionFrames }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  if (type === "none") return null;

  const tf = Math.min(transitionFrames, Math.floor(frames * 0.25));
  if (frame > tf) return null;

  const prog = interpolate(frame, [0, tf], [0, 1], { extrapolateRight: "clamp" });

  if (type === "iris") {
    const r = prog * Math.hypot(width, height) * 0.65;
    return (
      <AbsoluteFill style={{ pointerEvents: "none" }}>
        <svg width={width} height={height}>
          <defs>
            <mask id="iris_mask">
              <rect x={0} y={0} width={width} height={height} fill="white" />
              <circle cx={width / 2} cy={height / 2} r={r} fill="black" />
            </mask>
          </defs>
          <rect x={0} y={0} width={width} height={height} fill="#FFF8E7" mask="url(#iris_mask)" />
        </svg>
      </AbsoluteFill>
    );
  }

  if (type === "book_page") {
    const xOffset = -prog * width;
    return (
      <AbsoluteFill style={{ pointerEvents: "none" }}>
        <div
          style={{
            width: width,
            height: height,
            transform: `translateX(${xOffset}px)`,
            background: "linear-gradient(90deg, #FFFDF7 0%, #FFEFC7 94%, #E6C78A 100%)",
            boxShadow: "18px 0 42px rgba(45, 30, 10, 0.18)",
          }}
        />
      </AbsoluteFill>
    );
  }

  if (type === "bubbles" || type === "stars") {
    const op = 1 - prog;
    return (
      <AbsoluteFill style={{ pointerEvents: "none", opacity: op }}>
        <svg width={width} height={height}>
          {Array.from({ length: 9 }).map((_, i) => {
            const cx = ((i * 197 + 120) % width);
            const cy = height - prog * height * 0.45 - (i % 3) * 180;
            return (
              <circle
                key={`tr_b_${i}`}
                cx={cx}
                cy={cy}
                r={26 + (i % 4) * 14}
                fill={type === "stars" ? "#FFD54F" : "#81D4FA"}
                stroke="#FFFFFF"
                strokeWidth={4}
                opacity={0.78}
              />
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  // wipe_soft
  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        backgroundColor: "#FFF9EC",
        opacity: (1 - prog) * 0.55,
      }}
    />
  );
};

export const ArabicKaraokeCaptions: React.FC<{
  text: string;
  wordCues: WordCue[];
  speakerName?: string;
  speakerColor?: string;
  isVertical: boolean;
}> = ({ text, wordCues, speakerName, speakerColor = "#4A90D9", isVertical }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });

  const words = wordCues.length ? wordCues : text.split(" ").map((w, idx) => ({ word: w, startFrame: idx * 8, endFrame: (idx + 1) * 8, viseme: "mid" as const, emphasis: 0.5 }));

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: isVertical ? 205 : 42,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        paddingLeft: isVertical ? 44 : 120,
        paddingRight: isVertical ? 44 : 120,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          backgroundColor: "transparent",
          padding: isVertical ? "8px 18px" : "8px 24px",
          maxWidth: isVertical ? 960 : 1480,
          transform: `translateY(${(1 - enter) * 18}px)`,
          direction: "rtl",
          textAlign: "center",
          fontFamily: AR_PRIMARY_FONT,
          fontSize: isVertical ? 40 : 42,
          lineHeight: 1.48,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "0 10px",
          textShadow: "0 3px 0 #1A2332, 0 -3px 0 #1A2332, 3px 0 0 #1A2332, -3px 0 0 #1A2332, 2px 2px 0 #1A2332, -2px -2px 0 #1A2332, 2px -2px 0 #1A2332, -2px 2px 0 #1A2332, 0 8px 18px rgba(0,0,0,0.45)",
        }}
      >
        {speakerName && (
          <span
            style={{
              backgroundColor: speakerColor,
              color: "#FFFFFF",
              borderRadius: 16,
              padding: "2px 14px",
              fontSize: isVertical ? 24 : 26,
              alignSelf: "center",
              marginLeft: 8,
              textShadow: "none",
            }}
          >
            {speakerName}
          </span>
        )}
        {words.map((wc, idx) => {
          const isActive = frame >= wc.startFrame && frame <= wc.endFrame;
          return (
            <span
              key={`kw_${idx}`}
              style={{
                color: isActive ? "#FFD54F" : "#FFFFFF",
                transform: isActive ? "scale(1.06)" : "scale(1)",
                display: "inline-block",
              }}
            >
              {wc.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};

export const ClosingMoralCard: React.FC<{
  title: string;
  moral: string;
  channelName: string;
  designer: string;
  isVertical: boolean;
}> = ({ title, moral, channelName, designer, isVertical }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 100 } });

  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(160deg, #FFF7E0 0%, #E1F5FE 55%, #F3E5F5 100%)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        direction: "rtl",
        padding: isVertical ? 60 : 90,
      }}
    >
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "6px solid #FFA726",
          borderRadius: 42,
          padding: isVertical ? "54px 44px" : "54px 74px",
          maxWidth: isVertical ? 940 : 1320,
          textAlign: "center",
          boxShadow: "0 24px 56px rgba(40, 50, 90, 0.14)",
          transform: `scale(${0.88 + 0.12 * pop})`,
        }}
      >
        <div style={{ fontFamily: AR_SOFT_FONT, fontSize: isVertical ? 30 : 32, color: "#4A90D9", marginBottom: 14 }}>
          {channelName} • {title}
        </div>
        <div style={{ fontFamily: AR_PRIMARY_FONT, fontSize: isVertical ? 54 : 62, color: "#263238", lineHeight: 1.4 }}>
          {moral}
        </div>
        <div
          style={{
            marginTop: 28,
            display: "inline-block",
            backgroundColor: "#4A90D9",
            color: "#FFFFFF",
            borderRadius: 999,
            padding: "12px 34px",
            fontFamily: AR_SOFT_FONT,
            fontSize: isVertical ? 28 : 30,
          }}
        >
          اشتركوا وتابعوا المغامرة القادمة!
        </div>
        <div style={{ marginTop: 22, fontFamily: AR_SOFT_FONT, fontSize: isVertical ? 22 : 24, color: "#607D8B" }}>
          {designer}
        </div>
      </div>
    </AbsoluteFill>
  );
};
