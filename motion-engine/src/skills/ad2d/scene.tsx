import {makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {fontFamilyFor, hasArabic} from '../../theme';
import {clamp, drawSparkle, easeOutBack, easeSmooth, hexToRgba, lerp, roundRectPath, seededRand} from '../mony/motionHelpers';
import type {Ad2DSpec} from './types';

const AW = 1080;
const AH = 1920;

const MOTES = (() => {
  const rnd = seededRand(90210);
  return Array.from({length: 36}, () => ({
    x: rnd() * AW,
    y: rnd() * AH,
    r: 1.8 + rnd() * 4.2,
    vy: -14 - rnd() * 26,
    vx: (rnd() - 0.5) * 18,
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

function drawCover(ctx: CanvasRenderingContext2D, img: HTMLImageElement, zoom: number, panX: number, panY: number): void {
  const iw = img.naturalWidth || AW;
  const ih = img.naturalHeight || AH;
  const baseScale = Math.max(AW / iw, AH / ih) * zoom;
  const dw = iw * baseScale;
  const dh = ih * baseScale;
  const dx = (AW - dw) / 2 + panX;
  const dy = (AH - dh) / 2 + panY;
  ctx.drawImage(img, dx, dy, dw, dh);
}

class Ad2DCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: Ad2DSpec;
  private readonly imgs: Array<HTMLImageElement | null>;

  public constructor(getTime: () => number, spec: Ad2DSpec, imgs: Array<HTMLImageElement | null>) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.imgs = imgs;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const isAr = hasArabic(spec.title) || spec.scenes.some((s) => hasArabic(s.on_screen_text || s.voiceover));
    const fam = fontFamilyFor(spec.font, isAr);
    const accent = spec.accent || '#F4C430';
    const bg = spec.bg || '#101828';
    const totalScenesDur = spec.duration_seconds;

    const size = this.view().size();
    ctx.save();
    ctx.scale(size.x / AW, size.y / AH);
    ctx.translate(-AW / 2, -AH / 2);

    if (spec.endcard_duration > 0 && t >= totalScenesDur) {
      this.drawEndCard(ctx, t - totalScenesDur, t, accent, bg, fam);
      ctx.restore();
      return;
    }

    let idx = spec.scenes.findIndex((s) => t >= s.start && t < s.end);
    if (idx < 0) idx = spec.scenes.length - 1;
    const sc = spec.scenes[idx];
    const img = this.imgs[idx];
    const sd = Math.max(0.5, sc.end - sc.start);
    const u = clamp((t - sc.start) / sd, 0, 1);

    // Rich camera motion choreography per scene
    const z0 = idx % 2 === 0 ? 1.02 : 1.12;
    const z1 = idx % 2 === 0 ? 1.12 : 1.02;
    const zoom = lerp(z0, z1, easeSmooth(u));
    const panX = (idx % 2 === 0 ? 1 : -1) * lerp(-24, 24, u);
    const panY = lerp(12, -14, u);

    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, AW, AH);

    if (img) {
      drawCover(ctx, img, zoom, panX, panY);
      // Soft cross-dissolve fade from previous scene during first 0.45s
      if (idx > 0 && t - sc.start < 0.45 && this.imgs[idx - 1]) {
        ctx.save();
        ctx.globalAlpha = 1 - easeSmooth((t - sc.start) / 0.45);
        drawCover(ctx, this.imgs[idx - 1]!, 1.1, 0, 0);
        ctx.restore();
      }
    }

    // Golden light-leak sweep right at scene cut!
    if (t - sc.start < 0.55) {
      const lu = (t - sc.start) / 0.55;
      const sx = lerp(-360, AW + 360, lu);
      const lg = ctx.createLinearGradient(sx - 220, 0, sx + 220, 0);
      lg.addColorStop(0, 'rgba(255,220,120,0)');
      lg.addColorStop(0.5, hexToRgba(accent, (1 - lu) * 0.38));
      lg.addColorStop(1, 'rgba(255,220,120,0)');
      ctx.fillStyle = lg;
      ctx.fillRect(0, 0, AW, AH);
    }

    // Gentle top & bottom scrims ONLY (keeps hero artwork vibrant!)
    const topS = ctx.createLinearGradient(0, 0, 0, 380);
    topS.addColorStop(0, 'rgba(6,10,18,0.72)');
    topS.addColorStop(1, 'rgba(6,10,18,0)');
    ctx.fillStyle = topS;
    ctx.fillRect(0, 0, AW, 380);

    const botS = ctx.createLinearGradient(0, AH - 480, 0, AH);
    botS.addColorStop(0, 'rgba(6,10,18,0)');
    botS.addColorStop(1, 'rgba(6,10,18,0.82)');
    ctx.fillStyle = botS;
    ctx.fillRect(0, AH - 480, AW, 480);

    // Floating warm golden bokeh dust motes
    ctx.save();
    for (const m of MOTES) {
      const mx = ((m.x + m.vx * t) % AW + AW) % AW;
      const my = ((m.y + m.vy * t) % AH + AH) % AH;
      const tw = 0.25 + 0.75 * Math.pow(0.5 + 0.5 * Math.sin(t * 2.2 + m.phase), 2);
      const rg = ctx.createRadialGradient(mx, my, 0, mx, my, m.r * 3);
      rg.addColorStop(0, hexToRgba(accent, tw * 0.52));
      rg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = rg;
      ctx.beginPath();
      ctx.arc(mx, my, m.r * 3, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    const enter = easeOutBack(clamp((t - sc.start) / 0.45, 0, 1));
    const fade = easeSmooth((t - sc.start) / 0.35);

    // Minimalist corner framing brackets
    ctx.save();
    ctx.strokeStyle = hexToRgba(accent, 0.55);
    ctx.lineWidth = 4;
    const m = 42;
    const bl = 46;
    for (const [cx, cy, sx, sy] of [
      [m, m, 1, 1],
      [AW - m, m, -1, 1],
      [m, AH - m, 1, -1],
      [AW - m, AH - m, -1, -1],
    ]) {
      ctx.beginPath();
      ctx.moveTo(cx, cy + sy * bl);
      ctx.lineTo(cx, cy);
      ctx.lineTo(cx + sx * bl, cy);
      ctx.stroke();
    }
    ctx.restore();

    // Top badge pill
    const tag = sc.label_ar ? `مشهد ${sc.index + 1} · ${sc.label_ar}` : `مشهد ${sc.index + 1}`;
    ctx.save();
    ctx.globalAlpha = fade;
    ctx.font = `900 26px ${fam}`;
    ctx.direction = 'rtl';
    const pw = ctx.measureText(tag).width + 52;
    roundRectPath(ctx, AW / 2 - pw / 2, 118, pw, 52, 26);
    ctx.fillStyle = 'rgba(10,16,28,0.82)';
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2.6;
    ctx.stroke();
    ctx.fillStyle = accent;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(tag, AW / 2, 145);
    ctx.restore();

    // Transparent kinetic headline at top (auto-fit so it never overlaps badge pill!)
    if (sc.headline) {
      ctx.save();
      ctx.globalAlpha = fade;
      ctx.translate(0, (1 - enter) * -28);
      let hSize = 62;
      let lines: string[] = [sc.headline];
      while (hSize >= 38) {
        ctx.font = `900 ${hSize}px ${fam}`;
        lines = this.wrap(ctx, sc.headline, 920);
        if (lines.length <= 2) break;
        hSize -= 4;
      }
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineJoin = 'round';
      ctx.strokeStyle = 'rgba(6,10,18,0.96)';
      ctx.lineWidth = 12;
      const hStep = hSize * 1.32;
      lines.forEach((ln, i) => {
        ctx.strokeText(ln, AW / 2, 260 + i * hStep);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(ln, AW / 2, 260 + i * hStep);
      });
      ctx.restore();
    }

    // Transparent bottom word-by-word RTL karaoke caption (ZERO box background!)
    const caption = sc.on_screen_text || sc.voiceover || '';
    if (caption) {
      const capSize = 46;
      ctx.save();
      ctx.globalAlpha = fade;
      ctx.font = `900 ${capSize}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.textBaseline = 'middle';
      ctx.lineJoin = 'round';
      const lines = this.wrap(ctx, caption, 900);
      const allWords = lines.flatMap((ln) => ln.split(/\s+/).filter(Boolean));
      const prog = clamp((t - sc.start - 0.1) / Math.max(0.3, sd - 0.2), 0, 0.999);
      const activeIdx = allWords.length > 0 ? Math.floor(prog * allWords.length) : -1;
      const spW = ctx.measureText(' ').width;
      const baseY = AH - 260 - (lines.length - 1) * 32;
      let wordOffset = 0;
      lines.forEach((ln, li) => {
        const lWords = ln.split(/\s+/).filter(Boolean);
        const widths = lWords.map((w) => ctx.measureText(w).width);
        const totalW = widths.reduce((a, b) => a + b, 0) + spW * Math.max(0, lWords.length - 1);
        let cursor = isAr ? AW / 2 + totalW / 2 : AW / 2 - totalW / 2;
        const ly = baseY + li * 68;
        ctx.textAlign = isAr ? 'right' : 'left';
        lWords.forEach((w, wi) => {
          const isAct = wordOffset + wi === activeIdx;
          ctx.save();
          if (isAct) {
            const mid = isAr ? cursor - widths[wi] / 2 : cursor + widths[wi] / 2;
            ctx.translate(mid, ly - 5);
            ctx.scale(1.08, 1.08);
            ctx.translate(-mid, -ly);
          }
          ctx.strokeStyle = 'rgba(6,10,18,0.96)';
          ctx.lineWidth = 10;
          ctx.strokeText(w, cursor, ly);
          ctx.fillStyle = isAct ? accent : '#FFFFFF';
          ctx.fillText(w, cursor, ly);
          ctx.restore();
          cursor += isAr ? -(widths[wi] + spW) : widths[wi] + spW;
        });
        wordOffset += lWords.length;
      });
      ctx.restore();
    }

    // Sleek animated progress bar at bottom edge
    const fullProg = clamp(t / Math.max(0.1, totalScenesDur), 0, 1);
    ctx.fillStyle = 'rgba(255,255,255,0.22)';
    ctx.fillRect(0, AH - 10, AW, 10);
    ctx.fillStyle = accent;
    ctx.fillRect(0, AH - 10, AW * fullProg, 10);

    ctx.restore();
  }

  private drawEndCard(
    ctx: CanvasRenderingContext2D,
    ct: number,
    t: number,
    accent: string,
    bg: string,
    fam: string,
  ): void {
    const lastImg = [...this.imgs].reverse().find(Boolean);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, AW, AH);
    if (lastImg) {
      ctx.save();
      ctx.filter = 'blur(22px)';
      drawCover(ctx, lastImg, 1.15, 0, 0);
      ctx.restore();
      ctx.fillStyle = 'rgba(8,12,22,0.68)';
      ctx.fillRect(0, 0, AW, AH);
    }

    const u = easeOutBack(clamp(ct / 0.48, 0, 1));
    ctx.save();
    ctx.translate(AW / 2, AH / 2);
    ctx.scale(u, u);
    ctx.translate(-AW / 2, -AH / 2);

    const cw = 880;
    const ch = 760;
    roundRectPath(ctx, AW / 2 - cw / 2, AH / 2 - ch / 2, cw, ch, 44);
    ctx.fillStyle = 'rgba(14,20,34,0.92)';
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 4;
    ctx.stroke();

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const endTag = this.spec.end_tag || 'إعلان متحرك';
    ctx.direction = hasArabic(endTag) ? 'rtl' : 'ltr';
    ctx.font = `900 28px ${fam}`;
    ctx.fillStyle = accent;
    ctx.fillText(endTag, AW / 2, AH / 2 - 210);

    const endTitle = this.spec.product_name || this.spec.title || 'اسم علامتك';
    ctx.direction = hasArabic(endTitle) ? 'rtl' : 'ltr';
    ctx.font = `900 56px ${fam}`;
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText(endTitle, AW / 2, AH / 2 - 50);

    const pulse = 1 + 0.03 * Math.sin(t * 5);
    const ctaTxt = this.spec.cta || 'اطلب الآن';
    ctx.save();
    ctx.translate(AW / 2, AH / 2 + 120);
    ctx.scale(pulse, pulse);
    roundRectPath(ctx, -250, -48, 500, 96, 48);
    ctx.fillStyle = accent;
    ctx.fill();
    ctx.direction = hasArabic(ctaTxt) ? 'rtl' : 'ltr';
    ctx.font = `900 36px ${fam}`;
    ctx.fillStyle = '#0E121B';
    ctx.fillText(ctaTxt, 0, 2);
    ctx.restore();

    if (this.spec.contact || this.spec.handle) {
      const foot = this.spec.contact || this.spec.handle || '';
      ctx.direction = hasArabic(foot) ? 'rtl' : 'ltr';
      ctx.font = `900 26px ${fam}`;
      ctx.fillStyle = '#C8D4E6';
      ctx.fillText(foot, AW / 2, AH / 2 + 265);
    }
    drawSparkle(ctx, 250, 680, 20 + Math.sin(t * 5) * 5, '#FFE066', 0.9);
    drawSparkle(ctx, 830, 1220, 18 + Math.cos(t * 4) * 5, '#3CD8E6', 0.85);
    ctx.restore();
  }

  private wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number): string[] {
    const words = text.split(/\s+/).filter(Boolean);
    const out: string[] = [];
    let cur = '';
    for (const w of words) {
      const test = cur ? `${cur} ${w}` : w;
      if (ctx.measureText(test).width > maxW && cur) {
        out.push(cur);
        cur = w;
      } else cur = test;
    }
    if (cur) out.push(cur);
    return out;
  }
}

export default makeScene2D('ad2d-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    title: 'إعلان متحرك',
    duration_seconds: 6,
    endcard_duration: 1.6,
    scenes: [{index: 0, start: 0, end: 6, label_ar: 'الهوك', headline: 'قصة جديدة تبدأ هنا', on_screen_text: 'معاينة محرك الإعلانات المتحركة'}],
  } as Ad2DSpec)();

  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }

  const imgs: Array<HTMLImageElement | null> = [];
  for (const sc of rawSpec.scenes) {
    const im: HTMLImageElement | null = yield loadImage(sc.image_url ?? '');
    imgs.push(im);
  }

  const total = Math.max(0.5, rawSpec.duration_seconds + rawSpec.endcard_duration);
  const timeSig = createSignal(0);
  view.add(new Ad2DCanvasNode(timeSig, rawSpec, imgs));
  yield* timeSig(total, total, linear);
});
