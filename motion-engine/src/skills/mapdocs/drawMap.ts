import {drawFilmGrain, hexToRgba, roundRectPath} from '../mony/motionHelpers';
import type {GeoCountry, MapThemeName} from './types';

export const MAP_W = 1080;
export const MAP_H = 1920;

export interface MapThemePalette {
  ocean1: string;
  ocean2: string;
  grid: string;
  land: string;
  border: string;
  text: string;
  muted: string;
  handle: string;
  scrim: string;
  pillBg: string;
  pillBorder: string;
  cardBg: string;
  accent: string;
  strokeOutline: string;
  light: boolean;
  satellite: boolean;
}

export const MAP_THEMES: Record<MapThemeName, MapThemePalette> = {
  dark_geo: {
    ocean1: '#081322',
    ocean2: '#0E2038',
    grid: 'rgba(62,102,150,0.22)',
    land: '#18263A',
    border: '#3C5A82',
    text: '#F5F7FC',
    muted: '#A3B8D6',
    handle: 'rgba(180,200,228,0.52)',
    scrim: '#050B16',
    pillBg: 'rgba(9,16,28,0.88)',
    pillBorder: '#43638F',
    cardBg: '#09101C',
    accent: '#F5C445',
    strokeOutline: 'rgba(6,10,18,0.95)',
    light: false,
    satellite: false,
  },
  vox: {
    ocean1: '#C4DDEC',
    ocean2: '#B0D0E4',
    grid: 'rgba(120,152,174,0.26)',
    land: '#F4EDE0',
    border: '#8E8476',
    text: '#1B1E28',
    muted: '#5D584F',
    handle: 'rgba(84,78,70,0.58)',
    scrim: '#F2ECE2',
    pillBg: 'rgba(252,249,243,0.92)',
    pillBorder: '#B8AE9E',
    cardBg: '#F4EFE4',
    accent: '#E04444',
    strokeOutline: 'rgba(252,249,243,0.96)',
    light: true,
    satellite: false,
  },
  vintage: {
    ocean1: '#D2C6AE',
    ocean2: '#C2B49A',
    grid: 'rgba(130,112,86,0.22)',
    land: '#EDE2CC',
    border: '#7C684F',
    text: '#2B2016',
    muted: '#665440',
    handle: 'rgba(102,84,64,0.58)',
    scrim: '#E6DAC4',
    pillBg: 'rgba(244,236,220,0.92)',
    pillBorder: '#9B8468',
    cardBg: '#E8DCC4',
    accent: '#C47A16',
    strokeOutline: 'rgba(248,242,230,0.96)',
    light: true,
    satellite: false,
  },
  satellite: {
    ocean1: '#05152A',
    ocean2: '#0B2444',
    grid: 'rgba(190,220,248,0.14)',
    land: '#22342C',
    border: 'rgba(228,238,248,0.46)',
    text: '#F8FAFC',
    muted: '#C8D8EA',
    handle: 'rgba(205,220,240,0.56)',
    scrim: '#040912',
    pillBg: 'rgba(8,15,28,0.88)',
    pillBorder: 'rgba(92,136,182,0.75)',
    cardBg: '#070E1A',
    accent: '#F5C445',
    strokeOutline: 'rgba(4,8,16,0.96)',
    light: false,
    satellite: true,
  },
};

export function getMapTheme(name?: string): MapThemePalette {
  if (name && name in MAP_THEMES) return MAP_THEMES[name as MapThemeName];
  return MAP_THEMES.satellite;
}

export function lonLatToMerc(lon: number, lat: number): [number, number] {
  const clamped = Math.max(-82, Math.min(82, lat));
  const mx = (lon + 180) / 360;
  const rad = (clamped * Math.PI) / 180;
  const my = 0.5 - Math.log(Math.tan(Math.PI / 4 + rad / 2)) / (2 * Math.PI);
  return [mx, my];
}

export function mercYToLat(my: number): number {
  const c = Math.max(1e-6, Math.min(1 - 1e-6, my));
  return (Math.atan(Math.sinh(Math.PI * (1 - 2 * c))) * 180) / Math.PI;
}

export function projectPoint(
  mx: number,
  my: number,
  cx: number,
  cy: number,
  scale: number,
): [number, number] {
  return [MAP_W / 2 + (mx - cx) * scale, MAP_H / 2 + (my - cy) * scale];
}

export function parseGeoJsonCountries(gj: {
  features: Array<{
    properties?: Record<string, string>;
    geometry?: {type: string; coordinates: number[][][][] | number[][][]};
  }>;
}): GeoCountry[] {
  const out: GeoCountry[] = [];
  for (const feat of gj.features ?? []) {
    const props = feat.properties ?? {};
    const code = (props.ADM0_A3 || props.ISO_A3 || '').toUpperCase();
    const name = props.NAME || props.ADMIN || '';
    const geom = feat.geometry;
    if (!geom) continue;
    const rawPolys =
      geom.type === 'Polygon'
        ? [geom.coordinates as number[][][]]
        : geom.type === 'MultiPolygon'
          ? (geom.coordinates as number[][][][])
          : [];
    const polys: GeoCountry['polys'] = [];
    for (const poly of rawPolys) {
      const outer = poly?.[0];
      if (!outer || outer.length < 3) continue;
      const ring: Array<[number, number]> = [];
      let x0 = Infinity;
      let y0 = Infinity;
      let x1 = -Infinity;
      let y1 = -Infinity;
      for (const pt of outer) {
        const [mx, my] = lonLatToMerc(pt[0], pt[1]);
        ring.push([mx, my]);
        if (mx < x0) x0 = mx;
        if (my < y0) y0 = my;
        if (mx > x1) x1 = mx;
        if (my > y1) y1 = my;
      }
      polys.push({ring, bbox: [x0, y0, x1, y1]});
    }
    if (polys.length > 0) out.push({code, name, polys});
  }
  return out;
}

export function drawMapBase(
  ctx: CanvasRenderingContext2D,
  countries: GeoCountry[],
  satImg: HTMLImageElement | null,
  lon: number,
  lat: number,
  zoom: number,
  th: MapThemePalette,
  highlights: Record<string, string>,
  colorResolver: (c: string) => string,
  t: number,
): {cx: number; cy: number; scale: number} {
  const [cx, cy] = lonLatToMerc(lon, lat);
  const scale = MAP_W * Math.max(1, zoom);
  const halfMx = MAP_W / 2 / scale + 0.015;
  const halfMy = MAP_H / 2 / scale + 0.015;
  const vx0 = cx - halfMx;
  const vx1 = cx + halfMx;
  const vy0 = cy - halfMy;
  const vy1 = cy + halfMy;

  const useSat = th.satellite && satImg !== null && satImg.naturalWidth > 0;
  if (useSat && satImg) {
    drawSatelliteMercatorStrips(ctx, satImg, cx, cy, scale);
    // Subtle high-zoom clarity grade & micro-contour contrast when zoomed past zoom=18
    ctx.save();
    ctx.fillStyle = zoom >= 18 ? 'rgba(4,12,24,0.18)' : 'rgba(4,12,24,0.12)';
    ctx.fillRect(0, 0, MAP_W, MAP_H);
    if (zoom >= 18) {
      ctx.globalCompositeOperation = 'overlay';
      ctx.fillStyle = 'rgba(255,255,255,0.06)';
      ctx.fillRect(0, 0, MAP_W, MAP_H);
    }
    ctx.restore();
  } else {
    const og = ctx.createRadialGradient(MAP_W / 2, MAP_H * 0.48, 80, MAP_W / 2, MAP_H / 2, 1180);
    og.addColorStop(0, th.ocean2);
    og.addColorStop(1, th.ocean1);
    ctx.fillStyle = og;
    ctx.fillRect(0, 0, MAP_W, MAP_H);
  }

  // Subtle lat/lon graticule grid
  ctx.save();
  ctx.strokeStyle = th.grid;
  ctx.lineWidth = 1.2;
  const stepDeg = zoom >= 20 ? 2 : zoom >= 8 ? 5 : zoom >= 3.5 ? 10 : 20;
  const lonStart = Math.floor((lon - 180 / zoom) / stepDeg) * stepDeg;
  const lonEnd = Math.ceil((lon + 180 / zoom) / stepDeg) * stepDeg;
  for (let lg = Math.max(-180, lonStart); lg <= Math.min(180, lonEnd); lg += stepDeg) {
    const [mx] = lonLatToMerc(lg, 0);
    const sx = MAP_W / 2 + (mx - cx) * scale;
    if (sx >= 0 && sx <= MAP_W) {
      ctx.beginPath();
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, MAP_H);
      ctx.stroke();
    }
  }
  for (let lt = -80; lt <= 80; lt += stepDeg) {
    const [, my] = lonLatToMerc(0, lt);
    const sy = MAP_H / 2 + (my - cy) * scale;
    if (sy >= 0 && sy <= MAP_H) {
      ctx.beginPath();
      ctx.moveTo(0, sy);
      ctx.lineTo(MAP_W, sy);
      ctx.stroke();
    }
  }
  ctx.restore();

  // Draw country polygons / crisp translucent satellite borders
  const hlItems: Array<{pts: Array<[number, number]>; col: string}> = [];
  ctx.save();
  for (const c of countries) {
    const hRaw = highlights[c.code] || highlights[c.name];
    for (const poly of c.polys) {
      const [x0, y0, x1, y1] = poly.bbox;
      if (x1 < vx0 || x0 > vx1 || y1 < vy0 || y0 > vy1) continue;
      const pts = poly.ring.map(([mx, my]) => projectPoint(mx, my, cx, cy, scale));
      if (hRaw) {
        hlItems.push({pts, col: colorResolver(hRaw)});
        continue;
      }
      ctx.beginPath();
      pts.forEach(([px, py], i) => (i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py)));
      ctx.closePath();
      if (!useSat) {
        ctx.fillStyle = th.land;
        ctx.fill();
      }
      ctx.strokeStyle = th.border;
      ctx.lineWidth = useSat ? 1.8 : 1.4;
      ctx.stroke();
    }
  }
  ctx.restore();

  // Animated glowing highlighted countries (terrain preserved on satellite!)
  if (hlItems.length > 0) {
    const pulse = 0.85 + 0.15 * Math.sin(t * 2.6);
    ctx.save();
    for (const item of hlItems) {
      ctx.beginPath();
      item.pts.forEach(([px, py], i) => (i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py)));
      ctx.closePath();
      ctx.shadowColor = item.col;
      ctx.shadowBlur = th.light ? 0 : 26 * pulse;
      ctx.fillStyle = hexToRgba(item.col, useSat ? 0.34 : th.light ? 0.48 : 0.56);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.strokeStyle = hexToRgba(item.col, 0.96);
      ctx.lineWidth = 3.2;
      ctx.stroke();
    }
    ctx.restore();
  }

  // Soft vignette + top/bottom gradient scrims for crisp transparent Arabic captions
  const vig = ctx.createRadialGradient(MAP_W / 2, MAP_H / 2, 420, MAP_W / 2, MAP_H / 2, 1180);
  vig.addColorStop(0, 'rgba(0,0,0,0)');
  vig.addColorStop(1, th.light ? 'rgba(60,48,30,0.18)' : 'rgba(2,6,14,0.42)');
  ctx.fillStyle = vig;
  ctx.fillRect(0, 0, MAP_W, MAP_H);

  const topS = ctx.createLinearGradient(0, 0, 0, 440);
  topS.addColorStop(0, hexToRgba(th.scrim, 0.88));
  topS.addColorStop(1, hexToRgba(th.scrim, 0));
  ctx.fillStyle = topS;
  ctx.fillRect(0, 0, MAP_W, 440);

  const botS = ctx.createLinearGradient(0, MAP_H - 540, 0, MAP_H);
  botS.addColorStop(0, hexToRgba(th.scrim, 0));
  botS.addColorStop(1, hexToRgba(th.scrim, 0.92));
  ctx.fillStyle = botS;
  ctx.fillRect(0, MAP_H - 540, MAP_W, 540);

  // Subtle atmospheric Earth-horizon cyan glow on satellite theme
  if (useSat) {
    const atm = ctx.createLinearGradient(0, 0, 0, 260);
    atm.addColorStop(0, 'rgba(56,189,248,0.16)');
    atm.addColorStop(1, 'rgba(56,189,248,0)');
    ctx.fillStyle = atm;
    ctx.fillRect(0, 0, MAP_W, 260);
    // Faint sweeping tactical radar ring
    const rPulse = ((t * 0.24) % 1);
    ctx.save();
    ctx.strokeStyle = `rgba(125,211,252,${(1 - rPulse) * 0.22})`;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(MAP_W / 2, MAP_H / 2, 120 + rPulse * 680, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }

  // Minimalist animated Compass Rose HUD (top-left clear of title & year pills)
  drawCompassRose(ctx, 88, 128, 36, t, th);

  // Sleek Inset World Mini-Map showing exact global location when zoomed into a strait/region!
  if (zoom >= 4.0) {
    drawInsetMiniMap(ctx, countries, satImg, lon, lat, zoom, t, th);
  }

  // Authentic documentary film grain texture
  drawFilmGrain(ctx, MAP_W, MAP_H, t, 0.024);

  return {cx, cy, scale};
}

function drawInsetMiniMap(
  ctx: CanvasRenderingContext2D,
  countries: GeoCountry[],
  satImg: HTMLImageElement | null,
  lon: number,
  lat: number,
  zoom: number,
  t: number,
  th: MapThemePalette,
): void {
  const mw = 176;
  const mh = 96;
  const mx0 = MAP_W - mw - 38;
  const my0 = 92;
  ctx.save();
  roundRectPath(ctx, mx0, my0, mw, mh, 14);
  ctx.fillStyle = th.pillBg;
  ctx.fill();
  ctx.save();
  roundRectPath(ctx, mx0, my0, mw, mh, 14);
  ctx.clip();

  if (th.satellite && satImg && satImg.naturalWidth > 0) {
    ctx.globalAlpha = 0.85;
    ctx.drawImage(satImg, mx0, my0, mw, mh);
    ctx.globalAlpha = 1;
  } else {
    ctx.fillStyle = th.ocean1;
    ctx.fillRect(mx0, my0, mw, mh);
    ctx.fillStyle = hexToRgba(th.land, 0.9);
    for (const c of countries) {
      for (const poly of c.polys) {
        if (poly.ring.length < 3) continue;
        ctx.beginPath();
        poly.ring.forEach(([rx, ry], idx) => {
          const px = mx0 + rx * mw;
          const py = my0 + ry * mh;
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.closePath();
        ctx.fill();
      }
    }
  }

  // Live red crosshair + viewport rectangle at active camera target
  const [txNorm, tyNorm] = lonLatToMerc(lon, lat);
  const px = mx0 + txNorm * mw;
  const py = my0 + (th.satellite ? ((90 - lat) / 180) * mh : tyNorm * mh);
  const boxW = Math.max(10, mw / zoom);
  const boxH = Math.max(14, (mh * 1.77) / zoom);
  const pulse = 0.7 + 0.3 * Math.sin(t * 5);

  ctx.strokeStyle = `rgba(238,77,77,${0.75 + 0.25 * pulse})`;
  ctx.lineWidth = 2;
  ctx.strokeRect(px - boxW / 2, py - boxH / 2, boxW, boxH);
  ctx.fillStyle = '#EE4D4D';
  ctx.beginPath();
  ctx.arc(px, py, 3.5 + pulse * 1.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  roundRectPath(ctx, mx0, my0, mw, mh, 14);
  ctx.strokeStyle = hexToRgba(th.accent, 0.72);
  ctx.lineWidth = 2.2;
  ctx.stroke();
  ctx.restore();
}

function drawCompassRose(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  r: number,
  t: number,
  th: MapThemePalette,
): void {
  ctx.save();
  ctx.translate(x, y);
  ctx.fillStyle = th.pillBg;
  ctx.strokeStyle = hexToRgba(th.accent, 0.65);
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.arc(0, 0, r + 6, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Subtle compass ticks
  ctx.strokeStyle = hexToRgba(th.muted, 0.55);
  ctx.lineWidth = 1.6;
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI) / 4;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * (r - 6), Math.sin(a) * (r - 6));
    ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
    ctx.stroke();
  }

  // Gently oscillating North needle
  ctx.rotate(Math.sin(t * 0.85) * 0.045);
  ctx.fillStyle = '#EE4D4D';
  ctx.beginPath();
  ctx.moveTo(0, -r + 6);
  ctx.lineTo(-6, 0);
  ctx.lineTo(6, 0);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = th.muted;
  ctx.beginPath();
  ctx.moveTo(0, r - 6);
  ctx.lineTo(-6, 0);
  ctx.lineTo(6, 0);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = th.text;
  ctx.beginPath();
  ctx.arc(0, 0, 3.5, 0, Math.PI * 2);
  ctx.fill();

  ctx.font = '900 13px Inter, sans-serif';
  ctx.fillStyle = th.accent;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('N', 0, -r - 15);
  ctx.restore();
}

let _satCacheCanvas: HTMLCanvasElement | null = null;
let _satCacheKey = '';

function drawSatelliteMercatorStrips(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  cx: number,
  cy: number,
  scale: number,
): void {
  // Fast GPU-accelerated horizontal strip resampling + frame-level canvas cache for static cameras!
  const cacheKey = `${cx.toFixed(6)}|${cy.toFixed(6)}|${scale.toFixed(2)}`;
  if (typeof document !== 'undefined') {
    if (_satCacheCanvas && _satCacheKey === cacheKey) {
      ctx.drawImage(_satCacheCanvas, 0, 0);
      return;
    }
    if (!_satCacheCanvas) {
      _satCacheCanvas = document.createElement('canvas');
      _satCacheCanvas.width = MAP_W;
      _satCacheCanvas.height = MAP_H;
    }
    const cctx = _satCacheCanvas.getContext('2d');
    if (cctx) {
      renderSatelliteStripsDirect(cctx, img, cx, cy, scale);
      _satCacheKey = cacheKey;
      ctx.drawImage(_satCacheCanvas, 0, 0);
      return;
    }
  }
  renderSatelliteStripsDirect(ctx, img, cx, cy, scale);
}

function renderSatelliteStripsDirect(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  cx: number,
  cy: number,
  scale: number,
): void {
  const sw = img.naturalWidth;
  const sh = img.naturalHeight;
  const stripH = 6; // px in screen space — visually indistinguishable & super fast

  const mxLeft = cx - MAP_W / 2 / scale;
  const spanMx = MAP_W / scale;
  const wrappedLeft = ((mxLeft % 1) + 1) % 1;
  const sx0 = wrappedLeft * sw;
  const srcWidth = spanMx * sw;

  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  for (let dy = 0; dy < MAP_H; dy += stripH) {
    const h = Math.min(stripH, MAP_H - dy);
    const my0 = cy + (dy - MAP_H / 2) / scale;
    const my1 = cy + (dy + h - MAP_H / 2) / scale;
    const lat0 = mercYToLat(my0);
    const lat1 = mercYToLat(my1);
    const sy0 = Math.max(0, Math.min(sh - 1, ((90 - lat0) / 180) * sh));
    const sy1 = Math.max(sy0 + 0.25, Math.min(sh, ((90 - lat1) / 180) * sh));
    const sHeight = sy1 - sy0;

    if (sx0 + srcWidth <= sw) {
      ctx.drawImage(img, sx0, sy0, srcWidth, sHeight, 0, dy, MAP_W, h + 0.6);
    } else {
      const part1 = sw - sx0;
      const frac1 = part1 / srcWidth;
      const w1 = MAP_W * frac1;
      ctx.drawImage(img, sx0, sy0, part1, sHeight, 0, dy, w1 + 0.6, h + 0.6);
      ctx.drawImage(img, 0, sy0, srcWidth - part1, sHeight, w1, dy, MAP_W - w1 + 0.6, h + 0.6);
    }
  }
  ctx.restore();
}
