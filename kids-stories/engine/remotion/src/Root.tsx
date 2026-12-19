import { Composition } from "remotion";
import rawStory from "./active-story.json";
import { KidsStoryComposition } from "./KidsStoryComposition";
import { KidsStoryProComposition } from "./KidsStoryProComposition";
import { KidsThumbnailComposition } from "./KidsThumbnailComposition";
import type { ActiveStoryPayload } from "./types";

const story = rawStory as unknown as ActiveStoryPayload;

export const RemotionRoot: React.FC = () => {
  const fps = story.fps || 30;
  const totalFrames = Math.max(30, story.totalFrames || 120);

  return (
    <>
      <Composition
        id="KidsStoryHorizontal"
        component={KidsStoryProComposition}
        durationInFrames={totalFrames}
        fps={fps}
        width={1920}
        height={1080}
        defaultProps={{ story }}
      />
      <Composition
        id="KidsStoryVertical"
        component={KidsStoryProComposition}
        durationInFrames={totalFrames}
        fps={fps}
        width={1080}
        height={1920}
        defaultProps={{ story }}
      />
      <Composition
        id="KidsStoryClassicHorizontal"
        component={KidsStoryComposition}
        durationInFrames={totalFrames}
        fps={fps}
        width={1920}
        height={1080}
        defaultProps={{ story }}
      />
      <Composition
        id="KidsThumbnail"
        component={KidsThumbnailComposition}
        durationInFrames={1}
        fps={fps}
        width={1280}
        height={720}
        defaultProps={{ story }}
      />
    </>
  );
};
