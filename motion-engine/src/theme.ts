import type {StyledSegment, ThemeName} from './types';

export interface ThemePalette {
  bgTop: string;
  bgBottom: string;
  floorTop: string;
  floorBottom: string;
  grid: string | null;
  line: string;
  struct: string;
  structFill: string;
  text: string;
  muted: string;
  handle: string;
  actor: string;
  actorRim: string;
  accent: string;
  glowA: string;
  glowB: string;
  strokeOutline: string;
  pillBg: string;
  pillBorder: string;
  light: boolean;
}

export const COLORS: Record<string, string> = {
  white: '#F4F6FA',
  ink: '#181A22',
  gray: '#8D95A5',
  dim: '#5A6170',
  gold: '#F5C445',
  gold2: '#B8841E',
  red: '#EE4D4D',
  green: '#3AC77B',
  green2: '#1F7D4C',
  blue: '#5BA4FF',
  cyan: '#3CD8E6',
  amber: '#F59E0B',
  pink: '#EC5BA6',
  paper: '#EDE8DC',
  pot: '#B85A34',
};

export const TOK_COLORS: Record<string, string> = {
  '*': 'red',
  '^': 'gold',
  '_': 'green',
  '~': 'cyan',
};

export const THEMES: Record<ThemeName, ThemePalette> = {
  dark: {
    bgTop: '#0B0D14',
    bgBottom: '#151A28',
    floorTop: '#161B27',
    floorBottom: '#0C0F16',
    grid: 'rgba(255,255,255,0.035)',
    line: '#454C5E',
    struct: '#64708A',
    structFill: 'rgba(18,22,34,0.72)',
    text: '#F7F8FC',
    muted: '#B2BBCF',
    handle: 'rgba(200,210,230,0.48)',
    actor: '#F5F6F2',
    actorRim: 'rgba(245,196,69,0.48)',
    accent: '#F5C445',
    glowA: 'rgba(245,196,69,0.20)',
    glowB: 'rgba(60,216,230,0.12)',
    strokeOutline: 'rgba(6,8,14,0.92)',
    pillBg: 'rgba(12,16,28,0.84)',
    pillBorder: 'rgba(245,196,69,0.45)',
    light: false,
  },
  paper: {
    bgTop: '#FAF5EB',
    bgBottom: '#ECE3D2',
    floorTop: '#E2D8C4',
    floorBottom: '#D4C7AF',
    grid: 'rgba(84,72,54,0.09)',
    line: '#554E45',
    struct: '#665D52',
    structFill: 'rgba(248,243,233,0.85)',
    text: '#1C1E26',
    muted: '#5D564C',
    handle: 'rgba(42,38,32,0.45)',
    actor: '#1E222D',
    actorRim: 'rgba(238,77,77,0.32)',
    accent: '#E04444',
    glowA: 'rgba(245,180,60,0.16)',
    glowB: 'rgba(224,68,68,0.09)',
    strokeOutline: 'rgba(252,248,238,0.95)',
    pillBg: 'rgba(255,252,245,0.90)',
    pillBorder: 'rgba(180,164,136,0.65)',
    light: true,
  },
  blueprint: {
    bgTop: '#07152D',
    bgBottom: '#0E2852',
    floorTop: '#0D2347',
    floorBottom: '#07142A',
    grid: 'rgba(92,168,255,0.11)',
    line: '#4A9BFF',
    struct: '#68B0FF',
    structFill: 'rgba(10,30,62,0.72)',
    text: '#F2F7FF',
    muted: '#9FC4F5',
    handle: 'rgba(165,204,255,0.52)',
    actor: '#F6FAFF',
    actorRim: 'rgba(60,216,230,0.55)',
    accent: '#3CD8E6',
    glowA: 'rgba(60,216,230,0.22)',
    glowB: 'rgba(91,164,255,0.18)',
    strokeOutline: 'rgba(4,12,28,0.94)',
    pillBg: 'rgba(8,22,48,0.86)',
    pillBorder: 'rgba(60,216,230,0.55)',
    light: false,
  },
  emerald: {
    bgTop: '#061B15',
    bgBottom: '#0E3328',
    floorTop: '#0C2920',
    floorBottom: '#061611',
    grid: 'rgba(82,210,152,0.075)',
    line: '#4FB082',
    struct: '#65C496',
    structFill: 'rgba(8,32,25,0.75)',
    text: '#F5FAF7',
    muted: '#A4CEB8',
    handle: 'rgba(168,214,190,0.48)',
    actor: '#F6F9F2',
    actorRim: 'rgba(245,196,69,0.50)',
    accent: '#F5C445',
    glowA: 'rgba(58,199,123,0.22)',
    glowB: 'rgba(245,196,69,0.16)',
    strokeOutline: 'rgba(4,16,12,0.94)',
    pillBg: 'rgba(7,26,20,0.86)',
    pillBorder: 'rgba(245,196,69,0.50)',
    light: false,
  },
};

export function resolveColor(input: string | undefined, fallback = '#F5C445'): string {
  if (!input) return fallback;
  return COLORS[input] ?? input;
}

export function getTheme(name?: string): ThemePalette {
  if (name && name in THEMES) return THEMES[name as ThemeName];
  return THEMES.dark;
}

export function hasArabic(text: string | undefined): boolean {
  return Boolean(text && /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/.test(text));
}

export function fontFamilyFor(name: string | undefined, arabic: boolean): string {
  const n = (name ?? '').toLowerCase();
  if (n === 'tajawal') return 'Tajawal, Cairo, sans-serif';
  if (n === 'cairo') return 'Cairo, Tajawal, sans-serif';
  return arabic ? 'Cairo, Tajawal, sans-serif' : 'Inter, Cairo, sans-serif';
}

export function parseTokens(line: string, defaultColor: string, light: boolean): StyledSegment[] {
  const out: StyledSegment[] = [];
  let buf = '';
  let active: string | null = null;
  for (const ch of line) {
    if (ch in TOK_COLORS) {
      if (buf) {
        out.push({
          text: buf,
          color: active
            ? light && active === 'gold'
              ? '#B8720C'
              : COLORS[active] ?? defaultColor
            : defaultColor,
        });
        buf = '';
      }
      active = active ? null : TOK_COLORS[ch];
    } else {
      buf += ch;
    }
  }
  if (buf) {
    out.push({
      text: buf,
      color: active
        ? light && active === 'gold'
          ? '#B8720C'
          : COLORS[active] ?? defaultColor
        : defaultColor,
    });
  }
  return out;
}

export function stripTokens(line: string): string {
  return line.replace(/[*^_~]/g, '');
}
