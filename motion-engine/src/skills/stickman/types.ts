export interface StickmanCastMember {
  outfit?: string;
  shirt?: string;
  pants?: string;
  head?: string;
  x?: number;
  facing?: number;
  scale?: number;
  face?: string;
  pose?: string;
  prop?: string | null;
}

export interface StickmanWord {
  text: string;
  t0: number;
  t1: number;
  star?: boolean;
}

export interface StickmanTimelineLine {
  who: string;
  say: string;
  t0: number;
  t1: number;
  face?: string;
  pose?: string;
  prop?: string | null;
  shot?: 'wide' | 'medium' | 'close';
  focus?: string;
  mark?: string;
  shake?: boolean;
  flash?: boolean;
  react?: Record<string, {face?: string; pose?: string; mark?: string}>;
  words?: StickmanWord[];
  word_timings?: Array<{word: string; start: number; end: number}>;
  mouth?: number[];
}

export interface StickmanSkitSpec {
  title?: string;
  lang?: 'ar' | 'en';
  font?: string;
  scene?: string;
  sign?: string;
  props?: string[];
  handle?: string;
  endcard?: boolean;
  end_tag?: string;
  end_text?: string;
  caption_y?: number;
  caption_box?: boolean;
  karaoke?: boolean;
  end_shot?: string;
  _ar?: boolean;
  _end_lines?: number;
  _card?: number;
  _len?: number;
  cast: Record<string, StickmanCastMember>;
  _timeline?: StickmanTimelineLine[];
  lines?: Array<Record<string, unknown>>;
}
