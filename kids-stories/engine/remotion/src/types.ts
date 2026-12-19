export type FormatMode = "horizontal" | "vertical";

export type Emotion =
  | "happy"
  | "sad"
  | "surprised"
  | "angry"
  | "thinking"
  | "sleepy";

export type Action =
  | "idle"
  | "walk"
  | "jump"
  | "wave"
  | "talk"
  | "run"
  | "hug"
  | "point";

export type EnvId =
  | "forest"
  | "house"
  | "bedroom"
  | "school"
  | "garden"
  | "beach"
  | "space"
  | "market";

export type TimeOfDay = "day" | "sunset" | "night";
export type WeatherType = "clear" | "leaves" | "fireflies" | "rain" | "snow" | "stars";
export type TransitionType = "none" | "iris" | "book_page" | "bubbles" | "stars" | "wipe_soft";
export type VisemeType = "closed" | "mid" | "wide" | "round" | "smile" | "dental";

export type MouthFrame = {
  o: number;
  v: VisemeType;
  e: number;
};

export type WordCue = {
  word: string;
  startFrame: number;
  endFrame: number;
  viseme: VisemeType;
  emphasis: number;
};

export type CastMember = {
  id: string;
  x?: number;
  y?: number;
  vertical_x?: number;
  vertical_y?: number;
  scale?: number;
  flip?: boolean;
  emotion: Emotion;
  action: Action;
};

export type PropItem = {
  kind: string;
  x?: number;
  y?: number;
  scale?: number;
  count?: number;
  label?: string;
};

export type EduPayload = {
  kind: "letter" | "number" | "color" | "animal";
  glyph?: string;
  word?: string;
  count?: number;
  color_hex?: string;
  color_name?: string;
};

export type CameraConfig = {
  zoom?: number;
  pan_x?: number;
  pan_y?: number;
  focus?: string;
  shake?: number;
};

export type ScenePayload = {
  id: string;
  act: string;
  bg: EnvId;
  time: TimeOfDay;
  weather: WeatherType;
  speaker: string;
  text: string;
  startFrame: number;
  frames: number;
  speechStartFrame: number;
  speechFrames: number;
  transition: TransitionType;
  camera: CameraConfig;
  dialogueBubble: boolean;
  props: PropItem[];
  fx: string[];
  edu?: EduPayload | null;
  cast: CastMember[];
  mouthFrames: MouthFrame[];
  wordCues: WordCue[];
  emotion: Emotion;
};

export type BibleCharacter = {
  id: string;
  name_ar: string;
  name_en: string;
  species: "child" | "girl" | "grandparents" | "rabbit" | "cat" | "owl";
  role: string;
  palette: {
    primary: string;
    secondary: string;
    accent: string;
    skin_or_fur: string;
    outline: string;
    cheeks: string;
  };
  outfit: {
    signature_item: string;
    top: string;
    bottom: string;
    accessories_unlockable?: string[];
  };
  proportions: {
    head_ratio: number;
    torso_ratio: number;
    limb_ratio: number;
    height_units: number;
  };
  evolution?: {
    locked_visual_identity: boolean;
    current_badges?: string[];
    earned_lessons?: string[];
  };
};

export type ActiveStoryPayload = {
  storyId: string;
  title: string;
  moral: string;
  ageGroup: "3-6" | "7-10";
  mode: "story" | "educational";
  fps: number;
  totalFrames: number;
  closingFrames: number;
  audioFile?: string;
  channelName: string;
  handle: string;
  designer: string;
  transitionFrames: number;
  characters: Record<string, BibleCharacter>;
  environments: Record<string, { id: string; name_ar: string; palettes: Record<TimeOfDay, Record<string, string>> }>;
  scenes: ScenePayload[];
};
