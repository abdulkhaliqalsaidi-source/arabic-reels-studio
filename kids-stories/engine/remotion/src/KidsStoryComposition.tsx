import React from "react";
import {
  AbsoluteFill,
  Audio,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { CharacterRig } from "./CharacterRig";
import { EnvironmentLayer } from "./EnvironmentLayer";
import { AR_PRIMARY_FONT, AR_SOFT_FONT, ensureArabicFontsLoaded } from "./fonts";
import { EduShowcaseCard, PropsAndFxLayer } from "./PropsAndFx";
import {
  ArabicKaraokeCaptions,
  ClosingMoralCard,
  SceneTransitionOverlay,
} from "./TransitionsAndCaptions";
import type { ActiveStoryPayload, ScenePayload } from "./types";

const SceneView: React.FC<{
  scene: ScenePayload;
  story: ActiveStoryPayload;
  sceneIdx: number;
}> = ({ scene, story, sceneIdx }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const isVertical = height > width;

  // Smart Camera Motion (subtle focus zoom + smooth pan + mild playful surprise shake)
  const targetZoom = scene.camera?.zoom ?? 1.05;
  const zoom = interpolate(frame, [0, scene.frames], [1.0, Math.min(1.32, targetZoom)], {
    extrapolateRight: "clamp",
  });
  const panX = interpolate(frame, [0, scene.frames], [0, (scene.camera?.pan_x ?? 0) * (isVertical ? 0.4 : 0.85)], {
    extrapolateRight: "clamp",
  });
  const panY = interpolate(frame, [0, scene.frames], [0, (scene.camera?.pan_y ?? 0) * 0.5], {
    extrapolateRight: "clamp",
  });
  const shakeAmp = scene.camera?.shake ?? 0;
  const shakeX = shakeAmp > 0 && frame < 18 ? Math.sin(frame * 1.4) * shakeAmp * (1 - frame / 18) : 0;

  const envSpec = story.environments[scene.bg] || Object.values(story.environments)[0];
  const mouthFrame = scene.mouthFrames[Math.min(frame, Math.max(0, scene.mouthFrames.length - 1))];
  const isSpeechActive = frame >= scene.speechStartFrame && frame <= scene.speechStartFrame + scene.speechFrames;

  const speakerChar = story.characters[scene.speaker];
  const horizonY = height * 0.66;

  // Adaptive non-cropping character layout calculation per aspect ratio
  const positionedCast = scene.cast.map((member, idx) => {
    const bibleChar = story.characters[member.id];
    const rx = isVertical
      ? member.vertical_x ?? (scene.cast.length === 1 ? 0.5 : 0.25 + idx * (0.5 / Math.max(1, scene.cast.length - 1)))
      : member.x ?? 0.5;
    const ry = isVertical ? member.vertical_y ?? 0.66 : member.y ?? 0.72;
    const px = rx * width;
    const py = Math.min(horizonY + 115, ry * height);
    const charScale = (member.scale ?? 1.0) * (isVertical ? 1.18 : 1.38);
    return { member, bibleChar, px, py, charScale };
  });

  const speakingPos = positionedCast.find((c) => c.member.id === scene.speaker);

  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "#FFFDF7" }}>
      {/* Camera Group enclosing Parallax Environment + Props + Cast */}
      <AbsoluteFill
        style={{
          transform: `translate(${panX + shakeX}px, ${panY}px) scale(${zoom})`,
          transformOrigin: "50% 58%",
        }}
      >
        <EnvironmentLayer
          bg={scene.bg}
          time={scene.time}
          weather={scene.weather}
          palettes={envSpec.palettes}
          cameraOffsetX={panX}
          sceneFrames={scene.frames}
        />

        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          style={{ position: "absolute", inset: 0 }}
        >
          <PropsAndFxLayer
            propsList={scene.props || []}
            fxList={scene.fx || []}
            width={width}
            height={height}
          />

          {positionedCast.map(({ member, bibleChar, px, py, charScale }) => {
            if (!bibleChar) return null;
            const charSpeaking = isSpeechActive && member.id === scene.speaker;
            return (
              <CharacterRig
                key={`ch_${member.id}`}
                character={bibleChar}
                x={px}
                y={py}
                scale={charScale}
                flip={Boolean(member.flip)}
                emotion={member.emotion}
                action={member.action}
                isSpeaking={charSpeaking}
                mouthFrame={charSpeaking ? mouthFrame : undefined}
              />
            );
          })}
        </svg>

        {/* Dialogue Speech Bubble anchored safely above speaking character's head & ears */}
        {scene.dialogueBubble && speakingPos && isSpeechActive && (
          <div
            style={{
              position: "absolute",
              left: Math.max(40, Math.min(width - 420, speakingPos.px - 160)),
              top: Math.max(isVertical ? 210 : 110, speakingPos.py - 465),
              maxWidth: 360,
              backgroundColor: "#FFFFFF",
              border: `4px solid ${speakerChar?.palette.primary || "#4A90D9"}`,
              borderRadius: 24,
              padding: "10px 18px",
              fontFamily: AR_SOFT_FONT,
              fontSize: isVertical ? 22 : 24,
              color: "#263238",
              direction: "rtl",
              boxShadow: "0 10px 24px rgba(0,0,0,0.12)",
            }}
          >
            {speakerChar?.name_ar} يتحدث...
          </div>
        )}
      </AbsoluteFill>

      {/* Educational Centerpiece Showcase (for educational mode templates) */}
      <EduShowcaseCard edu={scene.edu} width={width} height={height} />

      {/* Top Safe HUD: Title Badge + Progress Pill */}
      <div
        style={{
          position: "absolute",
          top: isVertical ? 82 : 34,
          left: isVertical ? 44 : 76,
          right: isVertical ? 44 : 76,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          direction: "rtl",
          pointerEvents: "none",
        }}
      >
        <div
          style={{
            backgroundColor: "rgba(255, 253, 246, 0.88)",
            border: "3px solid #FFA726",
            borderRadius: 999,
            padding: "8px 22px",
            fontFamily: AR_PRIMARY_FONT,
            fontSize: isVertical ? 24 : 26,
            color: "#3E2723",
          }}
        >
          {story.title}
        </div>
        <div
          style={{
            backgroundColor: "rgba(38, 50, 56, 0.72)",
            color: "#FFFFFF",
            borderRadius: 999,
            padding: "8px 18px",
            fontFamily: AR_SOFT_FONT,
            fontSize: isVertical ? 20 : 22,
          }}
        >
          {sceneIdx + 1} / {story.scenes.length}
        </div>
      </div>

      {/* Synchronized Word-by-Word Arabic Karaoke Subtitles */}
      <ArabicKaraokeCaptions
        text={scene.text}
        wordCues={scene.wordCues}
        speakerName={speakerChar?.name_ar}
        speakerColor={speakerChar?.palette.primary || "#4A90D9"}
        isVertical={isVertical}
      />

      {/* Safe Footer Signature inside Shorts/YouTube safe boundary */}
      <div
        style={{
          position: "absolute",
          bottom: isVertical ? 115 : 8,
          left: 0,
          right: 0,
          textAlign: "center",
          fontFamily: AR_SOFT_FONT,
          fontSize: isVertical ? 18 : 17,
          color: "rgba(38, 50, 56, 0.65)",
          pointerEvents: "none",
        }}
      >
        {story.channelName} • {story.handle}
      </div>

      <SceneTransitionOverlay
        type={scene.transition}
        frames={scene.frames}
        transitionFrames={story.transitionFrames}
      />
    </AbsoluteFill>
  );
};

export const KidsStoryComposition: React.FC<{ story: ActiveStoryPayload }> = ({ story }) => {
  ensureArabicFontsLoaded();
  const { width, height } = useVideoConfig();
  const isVertical = height > width;
  const closingStart = story.totalFrames - story.closingFrames;

  return (
    <AbsoluteFill>
      {story.audioFile ? <Audio src={staticFile(story.audioFile)} /> : null}
      {story.scenes.map((sc, idx) => (
        <Sequence key={sc.id} from={sc.startFrame} durationInFrames={sc.frames}>
          <SceneView scene={sc} story={story} sceneIdx={idx} />
        </Sequence>
      ))}
      <Sequence from={closingStart} durationInFrames={story.closingFrames}>
        <ClosingMoralCard
          title={story.title}
          moral={story.moral}
          channelName={story.channelName}
          designer={story.designer}
          isVertical={isVertical}
        />
      </Sequence>
    </AbsoluteFill>
  );
};
