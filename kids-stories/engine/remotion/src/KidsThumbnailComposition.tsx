import React from "react";
import { AbsoluteFill } from "remotion";
import { CharacterRig } from "./CharacterRig";
import { EnvironmentLayer } from "./EnvironmentLayer";
import { AR_PRIMARY_FONT, AR_SOFT_FONT, ensureArabicFontsLoaded } from "./fonts";
import { PropsAndFxLayer } from "./PropsAndFx";
import type { ActiveStoryPayload } from "./types";

export const KidsThumbnailComposition: React.FC<{ story: ActiveStoryPayload }> = ({ story }) => {
  ensureArabicFontsLoaded();
  const envSpec = story.environments.garden || story.environments.forest || Object.values(story.environments)[0];
  const hero = story.characters.arnoub || Object.values(story.characters)[0];
  const companion = story.characters.boma || story.characters.mishmish;

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <EnvironmentLayer
        bg="garden"
        time="day"
        weather="leaves"
        palettes={envSpec.palettes}
        cameraOffsetX={0}
        sceneFrames={30}
      />
      <svg width={1280} height={720} viewBox="0 0 1280 720" style={{ position: "absolute", inset: 0 }}>
        <PropsAndFxLayer
          propsList={[{ kind: "carrot_patch", x: 0.78, y: 0.78, count: 5, scale: 1.1 }]}
          fxList={["sparkles"]}
          width={1280}
          height={720}
        />
        {hero && (
          <CharacterRig
            character={hero}
            x={940}
            y={590}
            scale={1.45}
            emotion="happy"
            action="wave"
            isSpeaking={false}
            staticPose
          />
        )}
        {companion && (
          <CharacterRig
            character={companion}
            x={1135}
            y={390}
            scale={0.98}
            flip
            emotion="happy"
            action="point"
            isSpeaking={false}
            staticPose
          />
        )}
      </svg>

      {/* Bold RTL YouTube Thumbnail Headline Card on Left Half */}
      <div
        style={{
          position: "absolute",
          left: 56,
          top: 90,
          width: 680,
          direction: "rtl",
          display: "flex",
          flexDirection: "column",
          gap: 18,
        }}
      >
        <div
          style={{
            alignSelf: "flex-start",
            backgroundColor: "#FFA726",
            color: "#FFFFFF",
            borderRadius: 999,
            padding: "10px 26px",
            fontFamily: AR_SOFT_FONT,
            fontSize: 30,
            boxShadow: "0 8px 20px rgba(0,0,0,0.18)",
          }}
        >
          {story.channelName} • قصة تربوية
        </div>
        <div
          style={{
            backgroundColor: "rgba(255, 253, 245, 0.94)",
            border: "6px solid #4A90D9",
            borderRadius: 34,
            padding: "28px 36px",
            boxShadow: "0 20px 44px rgba(18, 28, 56, 0.22)",
          }}
        >
          <div style={{ fontFamily: AR_PRIMARY_FONT, fontSize: 66, color: "#263238", lineHeight: 1.3 }}>
            {story.title}
          </div>
          <div style={{ fontFamily: AR_SOFT_FONT, fontSize: 32, color: "#E65100", marginTop: 12 }}>
            {story.moral}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
