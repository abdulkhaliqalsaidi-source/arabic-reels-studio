export interface ParkingFramePose {
  t: number;
  cx: number;
  cy: number;
  hd: number;
  steer: number;
  gear: 'D' | 'R' | 'P';
  kind: string;
  pill?: string;
  text?: string;
  obs_dist?: number;
  target_x?: number;
  target_y?: number;
  target_w?: number;
  target_h?: number;
}

export interface ParkingSpec {
  title?: string;
  lang?: 'ar' | 'en';
  font?: string;
  car?: string;
  method?: string;
  handle?: string;
  end_tag?: string;
  end_text?: string;
  total?: number;
  bg_url?: string;
  target?: {x: number; y: number; w: number; h: number};
  frames: ParkingFramePose[];
}
