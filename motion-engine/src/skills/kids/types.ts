export interface KidsSceneChar {
  id: string;
  x?: number; // 0..1 normalized
  y?: number; // 0..1 normalized
  vertical_x?: number;
  vertical_y?: number;
  scale?: number;
  flip?: boolean;
  action?: string;
  emotion?: string;
  facing?: number;
}

export interface KidsMouthFrame {
  o?: number;
  v?: string;
  e?: number;
}

export interface KidsSceneItem {
  id?: string;
  bg?: string;
  time?: string;
  weather?: string;
  fx?: string[];
  environment?: string;
  startFrame: number;
  frames?: number;
  durationFrames?: number;
  speaker?: string;
  speakerName?: string;
  text?: string;
  dialogue?: string;
  narration?: string;
  mouthFrames?: KidsMouthFrame[];
  cast?: Array<string | KidsSceneChar>;
  characters?: Array<string | KidsSceneChar>;
}

export interface KidsCharacterMeta {
  id: string;
  name_ar?: string;
  name_en?: string;
}

export interface KidsStorySpec {
  title: string;
  moral?: string;
  channelName?: string;
  handle?: string;
  fps: number;
  totalFrames: number;
  closingFrames: number;
  characters?: Record<string, KidsCharacterMeta>;
  scenes: KidsSceneItem[];
}
