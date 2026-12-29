import {makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {fontFamilyFor, hasArabic, parseTokens, stripTokens} from '../../theme';
import {clamp, drawAnamorphicFlare, drawFilmGrain, drawSparkle, easeOutBack, easeSmooth, hexToRgba, lerp, roundRectPath, seededRand} from '../mony/motionHelpers';
import type {AdStudioSpec} from './types';

const PARTICLES = (() => {
  const rnd = seededRand(424242);
  return Array.from({length: 34}, () => ({
    x: rnd(),
    y: rnd(),
    r: 2 + rnd() * 4.5,
    vy: 0.015 + rnd() * 0.028,
    phase: rnd() * Math.PI * 2,
  }));
})();

function loadImage(url: string): Promise<HTMLImageElement | null> {
  if (!url) return Promise.resolve(null);
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

class AdStudioCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: AdStudioSpec;
  private readonly img: HTMLImageElement | null;

  public constructor(getTime: () => number, spec: AdStudioSpec, img: HTMLImageElement | null) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.img = img;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const sz = this.view().size();
    const W = sz.x;
    const H = sz.y;
    const scale = Math.min(W, H) / 1080;
    const isAr = spec.lang === 'ar' || (spec.headline ?? []).some(hasArabic) || hasArabic(spec.subheadline);
    const fam = fontFamilyFor(spec.font, isAr);

    const bg1 = spec.bg || '#0C111D';
    const bg2 = spec.bg2 || '#17223B';
    const accent = spec.accent || '#F5C445';
    const accent2 = spec.accent2 || '#3CD8E6';
    const txtCol = spec.text || (spec.light ? '#1C1E26' : '#F8FAFC');
    const mutedCol = spec.muted || (spec.light ? '#5D564C' : '#B8C6DC');

    ctx.save();
    ctx.translate(-W / 2, -H / 2);

    // Rich animated studio backdrop
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, bg1);
    grad.addColorStop(1, bg2);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // Ambient breathing mesh glows
    const g1x = W * 0.22 + Math.sin(t * 0.7) * 50 * scale;
    const g1y = H * 0.26 + Math.cos(t * 0.5) * 40 * scale;
    const rg1 = ctx.createRadialGradient(g1x, g1y, 10, g1x, g1y, W * 0.65);
    rg1.addColorStop(0, hexToRgba(accent, spec.light ? 0.14 : 0.24));
    rg1.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rg1;
    ctx.fillRect(0, 0, W, H);

    const g2x = W * 0.8 + Math.cos(t * 0.6) * 45 * scale;
    const g2y = H * 0.72 + Math.sin(t * 0.55) * 35 * scale;
    const rg2 = ctx.createRadialGradient(g2x, g2y, 10, g2x, g2y, W * 0.6);
    rg2.addColorStop(0, hexToRgba(accent2, spec.light ? 0.1 : 0.18));
    rg2.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rg2;
    ctx.fillRect(0, 0, W, H);

    // Subtle luxury dot-matrix architectural backdrop grid
    ctx.save();
    ctx.fillStyle = hexToRgba(spec.light ? '#1C1E26' : '#FFFFFF', spec.light ? 0.045 : 0.055);
    const gStep = Math.max(42, Math.round(58 * scale));
    for (let gx = gStep / 2; gx < W; gx += gStep) {
      for (let gy = gStep / 2; gy < H; gy += gStep) {
        ctx.fillRect(gx, gy, Math.max(1.5, 2.2 * scale), Math.max(1.5, 2.2 * scale));
      }
    }
    ctx.restore();

    // Optional product hero image with smooth slow zoom
    const isSplit = spec.layout === 'split_promo' && W >= H * 0.9;
    const textCenterX = isSplit ? W * 0.74 : W / 2;
    const contentMaxW = isSplit ? W * 0.44 : W - 140 * scale;

    if (this.img && !isSplit) {
      const iw = this.img.naturalWidth || W;
      const ih = this.img.naturalHeight || H;
      const zoom = lerp(1.02, 1.1, easeSmooth(clamp(t / Math.max(1, spec.duration ?? 8), 0, 1)));
      const fit = Math.max(W / iw, H / ih) * zoom;
      ctx.save();
      ctx.globalAlpha = 0.86;
      ctx.drawImage(this.img, (W - iw * fit) / 2, (H - ih * fit) / 2, iw * fit, ih * fit);
      ctx.restore();
      const scrim = ctx.createLinearGradient(0, 0, 0, H);
      scrim.addColorStop(0, 'rgba(6,10,18,0.72)');
      scrim.addColorStop(0.5, 'rgba(6,10,18,0.28)');
      scrim.addColorStop(1, 'rgba(6,10,18,0.88)');
      ctx.fillStyle = scrim;
      ctx.fillRect(0, 0, W, H);
    } else if (this.img && isSplit) {
      const px = W * 0.06;
      const py = H * 0.14;
      const pw = W * 0.39;
      const ph = H * 0.72;
      const iw = this.img.naturalWidth || pw;
      const ih = this.img.naturalHeight || ph;
      const zoom = lerp(1.02, 1.08, easeSmooth(clamp(t / Math.max(1, spec.duration ?? 8), 0, 1)));
      const fit = Math.max(pw / iw, ph / ih) * zoom;
      ctx.save();
      roundRectPath(ctx, px, py, pw, ph, 28 * scale);
      ctx.clip();
      ctx.drawImage(this.img, px + (pw - iw * fit) / 2, py + (ph - ih * fit) / 2, iw * fit, ih * fit);
      ctx.restore();
      roundRectPath(ctx, px, py, pw, ph, 28 * scale);
      ctx.strokeStyle = hexToRgba(accent, 0.72);
      ctx.lineWidth = Math.max(2, 4 * scale);
      ctx.stroke();
    }

    // Subtle floating accent particles
    ctx.save();
    for (const p of PARTICLES) {
      const px = p.x * W;
      const py = (((p.y - p.vy * t) % 1) + 1) % 1 * H;
      const tw = 0.25 + 0.75 * Math.pow(0.5 + 0.5 * Math.sin(t * 2 + p.phase), 2);
      ctx.fillStyle = hexToRgba(accent, tw * 0.45);
      ctx.beginPath();
      ctx.arc(px, py, p.r * scale, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    // Animated corner gold framing brackets
    const m = 38 * scale;
    const bl = 48 * scale;
    const uFrame = easeSmooth(t / 0.5);
    ctx.save();
    ctx.globalAlpha = uFrame * 0.7;
    ctx.strokeStyle = accent;
    ctx.lineWidth = Math.max(2, 4 * scale);
    for (const [cx, cy, sx, sy] of [
      [m, m, 1, 1],
      [W - m, m, -1, 1],
      [m, H - m, 1, -1],
      [W - m, H - m, -1, -1],
    ]) {
      ctx.beginPath();
      ctx.moveTo(cx, cy + sy * bl);
      ctx.lineTo(cx, cy);
      ctx.lineTo(cx + sx * bl, cy);
      ctx.stroke();
    }
    ctx.restore();

    // Eyebrow pill popping in
    let y = H * 0.12;
    if (spec.eyebrow) {
      const ep = easeOutBack(clamp(t / 0.45, 0, 1));
      ctx.save();
      ctx.translate(textCenterX, y);
      ctx.scale(ep, ep);
      ctx.font = `900 ${Math.round(24 * scale)}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      const ew = ctx.measureText(spec.eyebrow).width + 54 * scale;
      roundRectPath(ctx, -ew / 2, -25 * scale, ew, 50 * scale, 25 * scale);
      ctx.fillStyle = spec.light ? 'rgba(255,252,245,0.92)' : 'rgba(12,18,32,0.88)';
      ctx.fill();
      ctx.strokeStyle = accent;
      ctx.lineWidth = 2.5 * scale;
      ctx.stroke();
      ctx.fillStyle = accent;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(spec.eyebrow, 0, 1);
      ctx.restore();
      y += 96 * scale;
    }

    // Headline lines sliding in cleanly with multi-color tokens!
    const hl = spec.headline ?? [];
    for (let i = 0; i < hl.length; i++) {
      const lu = easeOutBack(clamp((t - 0.18 - i * 0.14) / 0.48, 0, 1));
      const ln = hl[i];
      const fSize = Math.round((isSplit ? 54 : 68) * scale);
      ctx.save();
      ctx.globalAlpha = easeSmooth((t - 0.18 - i * 0.14) / 0.35);
      ctx.translate(0, (1 - lu) * 34 * scale);
      this.drawColoredLine(ctx, textCenterX, y, ln, fSize, fam, txtCol, Boolean(spec.light), scale);
      ctx.restore();
      y += fSize * 1.42;
    }

    // Subheadline
    if (spec.subheadline) {
      const su = easeSmooth((t - 0.45) / 0.4);
      ctx.save();
      ctx.globalAlpha = su;
      ctx.font = `700 ${Math.round(30 * scale)}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.fillStyle = mutedCol;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(spec.subheadline, textCenterX, y + 10 * scale);
      ctx.restore();
      y += 74 * scale;
    }

    // Staggered animated glassmorphic feature cards
    const feats = (spec.features ?? []).slice(0, 3);
    const cardW = Math.min(contentMaxW, 880 * scale);
    const cardH = 92 * scale;
    const gap = 22 * scale;
    const cols = [accent, accent2, '#3AC77B'];
    feats.forEach((ft, idx) => {
      const fu = easeOutBack(clamp((t - 0.65 - idx * 0.22) / 0.5, 0, 1));
      if (fu <= 0.01) return;
      const cy = y + 36 * scale + idx * (cardH + gap) + cardH / 2;
      const col = cols[idx % 3];
      ctx.save();
      ctx.globalAlpha = clamp((t - 0.65 - idx * 0.22) / 0.35, 0, 1);
      ctx.translate((1 - fu) * (isAr ? -80 : 80) * scale, 0);
      roundRectPath(ctx, textCenterX - cardW / 2, cy - cardH / 2, cardW, cardH, 24 * scale);
      ctx.fillStyle = spec.light ? 'rgba(255,252,245,0.92)' : 'rgba(18,26,44,0.88)';
      ctx.fill();
      ctx.strokeStyle = col;
      ctx.lineWidth = 2.6 * scale;
      ctx.stroke();

      // Top specular rim
      ctx.strokeStyle = 'rgba(255,255,255,0.28)';
      ctx.lineWidth = 2 * scale;
      ctx.beginPath();
      ctx.moveTo(textCenterX - cardW / 2 + 30 * scale, cy - cardH / 2 + 2 * scale);
      ctx.lineTo(textCenterX + cardW / 2 - 30 * scale, cy - cardH / 2 + 2 * scale);
      ctx.stroke();

      const dotX = isAr ? textCenterX + cardW / 2 - 48 * scale : textCenterX - cardW / 2 + 48 * scale;
      ctx.fillStyle = hexToRgba(col, 0.25);
      ctx.beginPath();
      ctx.arc(dotX, cy, 22 * scale, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.arc(dotX, cy, 11 * scale, 0, Math.PI * 2);
      ctx.fill();

      ctx.font = `900 ${Math.round(28 * scale)}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.textAlign = isAr ? 'right' : 'left';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = txtCol;
      ctx.fillText(ft, isAr ? dotX - 38 * scale : dotX + 38 * scale, cy + 1);
      ctx.restore();
    });

    // Dedicated animated flash_sale urgency bar + crossed-out old price vs giant popping new price!
    if (spec.layout === 'flash_sale' || spec.price || spec.old_price) {
      const py = H - 340 * scale;
      const dur = Math.max(1, spec.duration ?? 6);
      if (spec.layout === 'flash_sale') {
        const rem = clamp(1 - t / dur, 0, 1);
        const bw = Math.min(contentMaxW, 640 * scale);
        const bh = 20 * scale;
        ctx.save();
        roundRectPath(ctx, textCenterX - bw / 2, py - 92 * scale, bw, bh, bh / 2);
        ctx.fillStyle = 'rgba(255,255,255,0.18)';
        ctx.fill();
        roundRectPath(ctx, textCenterX - bw / 2, py - 92 * scale, Math.max(bh, bw * rem), bh, bh / 2);
        ctx.fillStyle = '#EE4D4D';
        ctx.fill();
        ctx.font = `900 ${Math.round(24 * scale)}px ${fam}`;
        ctx.direction = isAr ? 'rtl' : 'ltr';
        ctx.fillStyle = '#FFE066';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(isAr ? 'عرض محدود — ينتهي قريباً!' : 'LIMITED FLASH OFFER!', textCenterX, py - 122 * scale);
        ctx.restore();
      }
      if (spec.old_price || spec.price) {
        const pp = easeOutBack(clamp((t - 0.85) / 0.45, 0, 1));
        ctx.save();
        ctx.translate(textCenterX, py);
        ctx.scale(pp, pp);
        ctx.direction = isAr ? 'rtl' : 'ltr';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        if (spec.old_price) {
          ctx.font = `700 ${Math.round(36 * scale)}px ${fam}`;
          const oldW = ctx.measureText(spec.old_price).width;
          ctx.fillStyle = 'rgba(255,255,255,0.58)';
          ctx.fillText(spec.old_price, isAr ? 130 * scale : -130 * scale, 0);
          ctx.strokeStyle = '#EE4D4D';
          ctx.lineWidth = 4 * scale;
          ctx.beginPath();
          const ox = isAr ? 130 * scale : -130 * scale;
          ctx.moveTo(ox - oldW / 2 - 8, 6 * scale);
          ctx.lineTo(ox + oldW / 2 + 8, -6 * scale);
          ctx.stroke();
        }
        if (spec.price) {
          const px = spec.old_price ? (isAr ? -95 * scale : 95 * scale) : 0;
          drawAnamorphicFlare(ctx, px, 0, 360 * scale, accent, 0.52);
          ctx.font = `900 ${Math.round(64 * scale)}px ${fam}`;
          ctx.direction = isAr ? 'rtl' : 'ltr';
          ctx.shadowColor = hexToRgba(accent, 0.55);
          ctx.shadowBlur = 22 * scale;
          ctx.fillStyle = accent;
          ctx.fillText(spec.price, px, 0);
        }
        ctx.restore();
      }
    }

    // Editorial RTL split_promo decorative divider accent
    if (isSplit) {
      ctx.save();
      ctx.strokeStyle = hexToRgba(accent, 0.42);
      ctx.lineWidth = 3 * scale;
      ctx.beginPath();
      ctx.moveTo(W * 0.485, H * 0.14);
      ctx.lineTo(W * 0.485, H * 0.86);
      ctx.stroke();
      ctx.restore();
    }

    // Floating spinning offer badge
    if (spec.badge) {
      const bu = easeOutBack(clamp((t - 0.55) / 0.5, 0, 1));
      const bx = 148 * scale;
      const by = H * 0.22;
      ctx.save();
      ctx.translate(bx, by);
      ctx.scale(bu, bu);
      ctx.rotate(Math.sin(t * 2.5) * 0.08);
      ctx.fillStyle = '#EE4D4D';
      ctx.beginPath();
      ctx.arc(0, 0, 68 * scale, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = accent;
      ctx.lineWidth = 4 * scale;
      ctx.stroke();
      ctx.font = `900 ${Math.round(28 * scale)}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.fillStyle = '#FFFFFF';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(spec.badge, 0, 1);
      ctx.restore();
    }

    // Pulsing CTA button with moving light sheen sweep!
    if (spec.cta) {
      const cu = easeOutBack(clamp((t - 1.15) / 0.5, 0, 1));
      const cy = H - 180 * scale;
      const bw = Math.min(contentMaxW, 490 * scale);
      const bh = 88 * scale;
      const pulse = 1 + 0.028 * Math.sin(t * 4.8);
      ctx.save();
      ctx.translate(textCenterX, cy);
      ctx.scale(cu * pulse, cu * pulse);
      ctx.shadowColor = hexToRgba(accent, 0.48);
      ctx.shadowBlur = 28 * scale;
      roundRectPath(ctx, -bw / 2, -bh / 2, bw, bh, bh / 2);
      ctx.fillStyle = accent;
      ctx.fill();
      ctx.shadowBlur = 0;

      // Diagonal light sheen sweep across CTA pill
      ctx.save();
      roundRectPath(ctx, -bw / 2, -bh / 2, bw, bh, bh / 2);
      ctx.clip();
      const sx = (((t * 0.7) % 1.4) - 0.2) * bw - bw / 2;
      const sg = ctx.createLinearGradient(sx - 60, 0, sx + 60, 0);
      sg.addColorStop(0, 'rgba(255,255,255,0)');
      sg.addColorStop(0.5, 'rgba(255,255,255,0.45)');
      sg.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = sg;
      ctx.fillRect(-bw / 2, -bh / 2, bw, bh);
      ctx.restore();

      ctx.font = `900 ${Math.round(34 * scale)}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.fillStyle = '#0D111A';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(spec.cta, 0, 2);
      ctx.restore();
      drawSparkle(ctx, textCenterX + bw / 2 - 18 * scale, cy - bh / 2, 18 * scale * (0.6 + 0.4 * Math.sin(t * 6)), '#FFFFFF', 0.9);
    }

    // Contact / brand footer
    const footer = [spec.brand_name, spec.contact].filter(Boolean).join(' • ');
    if (footer) {
      ctx.save();
      ctx.font = `700 ${Math.round(22 * scale)}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.fillStyle = mutedCol;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(footer, textCenterX, H - 72 * scale);
      ctx.restore();
    }

    // Subtle cinema grain overlay finishing pass
    drawFilmGrain(ctx, W, H, t, spec.light ? 0.016 : 0.024);

    ctx.restore();
  }

  private drawColoredLine(
    ctx: CanvasRenderingContext2D,
    centerX: number,
    y: number,
    line: string,
    size: number,
    fam: string,
    defaultCol: string,
    light: boolean,
    scale: number,
  ): void {
    const rtl = hasArabic(line);
    ctx.font = `900 ${size}px ${fam}`;
    ctx.textBaseline = 'middle';
    ctx.direction = rtl ? 'rtl' : 'ltr';
    const segs = parseTokens(line, defaultCol, light);
    const widths = segs.map((s) => ctx.measureText(s.text).width);
    const totalW = widths.reduce((a, b) => a + b, 0);
    let cursor = rtl ? centerX + totalW / 2 : centerX - totalW / 2;
    ctx.textAlign = rtl ? 'right' : 'left';
    segs.forEach((s, i) => {
      ctx.strokeStyle = light ? 'rgba(255,252,245,0.85)' : 'rgba(6,10,18,0.85)';
      ctx.lineWidth = Math.max(2, 6 * scale);
      ctx.strokeText(stripTokens(s.text), cursor, y);
      ctx.fillStyle = s.color;
      ctx.fillText(s.text, cursor, y);
      cursor += rtl ? -widths[i] : widths[i];
    });
  }
}

export default makeScene2D('ad-studio-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    lang: 'ar',
    headline: ['حوّل فكرتك إلى', '^منتج رقمي^ احترافي'],
    features: ['سرعة عالية', 'جودة عالمية', 'دعم متواصل'],
    cta: 'اطلب الآن',
    duration: 6,
  } as AdStudioSpec)();

  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }
  const img: HTMLImageElement | null = yield loadImage(rawSpec.image_url ?? '');
  const dur = Math.max(1, rawSpec.duration ?? 6);
  const timeSig = createSignal(0);
  view.add(new AdStudioCanvasNode(timeSig, rawSpec, img));
  yield* timeSig(dur, dur, linear);
});
