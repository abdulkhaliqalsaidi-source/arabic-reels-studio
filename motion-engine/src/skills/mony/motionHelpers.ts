export function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function easeSmooth(u: number): number {
  const x = clamp(u, 0, 1);
  return x * x * (3 - 2 * x);
}

export function easeOutCubic(u: number): number {
  const x = clamp(u, 0, 1);
  return 1 - Math.pow(1 - x, 3);
}

export function easeOutBack(u: number): number {
  const x = clamp(u, 0, 1);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
}

export function seededRand(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

export function roundRectPath(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

export function hexToRgba(hexOrRgb: string, alpha: number): string {
  if (hexOrRgb.startsWith('rgba(') || hexOrRgb.startsWith('rgb(')) {
    const nums = hexOrRgb.match(/[\d.]+/g);
    if (nums && nums.length >= 3) {
      return `rgba(${nums[0]},${nums[1]},${nums[2]},${clamp(alpha, 0, 1)})`;
    }
  }
  const h = hexOrRgb.replace('#', '');
  if (h.length === 3) {
    const r = parseInt(h[0] + h[0], 16);
    const g = parseInt(h[1] + h[1], 16);
    const b = parseInt(h[2] + h[2], 16);
    return `rgba(${r},${g},${b},${clamp(alpha, 0, 1)})`;
  }
  if (h.length >= 6) {
    const r = parseInt(h.slice(0, 2), 16);
    const g = parseInt(h.slice(2, 4), 16);
    const b = parseInt(h.slice(4, 6), 16);
    return `rgba(${r},${g},${b},${clamp(alpha, 0, 1)})`;
  }
  return hexOrRgb;
}

export function drawSparkle(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  size: number,
  color: string,
  alpha = 1,
): void {
  if (alpha <= 0.01 || size <= 0.5) return;
  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 1);
  ctx.fillStyle = color;
  ctx.beginPath();
  for (let i = 0; i < 8; i++) {
    const ang = (i * Math.PI) / 4;
    const rad = i % 2 === 0 ? size : size * 0.28;
    const px = x + Math.cos(ang) * rad;
    const py = y + Math.sin(ang) * rad;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

// ------------------------------------------------------------------ Cinema texture & lighting helpers

let _grainTile: HTMLCanvasElement | null = null;

function getGrainTile(): HTMLCanvasElement | null {
  if (typeof document === 'undefined') return null;
  if (_grainTile) return _grainTile;
  const sz = 192;
  const cv = document.createElement('canvas');
  cv.width = sz;
  cv.height = sz;
  const c = cv.getContext('2d');
  if (!c) return null;
  const img = c.createImageData(sz, sz);
  const rnd = seededRand(88776655);
  for (let i = 0; i < img.data.length; i += 4) {
    const v = Math.floor(rnd() * 255);
    img.data[i] = v;
    img.data[i + 1] = v;
    img.data[i + 2] = v;
    img.data[i + 3] = 255;
  }
  c.putImageData(img, 0, 0);
  _grainTile = cv;
  return cv;
}

/**
 * Draw subtle animated cinema film grain using a cached offscreen noise tile.
 * Gives flat gradients organic filmic texture at near-zero CPU/GPU cost.
 */
export function drawFilmGrain(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  t: number,
  alpha = 0.028,
): void {
  const tile = getGrainTile();
  if (!tile || alpha <= 0.002) return;
  const ox = Math.floor((t * 173) % tile.width);
  const oy = Math.floor((t * 251) % tile.height);
  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 0.2);
  ctx.globalCompositeOperation = 'overlay';
  const pat = ctx.createPattern(tile, 'repeat');
  if (pat) {
    ctx.translate(-ox, -oy);
    ctx.fillStyle = pat;
    ctx.fillRect(ox, oy, w, h);
  }
  ctx.restore();
}

/**
 * Soft volumetric light shaft / god-ray cone with atmospheric fade.
 */
export function drawVolumetricShaft(
  ctx: CanvasRenderingContext2D,
  ax: number,
  ay: number,
  topHalf: number,
  botHalf: number,
  length: number,
  color: string,
  alpha = 0.14,
  tiltX = 0,
): void {
  if (alpha <= 0.005) return;
  ctx.save();
  const by = ay + length;
  const g = ctx.createLinearGradient(ax, ay, ax + tiltX, by);
  g.addColorStop(0, hexToRgba(color, alpha));
  g.addColorStop(0.55, hexToRgba(color, alpha * 0.42));
  g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(ax - topHalf, ay);
  ctx.lineTo(ax + topHalf, ay);
  ctx.lineTo(ax + tiltX + botHalf, by);
  ctx.lineTo(ax + tiltX - botHalf, by);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

/**
 * Sleek horizontal anamorphic lens flare streak for hero reveals, badges, and price pops.
 */
export function drawAnamorphicFlare(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  color: string,
  alpha = 0.55,
): void {
  if (alpha <= 0.01 || width <= 4) return;
  ctx.save();
  ctx.globalCompositeOperation = 'screen';
  const hg = ctx.createLinearGradient(x - width / 2, y, x + width / 2, y);
  hg.addColorStop(0, 'rgba(0,0,0,0)');
  hg.addColorStop(0.45, hexToRgba(color, alpha * 0.65));
  hg.addColorStop(0.5, `rgba(255,255,255,${clamp(alpha, 0, 1)})`);
  hg.addColorStop(0.55, hexToRgba(color, alpha * 0.65));
  hg.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = hg;
  ctx.fillRect(x - width / 2, y - 3.5, width, 7);

  const core = ctx.createRadialGradient(x, y, 2, x, y, width * 0.16);
  core.addColorStop(0, `rgba(255,255,255,${clamp(alpha * 0.85, 0, 1)})`);
  core.addColorStop(0.4, hexToRgba(color, alpha * 0.35));
  core.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = core;
  ctx.beginPath();
  ctx.arc(x, y, width * 0.16, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

/**
 * Dynamic radial comic/action speed lines for punchlines, shock reveals, and impacts.
 */
export function drawSpeedLines(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  outerR: number,
  color: string,
  alpha: number,
  t: number,
): void {
  if (alpha <= 0.01) return;
  ctx.save();
  ctx.strokeStyle = hexToRgba(color, clamp(alpha, 0, 0.8));
  ctx.lineCap = 'round';
  const n = 28;
  for (let i = 0; i < n; i++) {
    const jitter = Math.sin(t * 24 + i * 3.1) * 0.03;
    const ang = (i / n) * Math.PI * 2 + jitter;
    const r0 = outerR * (0.46 + 0.14 * ((i * 7) % 3) / 2);
    const r1 = outerR * 1.15;
    ctx.lineWidth = 3 + (i % 3) * 2.5;
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(ang) * r0, cy + Math.sin(ang) * r0);
    ctx.lineTo(cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1);
    ctx.stroke();
  }
  ctx.restore();
}

export interface WordTimingEntry {
  word: string;
  start: number;
  end: number;
}

/**
 * Resolve active karaoke word index using real provider/acoustic word timings when available,
 * gracefully falling back to proportional timing when unvoiced.
 */
export function resolveActiveWordIndex(
  lt: number,
  wordCount: number,
  speechDur: number,
  wordTimings?: WordTimingEntry[] | null,
  leadDelay = 0.1,
): number {
  if (wordCount <= 0) return -1;
  if (wordTimings && wordTimings.length > 0) {
    const tRel = Math.max(0, lt - leadDelay);
    let active = 0;
    for (let i = 0; i < wordTimings.length; i++) {
      const wt = wordTimings[i];
      if (tRel >= wt.start) {
        active = i;
        if (tRel <= wt.end) break;
      } else {
        break;
      }
    }
    return clamp(active, 0, wordCount - 1);
  }
  const prog = clamp((lt - leadDelay) / Math.max(0.2, speechDur), 0, 0.999);
  return Math.floor(prog * wordCount);
}
