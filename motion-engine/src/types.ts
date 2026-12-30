export type ThemeName = 'dark' | 'paper' | 'blueprint' | 'emerald';
export type StageName = 'street' | 'houses' | 'plain' | 'office' | 'bank' | 'split';
export type FlowType = 'none' | 'payday' | 'save' | 'spend' | 'harvest';

export interface MonyProps {
  tree?: number;
  fruit?: number;
  pile?: number;
  bars?: number;
  jar?: number;
  debt?: number;
  bills?: number;
  bags?: number;
  chart?: number;
  wallet?: number;
  tv?: number;
  car?: number | string;
  hammock?: number;
  phone?: number;
  card?: number | string;
  hourglass?: number;
}

export interface MonySideState {
  x?: number;
  face?: number;
  pose?: string;
  expr?: string;
  tone?: string;
  show?: boolean;
  flow?: FlowType;
  rate?: number;
  sign?: string;
  signc?: string;
  props?: MonyProps;
  at?: Record<string, number>;
}

export interface MonyBeat {
  dur: number;
  t0?: number;
  ease?: number;
  label?: string;
  tag?: string;
  badge?: string;
  badge_col?: string;
  title?: string[];
  quote?: string;
  quote_y?: number;
  say?: string;
  say_y?: number;
  _speech_dur?: number;
  word_timings?: Array<{word: string; start: number; end: number}>;
  mouth?: number[];
  transition?: 'none' | 'fade' | 'whip_pan' | 'zoom_through';
  lights?: Record<string, number>;
  cam?: {zoom?: number; focus?: 'left' | 'right' | 'center'; push?: number; shake?: boolean | number};
  storm?: number;
  lightning?: boolean;
  crowd?: number;
  shake?: boolean | number;
  left?: MonySideState;
  right?: MonySideState;
  kpi?: {
    value: number;
    prefix?: string;
    suffix?: string;
    label?: string;
    color?: string;
  };
}

export interface MonyStorySpec {
  lang?: 'ar' | 'en';
  font?: string;
  stage?: StageName;
  theme?: ThemeName;
  handle?: string;
  captions?: boolean;
  karaoke?: boolean;
  endcard?: boolean;
  end_text?: string;
  end_accent?: string;
  _end_beats?: number;
  _card?: number;
  _len?: number;
  _ar?: boolean;
  _range?: [number, number];
  audio_path?: string;
  cast?: {
    left?: MonySideState;
    right?: MonySideState;
  };
  beats: MonyBeat[];
  _states?: MonyBeat[];
}

export interface StyledSegment {
  text: string;
  color: string;
}
