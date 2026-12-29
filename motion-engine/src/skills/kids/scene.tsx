import {makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {clamp, drawSparkle, drawVolumetricShaft, easeOutBack, easeSmooth, roundRectPath} from '../mony/motionHelpers';
import type {KidsSceneChar, KidsStorySpec} from './types';

const CHAR_IDS = ['arnoub', 'boma', 'salma', 'karim', 'mishmish', 'jaddo'] as const;

function loadImage(url: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

class KidsCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: KidsStorySpec;
  private readonly sprites: Record<string, HTMLImageElement | null>;

  public constructor(getTime: () => number, spec: KidsStorySpec, sprites: Record<string, HTMLImageElement | null>) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.sprites = sprites;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const sz = this.view().size();
    const W = sz.x;
    const H = sz.y;
    const fps = spec.fps || 30;
    const frame = t * fps;
    const storyEndFrames = Math.max(1, spec.totalFrames - (spec.closingFrames || 90));
    const vertical = H > W;
    const scale = Math.min(W, H) / 1080;

    ctx.save();
    ctx.translate(-W / 2, -H / 2);

    if (frame >= storyEndFrames) {
      const closeElapsed = Math.max(0, (frame - storyEndFrames) / fps);
      this.drawClosingCard(ctx, W, H, t, closeElapsed, scale);
      ctx.restore();
      return;
    }

    const sc =
      spec.scenes.find((s) => frame >= s.startFrame && frame < s.startFrame + (s.frames ?? s.durationFrames ?? 120)) ??
      spec.scenes[spec.scenes.length - 1];
    const scDurFrames = sc.frames ?? sc.durationFrames ?? 120;
    const lf = Math.max(0, frame - sc.startFrame);
    const lt = lf / fps;
    const env = `${sc.bg ?? sc.environment ?? 'meadow'} ${sc.time ?? ''}`.toLowerCase();

    this.drawEnvironment(ctx, W, H, env, t, vertical, scale);
    this.drawWeatherAndFx(ctx, W, H, sc.weather, sc.fx, t, scale);

    // Draw characters with bouncy storybook squash/stretch + mouthFrames lip-sync pulse!
    const rawChars = sc.cast ?? sc.characters ?? [];
    const chars: KidsSceneChar[] = rawChars.map((c, idx) => {
      if (typeof c === 'string') {
        const xNorm = rawChars.length === 1 ? 0.5 : 0.28 + (idx / Math.max(1, rawChars.length - 1)) * 0.44;
        return {id: c, x: xNorm};
      }
      return c;
    });

    const mfIdx = clamp(Math.floor(lf), 0, Math.max(0, (sc.mouthFrames?.length ?? 1) - 1));
    const mouthOpen = sc.mouthFrames?.[mfIdx]?.o ?? 0;

    const defaultFloorY = vertical ? H * 0.72 : H * 0.80;
    chars.forEach((ch, idx) => {
      const sprite = this.sprites[ch.id];
      if (!sprite) return;
      const isSpeaking = sc.speaker === ch.id;
      const talkAmp = isSpeaking ? (sc.mouthFrames?.length ? mouthOpen : 0.5 + 0.5 * Math.sin(t * 12)) : 0;
      const xNorm = vertical ? (ch.vertical_x ?? ch.x) : ch.x;
      const yNorm = vertical ? (ch.vertical_y ?? ch.y) : ch.y;
      const cx = (xNorm ?? (chars.length === 1 ? 0.5 : 0.3 + idx * 0.4)) * W;
      const charY = yNorm !== undefined ? yNorm * H : defaultFloorY;
      const hop = isSpeaking ? Math.abs(Math.sin(t * 7.5)) * (12 + talkAmp * 18) * scale : Math.sin(t * 2.2 + idx * 1.4) * 6 * scale;
      const sx = isSpeaking ? 1 + 0.05 * talkAmp : 1;
      const sy = isSpeaking ? 1 - 0.04 * talkAmp : 1;
      const cScale = ch.scale ?? 1.0;
      const drawH = (vertical ? 360 : 380) * scale * cScale;
      const drawW = drawH * ((sprite.naturalWidth || 200) / Math.max(1, sprite.naturalHeight || 200));
      const facing = ch.flip ? -1 : ch.facing === -1 ? -1 : 1;

      // Grounded soft contact shadow (only for grounded characters, not flying birds in sky!)
      ctx.save();
      if ((yNorm ?? 0.72) >= 0.58) {
        ctx.fillStyle = 'rgba(20,40,20,0.25)';
        ctx.beginPath();
        ctx.ellipse(cx, charY + 8 * scale, drawW * 0.34, 16 * scale, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      // Gentle halo behind active speaker
      if (isSpeaking) {
        const g = ctx.createRadialGradient(cx, charY - drawH * 0.45, 10, cx, charY - drawH * 0.45, drawH * 0.65);
        g.addColorStop(0, 'rgba(255,230,110,0.36)');
        g.addColorStop(1, 'rgba(255,230,110,0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(cx, charY - drawH * 0.45, drawH * 0.65, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.translate(cx, charY - hop);
      ctx.scale(facing * sx, sy);
      ctx.drawImage(sprite, -drawW / 2, -drawH, drawW, drawH);
      ctx.restore();
    });

    // Top storybook title pill
    ctx.save();
    ctx.font = `900 ${Math.round(28 * scale)}px Cairo, sans-serif`;
    ctx.direction = 'rtl';
    const tw = ctx.measureText(spec.title).width + 54 * scale;
    const tx = vertical ? W / 2 : W - tw / 2 - 44 * scale;
    const ty = 64 * scale;
    roundRectPath(ctx, tx - tw / 2, ty - 26 * scale, tw, 52 * scale, 26 * scale);
    ctx.fillStyle = 'rgba(255,250,235,0.92)';
    ctx.fill();
    ctx.strokeStyle = '#F59E0B';
    ctx.lineWidth = 3 * scale;
    ctx.stroke();
    ctx.fillStyle = '#452C14';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(spec.title, tx, ty + 2);
    ctx.restore();

    // Transparent Arabic RTL karaoke subtitle (ZERO box background!)
    const caption = sc.text || sc.dialogue || sc.narration || '';
    const spName = sc.speakerName || (sc.speaker && spec.characters?.[sc.speaker]?.name_ar) || '';
    if (caption) {
      const words = caption.split(/\s+/).filter(Boolean);
      const sd = Math.max(0.5, scDurFrames / fps);
      const activeIdx = Math.floor(clamp((lt - 0.1) / Math.max(0.3, sd - 0.2), 0, 0.999) * words.length);
      const fSize = Math.round((vertical ? 46 : 42) * scale);
      const cy = vertical ? H * 0.84 : H * 0.89;

      // Compute wrapped lines first so speaker pill always clears multi-line text!
      ctx.save();
      ctx.font = `900 ${fSize}px Cairo, sans-serif`;
      ctx.direction = 'rtl';
      const lines: string[] = [];
      let curLn = '';
      for (const w of words) {
        const test = curLn ? `${curLn} ${w}` : w;
        if (ctx.measureText(test.replace(/\*/g, '')).width > W * 0.88 && curLn) {
          lines.push(curLn);
          curLn = w;
        } else curLn = test;
      }
      if (curLn) lines.push(curLn);
      const lineStep = fSize * 1.38;
      ctx.restore();

      if (spName) {
        const pillY = cy - ((lines.length - 1) * lineStep) / 2 - fSize * 1.45 - 12 * scale;
        ctx.save();
        ctx.font = `900 ${Math.round(24 * scale)}px Cairo, sans-serif`;
        ctx.direction = 'rtl';
        const sw = ctx.measureText(spName).width + 44 * scale;
        roundRectPath(ctx, W / 2 - sw / 2, pillY, sw, 42 * scale, 21 * scale);
        ctx.fillStyle = '#F59E0B';
        ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(spName, W / 2, pillY + 21 * scale);
        ctx.restore();
      }

      ctx.save();
      ctx.font = `900 ${fSize}px Cairo, sans-serif`;
      ctx.direction = 'rtl';
      ctx.textBaseline = 'middle';
      ctx.lineJoin = 'round';
      const spW = ctx.measureText(' ').width;
      let wc = 0;
      lines.forEach((ln, li) => {
        const lWords = ln.split(/\s+/).filter(Boolean);
        const widths = lWords.map((w) => ctx.measureText(w.replace(/\*/g, '')).width);
        const totalW = widths.reduce((a, b) => a + b, 0) + spW * Math.max(0, lWords.length - 1);
        let cursor = W / 2 + totalW / 2;
        const ly = cy + (li - (lines.length - 1) / 2) * lineStep;
        ctx.textAlign = 'right';
        lWords.forEach((w, i) => {
          const isAct = wc + i === activeIdx;
          const isStar = w.includes('*');
          const cleanW = w.replace(/\*/g, '');
          ctx.strokeStyle = 'rgba(20,16,12,0.92)';
          ctx.lineWidth = Math.max(5, 10 * scale);
          ctx.strokeText(cleanW, cursor, ly);
          ctx.fillStyle = isAct ? '#FFD54F' : isStar ? '#FDE68A' : '#FFFFFF';
          ctx.fillText(cleanW, cursor, ly);
          cursor -= widths[i] + spW;
        });
        wc += lWords.length;
      });
      ctx.restore();
    }

    // Soft crossfade at start of scene
    if (lt < 0.35) {
      ctx.fillStyle = `rgba(255,250,235,${(1 - easeSmooth(lt / 0.35)) * 0.4})`;
      ctx.fillRect(0, 0, W, H);
    }

    ctx.restore();
  }

  private drawEnvironment(
    ctx: CanvasRenderingContext2D,
    W: number,
    H: number,
    env: string,
    t: number,
    vertical: boolean,
    scale: number,
  ): void {
    const isBeach = env.includes('beach') || env.includes('sea');
    const isNight = env.includes('night');

    const sky = ctx.createLinearGradient(0, 0, 0, H * 0.72);
    if (isNight) {
      sky.addColorStop(0, '#132247');
      sky.addColorStop(1, '#314F85');
    } else if (isBeach) {
      sky.addColorStop(0, '#4CC3F7');
      sky.addColorStop(1, '#D3F4FF');
    } else {
      sky.addColorStop(0, '#6BC5F8');
      sky.addColorStop(1, '#DFF5FF');
    }
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, H);

    // Subtle twinkling stars in night storybook scenes
    if (isNight) {
      ctx.save();
      for (let i = 0; i < 28; i++) {
        const sx = ((i * 157 + 40) % W);
        const sy = 40 * scale + ((i * 113) % (H * 0.45));
        const tw = 0.25 + 0.75 * Math.pow(0.5 + 0.5 * Math.sin(t * 2.6 + i * 1.7), 2);
        ctx.fillStyle = `rgba(255,248,210,${tw})`;
        ctx.beginPath();
        ctx.arc(sx, sy, (2 + (i % 3)) * scale, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    // Sun clear of top-right title badge on 16:9!
    const sunX = vertical ? W * 0.22 : W * 0.14;
    const sunY = H * 0.16;
    const sunR = 78 * scale;
    const sg = ctx.createRadialGradient(sunX, sunY, sunR * 0.3, sunX, sunY, sunR * 2.5);
    sg.addColorStop(0, isNight ? '#FFF7D6' : '#FFF199');
    sg.addColorStop(0.5, isNight ? 'rgba(255,240,180,0.22)' : 'rgba(255,220,90,0.34)');
    sg.addColorStop(1, 'rgba(255,220,90,0)');
    ctx.fillStyle = sg;
    ctx.beginPath();
    ctx.arc(sunX, sunY, sunR * 2.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = isNight ? '#FFF8DD' : '#FFE047';
    ctx.beginPath();
    ctx.arc(sunX, sunY, sunR, 0, Math.PI * 2);
    ctx.fill();

    // Soft volumetric sunbeams radiating downward in daytime scenes
    if (!isNight) {
      drawVolumetricShaft(ctx, sunX, sunY + sunR * 0.4, 34, 210, H * 0.72, '#FFF3B0', 0.12, 180);
      drawVolumetricShaft(ctx, sunX, sunY + sunR * 0.4, 22, 140, H * 0.62, '#FFE066', 0.08, -70);
    }

    // Fluffy drifting clouds (separate beginPath per puff so zero connecting artifacts!)
    ctx.fillStyle = isNight ? 'rgba(220,235,255,0.28)' : 'rgba(255,255,255,0.92)';
    for (let i = 0; i < 3; i++) {
      const cx = ((i * W * 0.38 + t * (22 + i * 7)) % (W + 280 * scale)) - 140 * scale;
      const cy = H * (0.12 + i * 0.08);
      for (const [ox, oy, rx, ry] of [
        [0, 0, 85, 32],
        [42, -22, 56, 30],
        [-38, -12, 48, 24],
      ]) {
        ctx.beginPath();
        ctx.ellipse(cx + ox * scale, cy + oy * scale, rx * scale, ry * scale, 0, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Hills / beach waves
    const horizon = vertical ? H * 0.58 : H * 0.62;
    if (isBeach) {
      // Gentle turquoise ocean + animated waves
      const sea = ctx.createLinearGradient(0, horizon, 0, H * 0.72);
      sea.addColorStop(0, '#0EA5E9');
      sea.addColorStop(1, '#38BDF8');
      ctx.fillStyle = sea;
      ctx.fillRect(0, horizon, W, H * 0.2);

      // Soft warm golden sand beach with shimmering animated wave foam crest
      ctx.fillStyle = '#FCD98B';
      ctx.beginPath();
      ctx.moveTo(0, H * 0.7);
      for (let x = 0; x <= W; x += 60) {
        ctx.lineTo(x, H * 0.69 + Math.sin(x * 0.012 + t * 2.2) * 14 * scale);
      }
      ctx.lineTo(W, H);
      ctx.lineTo(0, H);
      ctx.closePath();
      ctx.fill();

      ctx.strokeStyle = 'rgba(255,255,255,0.72)';
      ctx.lineWidth = Math.max(4, 10 * scale);
      ctx.beginPath();
      for (let x = 0; x <= W; x += 40) {
        const wy = H * 0.69 + Math.sin(x * 0.012 + t * 2.2) * 14 * scale;
        if (x === 0) ctx.moveTo(x, wy);
        else ctx.lineTo(x, wy);
      }
      ctx.stroke();
    } else {
      ctx.fillStyle = '#5CB85C';
      ctx.beginPath();
      ctx.ellipse(W * 0.25, H * 0.85, W * 0.55, H * 0.26, 0, 0, Math.PI * 2);
      ctx.ellipse(W * 0.82, H * 0.88, W * 0.52, H * 0.28, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#7ED957';
      ctx.fillRect(0, H * 0.72, W, H * 0.3);

      // Animated fluttering butterflies in daytime meadow scenes
      if (!isNight) {
        for (let b = 0; b < 4; b++) {
          const bx = ((b * 280 + t * (48 + b * 11)) % (W + 120)) - 60;
          const by = H * (0.48 + 0.08 * (b % 2)) + Math.sin(t * 2.8 + b * 1.9) * 28 * scale;
          const flap = 0.25 + 0.75 * Math.abs(Math.sin(t * 11 + b));
          const col = ['#F472B6', '#FBBF24', '#38BDF8', '#A78BFA'][b];
          ctx.save();
          ctx.translate(bx, by);
          ctx.fillStyle = col;
          ctx.beginPath();
          ctx.ellipse(-9 * scale, 0, 11 * scale * flap, 8 * scale, -0.4, 0, Math.PI * 2);
          ctx.ellipse(9 * scale, 0, 11 * scale * flap, 8 * scale, 0.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }

      // Soft swaying foreground grass blades along bottom edge (storybook parallax depth)
      ctx.save();
      ctx.fillStyle = isNight ? 'rgba(20,58,40,0.65)' : 'rgba(62,158,64,0.58)';
      for (let gx = 0; gx <= W; gx += 46 * scale) {
        const sway = Math.sin(t * 2.1 + gx * 0.02) * 10 * scale;
        const gh = (34 + ((Math.round(gx) * 13) % 28)) * scale;
        ctx.beginPath();
        ctx.moveTo(gx - 8 * scale, H);
        ctx.quadraticCurveTo(gx + sway, H - gh * 0.65, gx + sway * 1.4, H - gh);
        ctx.quadraticCurveTo(gx + sway * 0.6 + 6 * scale, H - gh * 0.5, gx + 8 * scale, H);
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();
    }

    // Soft glowing drifting fireflies in night scenes
    if (isNight) {
      ctx.save();
      for (let f = 0; f < 10; f++) {
        const fx = ((f * 137 + t * 22 + Math.sin(t * 1.4 + f) * 40) % W + W) % W;
        const fy = H * 0.52 + ((f * 79) % Math.max(80, Math.round(H * 0.34))) + Math.cos(t * 1.8 + f) * 20 * scale;
        const glow = 0.25 + 0.75 * Math.pow(0.5 + 0.5 * Math.sin(t * 3.1 + f * 2.1), 2);
        const fg = ctx.createRadialGradient(fx, fy, 0, fx, fy, 18 * scale);
        fg.addColorStop(0, `rgba(255,244,150,${glow})`);
        fg.addColorStop(1, 'rgba(255,244,150,0)');
        ctx.fillStyle = fg;
        ctx.beginPath();
        ctx.arc(fx, fy, 18 * scale, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  private drawWeatherAndFx(
    ctx: CanvasRenderingContext2D,
    W: number,
    H: number,
    weather: string | undefined,
    fx: string[] | undefined,
    t: number,
    scale: number,
  ): void {
    const w = (weather ?? '').toLowerCase();
    ctx.save();
    if (w === 'leaves') {
      const cols = ['#84CC16', '#22C55E', '#F59E0B', '#F97316'];
      for (let i = 0; i < 16; i++) {
        const lx = ((i * 97 + t * (28 + (i % 4) * 10) + Math.sin(t * 1.8 + i) * 35) % (W + 80)) - 40;
        const ly = ((i * 113 + t * (58 + (i % 3) * 18)) % (H + 80)) - 40;
        ctx.save();
        ctx.translate(lx, ly);
        ctx.rotate(t * 1.4 + i);
        ctx.fillStyle = cols[i % cols.length];
        ctx.globalAlpha = 0.78;
        ctx.beginPath();
        ctx.ellipse(0, 0, 14 * scale, 7 * scale, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    } else if (w === 'rain') {
      ctx.strokeStyle = 'rgba(186,230,253,0.68)';
      ctx.lineWidth = Math.max(2, 3 * scale);
      for (let i = 0; i < 36; i++) {
        const rx = (i * 71 + t * 180) % W;
        const ry = (i * 131 + t * 820) % H;
        ctx.beginPath();
        ctx.moveTo(rx, ry);
        ctx.lineTo(rx - 10 * scale, ry + 34 * scale);
        ctx.stroke();
      }
    }
    if ((fx ?? []).includes('sparkles')) {
      for (let i = 0; i < 8; i++) {
        const sx = ((i * 183 + 90) % W);
        const sy = 180 * scale + ((i * 197) % (H * 0.55));
        const pulse = 0.35 + 0.65 * Math.pow(0.5 + 0.5 * Math.sin(t * 3.8 + i * 1.3), 2);
        drawSparkle(ctx, sx, sy, 18 * scale * pulse, '#FFF5B8', pulse * 0.9);
      }
    }
    ctx.restore();
  }

  private drawClosingCard(
    ctx: CanvasRenderingContext2D,
    W: number,
    H: number,
    t: number,
    closeElapsed: number,
    scale: number,
  ): void {
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, '#2B2D42');
    bg.addColorStop(1, '#4B3F72');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);
    const u = easeOutBack(clamp(closeElapsed / 0.55, 0, 1));
    ctx.save();
    ctx.translate(W / 2, H / 2);
    ctx.scale(u, u);
    ctx.translate(-W / 2, -H / 2);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.direction = 'rtl';
    ctx.font = `900 ${Math.round(32 * scale)}px Cairo, sans-serif`;
    ctx.fillStyle = '#FFD54F';
    ctx.fillText('الحكمة من القصة', W / 2, H * 0.34);
    ctx.font = `900 ${Math.round(50 * scale)}px Cairo, sans-serif`;
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText(this.spec.moral || this.spec.title, W / 2, H * 0.48);
    if (this.spec.channelName) {
      ctx.font = `900 ${Math.round(30 * scale)}px Cairo, sans-serif`;
      ctx.fillStyle = '#A8DADC';
      ctx.fillText(this.spec.channelName, W / 2, H * 0.66);
    }
    drawSparkle(ctx, W * 0.2, H * 0.32, 24 * scale * (0.7 + 0.3 * Math.sin(t * 5)), '#FFD54F', 0.9);
    drawSparkle(ctx, W * 0.8, H * 0.64, 20 * scale * (0.7 + 0.3 * Math.cos(t * 4)), '#38BDF8', 0.9);
    ctx.restore();
  }
}

export default makeScene2D('kids-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    title: 'مشمش وكنز الشاطئ اللامع',
    moral: 'الرفق بالكائنات الصغيرة والأمانة أجمل من أي كنز',
    fps: 30,
    totalFrames: 180,
    closingFrames: 60,
    scenes: [
      {
        environment: 'beach',
        startFrame: 0,
        durationFrames: 120,
        speaker: 'mishmish',
        speakerName: 'مشمش',
        dialogue: 'انظروا يا أصدقاء! وجدت صدفة لامعة على الشاطئ!',
        characters: ['mishmish', 'arnoub'],
      },
    ],
  } as KidsStorySpec)();

  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }

  const sprites: Record<string, HTMLImageElement | null> = {};
  for (const id of CHAR_IDS) {
    sprites[id] = yield loadImage(`/kids/${id}.svg`);
  }

  const dur = Math.max(1, (rawSpec.totalFrames || 150) / (rawSpec.fps || 30));
  const timeSig = createSignal(0);
  view.add(new KidsCanvasNode(timeSig, rawSpec, sprites));
  yield* timeSig(dur, dur, linear);
});
