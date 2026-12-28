export interface AdStudioSpec {
  name?: string;
  lang?: 'ar' | 'en';
  font?: string;
  layout?: string;
  theme?: string;
  eyebrow?: string;
  headline?: string[];
  subheadline?: string;
  features?: string[];
  badge?: string;
  price?: string;
  old_price?: string;
  cta?: string;
  brand_name?: string;
  contact?: string;
  designer?: string;
  accent?: string;
  accent2?: string;
  bg?: string;
  bg2?: string;
  text?: string;
  muted?: string;
  light?: boolean;
  duration?: number;
  width?: number;
  height?: number;
  image_url?: string;
}
