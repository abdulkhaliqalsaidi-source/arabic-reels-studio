export type MapThemeName = 'dark_geo' | 'vox' | 'vintage' | 'satellite';

export interface MapCam {
  lon: number;
  lat: number;
  zoom: number;
  drift?: number;
}

export interface MapRoute {
  points: Array<[number, number]>;
  color?: string;
  width?: number;
  dashed?: boolean;
  draw_sec?: number;
  delay?: number;
  keep?: boolean;
  vehicle?: 'ship' | 'plane' | 'arrow';
}

export interface MapPin {
  lon: number;
  lat: number;
  label?: string;
  color?: string;
  pulse?: boolean;
  delay?: number;
  offset?: [number, number];
}

export interface MapZone {
  lon?: number;
  lat?: number;
  radius_km?: number;
  points?: Array<[number, number]>;
  color?: string;
  fill_alpha?: number;
  line_alpha?: number;
  label?: string;
  label_offset?: [number, number];
  draw_sec?: number;
  delay?: number;
  keep?: boolean;
}

export interface MapMeasure {
  from: [number, number];
  to: [number, number];
  label?: string;
  color?: string;
}

export interface MapStat {
  value: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  no_comma?: boolean;
  label?: string;
  sub?: string;
  color?: string;
  y?: number;
}

export interface MapBeat {
  dur: number;
  t0?: number;
  ease?: number;
  tag?: string;
  title?: string[];
  label?: string;
  quote?: string;
  quote_y?: number;
  say?: string;
  say_y?: number;
  year?: number | string;
  year_sec?: number;
  era?: string;
  _speech_dur?: number;
  word_timings?: Array<{word: string; start: number; end: number}>;
  cam?: MapCam;
  highlight?: Record<string, string>;
  zones?: MapZone[];
  routes?: MapRoute[];
  pins?: MapPin[];
  measure?: MapMeasure | null;
  stat?: MapStat | null;
}

export interface MapStorySpec {
  title?: string;
  lang?: 'ar' | 'en';
  theme?: MapThemeName;
  font?: string;
  handle?: string;
  captions?: boolean;
  karaoke?: boolean;
  endcard?: boolean;
  end_tag?: string;
  end_text?: string;
  end_accent?: string;
  timeline_range?: [number, number];
  _end_beats?: number;
  _card?: number;
  _len?: number;
  _ar?: boolean;
  _range?: [number, number];
  beats: MapBeat[];
  _states?: MapBeat[];
}

export interface GeoCountry {
  code: string;
  name: string;
  polys: Array<{
    ring: Array<[number, number]>; // projected Mercator [mx, my]
    bbox: [number, number, number, number];
  }>;
}
