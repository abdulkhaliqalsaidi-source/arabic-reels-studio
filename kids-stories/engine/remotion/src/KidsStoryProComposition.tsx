import React from "react";
import {
  AbsoluteFill,
  Audio,
  Easing,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { CharacterRigV2 } from "./CharacterRigV2";
import { ExtendedWorld } from "./ExtendedWorld";
import { AR_PRIMARY_FONT, AR_SOFT_FONT, ensureArabicFontsLoaded } from "./fonts";
import { PropsAndFxLayer } from "./PropsAndFx";
import {
  ArabicKaraokeCaptions,
  ClosingMoralCard,
  SceneTransitionOverlay,
} from "./TransitionsAndCaptions";
import type { ActiveStoryPayload, ScenePayload } from "./types";

/**
 * Pro Animation v2 Scene Director:
 * - True character traversal across the world (entering, walking, hopping, stopping, bending to pick carrots!)
 * - Live Virtual Camera tracking the active actor + dynamic shot changes (Wide -> Medium -> Close-Up!)
 * - Organic subtle handheld camera breathing (feels recorded, never static!)
 * - Zero placeholder speech bubbles; live eye gaze toward speaker/prop!
 */
const ProSceneView: React.FC<{
  scene: ScenePayload;
  story: ActiveStoryPayload;
  sceneIdx: number;
}> = ({ scene, story, sceneIdx }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const isVertical = height > width;
  const horizonY = height * 0.65;
  const t = Math.max(0, Math.min(1, frame / Math.max(1, scene.frames - 1)));
  const envSpec = story.environments[scene.bg] || Object.values(story.environments)[0];

  const mouthFrame = scene.mouthFrames[Math.min(frame, Math.max(0, scene.mouthFrames.length - 1))];
  const isSpeechActive = frame >= scene.speechStartFrame && frame <= scene.speechStartFrame + scene.speechFrames;
  const speakerChar = story.characters[scene.speaker];

  // Dynamic Blocking per Scene Act & Action (characters actually traverse & act across the scene!)
  const actorStates = scene.cast.map((member, idx) => {
    const bibleChar = story.characters[member.id];
    const baseRx = isVertical
      ? member.vertical_x ?? (scene.cast.length === 1 ? 0.5 : 0.28 + idx * (0.46 / Math.max(1, scene.cast.length - 1)))
      : member.x ?? 0.5;
    const baseRy = isVertical ? member.vertical_y ?? 0.68 : member.y ?? 0.72;

    let px = baseRx * width;
    let py = Math.min(horizonY + 135, baseRy * height);
    let vx = 0;
    let dynAction: Parameters<typeof CharacterRigV2>[0]["action"] = member.action;
    let dynFlip = Boolean(member.flip);
    let holdingCarrot = false;
    let holdingBasket = false;

    // Cinematic entrance & movement choreography per act & story!
    if (story.storyId.includes("mishmish-beach")) {
      if (scene.id === "mb01_beach_run") {
        const walkEnd = 0.52;
        if (t < walkEnd) {
          const u = Easing.out(Easing.cubic)(t / walkEnd);
          const xStart = member.id === "mishmish" ? -120 : -220;
          px = xStart + (baseRx * width - xStart) * u;
          vx = 6.0 * (1 - u * 0.4);
          dynAction = "run";
          dynFlip = false;
        } else {
          dynAction = member.id === "arnoub" ? "jump" : "wave";
        }
      } else if (scene.id === "mb02_find_shell" && member.id === "mishmish") {
        if (t < 0.36) {
          const u = Easing.out(Easing.quad)(t / 0.36);
          px = width * 0.16 + (baseRx * width - width * 0.16) * u;
          vx = 5.2 * (1 - u * 0.5);
          dynAction = "run";
        } else if (t < 0.66) {
          dynAction = "pickup";
        } else {
          dynAction = "jump";
        }
      } else if (scene.id === "mb03_salma_joins") {
        if (member.id === "salma" && t < 0.44) {
          const u = Easing.out(Easing.cubic)(t / 0.44);
          px = width + 110 + (baseRx * width - (width + 110)) * u;
          vx = -5.2 * (1 - u * 0.5);
          dynAction = "walk";
          dynFlip = true;
        } else if (member.id === "mishmish") {
          dynAction = "point";
        }
      } else if (scene.id === "mb04_crab_surprise") {
        if (member.id === "mishmish") {
          // Cute surprised hop back when the little crab peeks out!
          const hopBack = Easing.out(Easing.quad)(Math.min(1, t / 0.45));
          px = baseRx * width - hopBack * 55;
          vx = t < 0.45 ? -2.2 : 0;
          dynAction = t < 0.35 ? "jump" : "idle";
        }
      } else if (scene.id === "mb05_return_sea" && member.id === "mishmish") {
        // Walks gently forward toward the shimmering sea and bends down to place the shell safely!
        if (t < 0.48) {
          const u = Easing.inOut(Easing.quad)(t / 0.48);
          px = width * 0.24 + (baseRx * width - width * 0.24) * u;
          vx = 3.4 * (1 - u * 0.4);
          dynAction = "walk";
        } else if (t < 0.76) {
          dynAction = "pickup";
        } else {
          dynAction = "wave";
        }
      } else if (scene.id === "mb06_happy_ending") {
        dynAction = member.id === "mishmish" ? "jump" : "wave";
      }
    } else if (scene.act === "hook" && member.id === "arnoub") {
      if (scene.id === "sc01_morning_forest") {
        // Arnoub hops/walks energetically from off-screen left into the clearing, then waves & jumps!
        const walkEnd = 0.48;
        if (t < walkEnd) {
          const u = Easing.out(Easing.cubic)(t / walkEnd);
          const xStart = -120;
          const xEnd = baseRx * width;
          px = xStart + (xEnd - xStart) * u;
          vx = ((xEnd - xStart) / (walkEnd * scene.frames)) * (1.2 - u * 0.6);
          dynAction = "walk";
          dynFlip = false;
        } else {
          px = baseRx * width;
          dynAction = t < 0.78 ? "wave" : "jump";
        }
      } else if (scene.id === "sc04_discovery") {
        // Arnoub runs toward the carrot patch, bends down to pick a carrot, and holds it up joyfully!
        const runEnd = 0.35;
        const pickEnd = 0.62;
        if (t < runEnd) {
          const u = Easing.out(Easing.quad)(t / runEnd);
          px = width * 0.14 + (width * 0.42 - width * 0.14) * u;
          vx = 6.2 * (1 - u * 0.5);
          dynAction = "run";
          holdingBasket = true;
        } else if (t < pickEnd) {
          px = width * 0.42;
          dynAction = "pickup";
          holdingBasket = true;
        } else {
          px = width * 0.42;
          dynAction = "jump";
          holdingCarrot = true;
        }
      }
    } else if (scene.act === "problem") {
      // Mishmish walks in from the right; Arnoub turns away slightly holding his basket!
      if (member.id === "mishmish") {
        const walkEnd = 0.42;
        if (t < walkEnd) {
          const u = Easing.out(Easing.cubic)(t / walkEnd);
          px = width + 110 + (baseRx * width - (width + 110)) * u;
          vx = -5.5 * (1 - u * 0.5);
          dynAction = "walk";
          dynFlip = true;
        }
      } else if (member.id === "arnoub") {
        holdingBasket = true;
        // Subtle step back defensively when refusing
        const back = Easing.inOut(Easing.sin)(Math.min(1, t / 0.6));
        px = baseRx * width - back * 36;
        vx = t < 0.6 ? -0.9 : 0;
      }
    } else if (scene.act === "attempt" && member.id === "arnoub") {
      // Struggles walking slowly with heavy basket, then pauses thinking!
      holdingBasket = true;
      const walkEnd = 0.45;
      if (t < walkEnd) {
        const u = t / walkEnd;
        px = width * 0.25 + (baseRx * width - width * 0.25) * u;
        vx = 1.8;
        dynAction = "walk";
      } else {
        dynAction = "point";
      }
    } else if (scene.act === "lesson") {
      if (member.id === "boma") {
        // Wise Owl swoops gently down onto her perch!
        const swoop = Easing.out(Easing.cubic)(Math.min(1, t / 0.35));
        py = (baseRy * height - 160) + 160 * swoop;
      } else if (member.id === "arnoub") {
        // Arnoub walks closer to listen carefully to Boma!
        const step = Easing.out(Easing.quad)(Math.min(1, t / 0.4));
        px = (baseRx * width - 90) + 90 * step;
        vx = t < 0.4 ? 2.4 : 0;
        dynAction = t < 0.4 ? "walk" : "idle";
      }
    } else if (scene.act === "resolution") {
      if (scene.id === "sc16_sharing_feast") {
        // Friends gather happily around the carrot platter!
        holdingCarrot = member.id === "arnoub" || member.id === "mishmish";
        const gather = Easing.out(Easing.cubic)(Math.min(1, t / 0.38));
        if (member.id === "salma") {
          px = width + 90 + (baseRx * width - (width + 90)) * gather;
          vx = t < 0.38 ? -5.0 : 0;
          dynAction = t < 0.38 ? "walk" : "wave";
        } else if (member.id === "arnoub") {
          dynAction = t > 0.55 ? "jump" : "hug";
        }
      } else {
        // Warm bedtime / moral closing gentle wave
        dynAction = t > 0.5 ? "wave" : member.action;
      }
    }

    const charScale = (member.scale ?? 1.0) * (isVertical ? 1.22 : 1.38);
    return { member, bibleChar, px, py, vx, dynAction, dynFlip, charScale, holdingCarrot, holdingBasket };
  });

  // Compute Live Eye Gaze Target (everyone looks at the speaker, or speaker looks at friends/carrots!)
  const speakerState = actorStates.find((a) => a.member.id === scene.speaker) || actorStates[0];
  const otherState = actorStates.find((a) => a.member.id !== scene.speaker);

  // Cinematic Virtual Camera: Tracks active speaker + executes Wide -> Medium Close-Up shot progression!
  const shotPush = interpolate(
    frame,
    [0, scene.frames * 0.38, scene.frames * 0.72, scene.frames],
    [1.0, 1.08, 1.18, 1.12],
    { extrapolateRight: "clamp", easing: Easing.inOut(Easing.quad) }
  );
  // Subtle organic handheld camera breathing (never static!)
  const breatheX = Math.sin(frame * 0.045) * 6 + Math.cos(frame * 0.028) * 4;
  const breatheY = Math.cos(frame * 0.052) * 4;
  const targetCamX = speakerState ? speakerState.px : width * 0.5;
  const worldCamX = width * 0.5 + (targetCamX - width * 0.5) * 0.55 + sceneIdx * 240 + breatheX;
  const camShiftX = -(targetCamX - width * 0.5) * 0.24 * (shotPush - 0.85) + breatheX;
  const camShiftY = breatheY;

  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "#FFFDF7" }}>
      {/* Continuous 5-Layer Living Parallax World */}
      <ExtendedWorld
        bg={scene.bg}
        time={scene.time}
        weather={scene.weather}
        palettes={envSpec.palettes}
        camX={worldCamX}
        camY={camShiftY}
        camZoom={shotPush}
      />

      {/* Virtual Camera Transform over Props & Articulated Cast */}
      <AbsoluteFill
        style={{
          transform: `translate(${camShiftX}px, ${camShiftY}px) scale(${shotPush})`,
          transformOrigin: "50% 62%",
        }}
      >
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ position: "absolute", inset: 0 }}>
          <PropsAndFxLayer
            propsList={scene.props || []}
            fxList={scene.fx || []}
            width={width}
            height={height}
          />

          {actorStates.map(({ member, bibleChar, px, py, vx, dynAction, dynFlip, charScale, holdingCarrot, holdingBasket }) => {
            if (!bibleChar) return null;
            const charSpeaking = isSpeechActive && member.id === scene.speaker;
            const lookTarget = member.id === scene.speaker ? otherState : speakerState;
            return (
              <CharacterRigV2
                key={`v2_${member.id}`}
                character={bibleChar}
                x={px}
                y={py}
                vx={vx}
                scale={charScale}
                flip={dynFlip}
                emotion={member.emotion}
                action={dynAction}
                isSpeaking={charSpeaking}
                mouthFrame={charSpeaking ? mouthFrame : undefined}
                lookAtX={lookTarget?.px}
                lookAtY={lookTarget ? lookTarget.py - 140 : undefined}
                holdingCarrot={holdingCarrot}
                holdingBasket={holdingBasket}
              />
            );
          })}
        </svg>
      </AbsoluteFill>

      {/* Clean Minimal Top Title Pill (No distracting placeholder bubbles!) */}
      <div
        style={{
          position: "absolute",
          top: isVertical ? 76 : 32,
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
            boxShadow: "0 6px 18px rgba(0,0,0,0.08)",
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

export const KidsStoryProComposition: React.FC<{ story: ActiveStoryPayload }> = ({ story }) => {
  ensureArabicFontsLoaded();
  const { width, height } = useVideoConfig();
  const isVertical = height > width;
  const closingStart = story.totalFrames - story.closingFrames;

  return (
    <AbsoluteFill>
      {story.audioFile ? <Audio src={staticFile(story.audioFile)} /> : null}
      {story.scenes.map((sc, idx) => (
        <Sequence key={sc.id} from={sc.startFrame} durationInFrames={sc.frames}>
          <ProSceneView scene={sc} story={story} sceneIdx={idx} />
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
