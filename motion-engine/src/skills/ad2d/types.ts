export interface Ad2DSceneItem {
  index: number;
  label_ar?: string;
  role?: string;
  start: number;
  end: number;
  on_screen_text?: string;
  voiceover?: string;
  headline?: string;
  camera_move?: string;
  image_url?: string;
}

export interface Ad2DSpec {
  title?: string;
  product_name?: string;
  cta?: string;
  contact?: string;
  handle?: string;
  font?: string;
  accent?: string;
  bg?: string;
  duration_seconds: number;
  endcard_duration: number;
  end_tag?: string;
  scenes: Ad2DSceneItem[];
}
