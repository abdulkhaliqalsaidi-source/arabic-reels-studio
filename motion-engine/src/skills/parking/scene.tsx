import {Audio, makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {fontFamilyFor, hasArabic, stripTokens} from '../../theme';
import {clamp, easeOutBack, hexToRgba, roundRectPath} from '../mony/motionHelpers';
import type {ParkingFramePose, ParkingSpec} from './types';

const PW = 1080;
const PH = 1920;
const CAR_L = 236;
const CAR_W = 108;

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

class ParkingCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: ParkingSpec;
  private readonly bgImg: HTMLImageElement | null;

  public constructor(getTime: () => number, spec: ParkingSpec, bgImg: HTMLImageElement | null) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.bgImg = bgImg;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const isAr = spec.lang === 'ar' || hasArabic(spec.title);
    const fam = fontFamilyFor(spec.font, isAr);

    const size = this.view().size();
    ctx.save();
    ctx.scale(size.x / PW, size.y / PH);
    ctx.translate(-PW / 2, -PH / 2);

    // Frame lookup
    const frames = spec.frames;
    const idx = clamp(Math.floor(t * 30), 0, Math.max(0, frames.length - 1));
    const cur: ParkingFramePose = frames[idx] ?? {t, cx: 540, cy: 960, hd: 0, steer: 0, gear: 'P', kind: 'intro'};

    if (cur.kind === 'card') {
      this.drawEndCard(ctx, fam, isAr);
      ctx.restore();
      return;
    }

    // Textured asphalt & parked cars backdrop
    if (this.bgImg && this.bgImg.naturalWidth > 0) {
      ctx.drawImage(this.bgImg, 0, 0, PW, PH);
    } else {
      ctx.fillStyle = '#2F3239';
      ctx.fillRect(0, 0, PW, PH);
    }

    // Pulsing dashed target bay highlight
    if (spec.target) {
      const {x, y, w, h} = spec.target;
      const pulse = 0.65 + 0.35 * Math.sin(t * 5);
      ctx.save();
      roundRectPath(ctx, x - w / 2, y - h / 2, w, h, 14);
      ctx.fillStyle = hexToRgba('#F4C430', 0.1 * pulse);
      ctx.fill();
      ctx.strokeStyle = hexToRgba('#F4C430', 0.72 + 0.25 * pulse);
      ctx.lineWidth = 6;
      ctx.setLineDash([20, 14]);
      ctx.lineDashOffset = -t * 36;
      ctx.stroke();
      ctx.restore();
    }

    // Glowing historical path ribbon trailing behind the hero car
    if (cur.kind === 'step' || cur.kind === 'wrong_drive' || cur.kind === 'done') {
      const start = Math.max(0, idx - 120);
      ctx.save();
      ctx.strokeStyle = cur.kind === 'wrong_drive' ? 'rgba(238,77,77,0.55)' : 'rgba(244,196,48,0.58)';
      ctx.lineWidth = 8;
      ctx.lineCap = 'round';
      ctx.setLineDash([14, 14]);
      ctx.beginPath();
      for (let i = start; i <= idx; i += 2) {
        const pt = frames[i];
        if (!pt || pt.kind !== cur.kind) continue;
        if (i === start) ctx.moveTo(pt.cx, pt.cy);
        else ctx.lineTo(pt.cx, pt.cy);
      }
      ctx.stroke();
      ctx.restore();
    }

    // Animated hero metallic car + LED headlights + brake/reverse lights + ultrasonic arcs
    this.drawHeroCar(ctx, cur, spec.car ?? '#F4C430', t);

    // Mistake X overlay with subtle pulse
    if (cur.kind === 'wrong_hit') {
      const p = 1 + 0.08 * Math.sin(t * 10);
      ctx.save();
      ctx.translate(cur.cx, cur.cy);
      ctx.scale(p, p);
      ctx.fillStyle = 'rgba(238,77,77,0.94)';
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 10;
      ctx.beginPath();
      ctx.arc(0, 0, 74, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.lineWidth = 16;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(-30, -30);
      ctx.lineTo(30, 30);
      ctx.moveTo(30, -30);
      ctx.lineTo(-30, 30);
      ctx.stroke();
      ctx.restore();
    }

    // Top HUD steering wheel + gear + step pill + transparent Arabic text (ZERO box bg!)
    this.drawHud(ctx, cur, fam, isAr, t);
    this.drawBackupPip(ctx, cur, fam, isAr, t);

    if (spec.handle) {
      ctx.save();
      ctx.font = `900 28px ${fam}`;
      ctx.textAlign = 'center';
      ctx.strokeStyle = 'rgba(0,0,0,0.75)';
      ctx.lineWidth = 6;
      ctx.strokeText(spec.handle, PW / 2, PH - 68);
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(spec.handle, PW / 2, PH - 68);
      ctx.restore();
    }
    ctx.restore();
  }

  private drawHeroCar(ctx: CanvasRenderingContext2D, cur: ParkingFramePose, color: string, t: number): void {
    const rad = (cur.hd * Math.PI) / 180;
    ctx.save();
    ctx.translate(cur.cx, cur.cy);
    ctx.rotate(rad);

    // Ultrasonic radar waves behind bumper when reversing!
    if (cur.gear === 'R') {
      const dist = cur.obs_dist ?? 120;
      const wCol = dist < 48 ? '#EE4D4D' : dist < 110 ? '#F59E0B' : '#3AC77B';
      for (let k = 0; k < 3; k++) {
        const u = (t * 2.2 + k / 3) % 1;
        ctx.strokeStyle = hexToRgba(wCol, (1 - u) * 0.72);
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.arc(-CAR_L / 2 - 4, 0, 26 + u * 64, Math.PI * 0.65, Math.PI * 1.35);
        ctx.stroke();
      }
    }

    // Soft LED headlight cones forward (+X direction)
    const hg = ctx.createLinearGradient(CAR_L / 2, 0, CAR_L / 2 + 170, 0);
    hg.addColorStop(0, 'rgba(255,250,210,0.34)');
    hg.addColorStop(1, 'rgba(255,250,210,0)');
    ctx.fillStyle = hg;
    ctx.beginPath();
    ctx.moveTo(CAR_L / 2 - 8, -CAR_W / 2 + 14);
    ctx.lineTo(CAR_L / 2 + 170, -CAR_W / 2 - 48);
    ctx.lineTo(CAR_L / 2 + 170, CAR_W / 2 + 48);
    ctx.lineTo(CAR_L / 2 - 8, CAR_W / 2 - 14);
    ctx.closePath();
    ctx.fill();

    // Directional shadow
    ctx.fillStyle = 'rgba(0,0,0,0.42)';
    roundRectPath(ctx, -CAR_L / 2 + 8, -CAR_W / 2 + 12, CAR_L, CAR_W, 24);
    ctx.fill();

    // Glossy metallic body
    const bg = ctx.createLinearGradient(0, -CAR_W / 2, 0, CAR_W / 2);
    bg.addColorStop(0, color);
    bg.addColorStop(0.5, '#FFF3B8');
    bg.addColorStop(0.54, color);
    bg.addColorStop(1, '#9E7B10');
    ctx.fillStyle = bg;
    ctx.strokeStyle = '#18181B';
    ctx.lineWidth = 3.5;
    roundRectPath(ctx, -CAR_L / 2, -CAR_W / 2, CAR_L, CAR_W, 24);
    ctx.fill();
    ctx.stroke();

    // Windshield / cabin / sunroof
    ctx.fillStyle = '#1E293B';
    roundRectPath(ctx, -CAR_L / 2 + 38, -CAR_W / 2 + 13, 148, CAR_W - 26, 14);
    ctx.fill();
    ctx.fillStyle = color;
    roundRectPath(ctx, -CAR_L / 2 + 64, -CAR_W / 2 + 19, 86, CAR_W - 38, 10);
    ctx.fill();
    ctx.fillStyle = '#0F172A';
    roundRectPath(ctx, -20, -24, 34, 48, 6);
    ctx.fill();

    // Reverse/brake taillights
    ctx.fillStyle = cur.gear === 'R' ? '#FFFFFF' : '#EE4D4D';
    ctx.fillRect(-CAR_L / 2 - 2, -CAR_W / 2 + 12, 10, 22);
    ctx.fillRect(-CAR_L / 2 - 2, CAR_W / 2 - 34, 10, 22);

    ctx.restore();
  }

  private drawHud(ctx: CanvasRenderingContext2D, cur: ParkingFramePose, fam: string, isAr: boolean, t: number): void {
    // Rotating steering wheel top-left
    const wx = 158;
    const wy = 195;
    ctx.save();
    ctx.translate(wx, wy);
    ctx.rotate(((cur.steer / 35) * 540 * Math.PI) / 180);
    ctx.strokeStyle = '#111827';
    ctx.lineWidth = 22;
    ctx.beginPath();
    ctx.arc(0, 0, 74, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = '#4B5563';
    ctx.lineWidth = 6;
    ctx.stroke();
    ctx.strokeStyle = '#111827';
    ctx.lineWidth = 16;
    ctx.beginPath();
    ctx.moveTo(-70, 0);
    ctx.lineTo(70, 0);
    ctx.moveTo(0, 0);
    ctx.lineTo(0, 70);
    ctx.stroke();
    ctx.fillStyle = '#F4C430';
    ctx.fillRect(-10, -86, 20, 28);
    ctx.beginPath();
    ctx.arc(0, 0, 12, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // Gear pill + turn counter
    const gearCol = cur.gear === 'R' ? '#EE4D4D' : cur.gear === 'D' ? '#3AC77B' : '#9CA3AF';
    roundRectPath(ctx, wx - 64, 294, 128, 44, 22);
    ctx.fillStyle = gearCol;
    ctx.fill();
    ctx.font = `900 24px ${fam}`;
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const gTxt = cur.gear === 'R' ? (isAr ? 'R · خلف' : 'REVERSE') : cur.gear === 'D' ? (isAr ? 'D · أمام' : 'DRIVE') : 'PARK';
    ctx.fillText(gTxt, wx, 317);

    const turnTxt =
      Math.abs(cur.steer) < 2
        ? isAr
          ? 'المقود مستقيم'
          : 'STRAIGHT'
        : cur.steer < 0
          ? isAr
            ? '1.5 لفة يسار'
            : 'FULL LEFT'
          : isAr
            ? '1.5 لفة يمين'
            : 'FULL RIGHT';
    roundRectPath(ctx, wx - 92, 348, 184, 38, 19);
    ctx.fillStyle = 'rgba(12,18,30,0.88)';
    ctx.fill();
    ctx.font = `900 20px ${fam}`;
    ctx.fillStyle = '#F8FAFC';
    ctx.fillText(turnTxt, wx, 368);

    // Phase pill top-right
    if (cur.pill) {
      ctx.save();
      ctx.font = `900 24px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      const pw = ctx.measureText(cur.pill).width + 48;
      roundRectPath(ctx, PW - 44 - pw, 130, pw, 48, 24);
      ctx.fillStyle = cur.kind.startsWith('wrong') ? '#EE4D4D' : '#F4C430';
      ctx.fill();
      ctx.fillStyle = cur.kind.startsWith('wrong') ? '#FFFFFF' : '#111827';
      ctx.textAlign = 'center';
      ctx.fillText(cur.pill, PW - 44 - pw / 2, 155);
      ctx.restore();
    }

    // Transparent Arabic instruction headline (ZERO box background!)
    if (cur.text) {
      const clean = stripTokens(cur.text);
      ctx.save();
      ctx.font = `900 ${isAr ? 48 : 50}px ${fam}`;
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.strokeStyle = 'rgba(8,12,20,0.96)';
      ctx.lineWidth = 10;
      const lines = this.wrap(ctx, clean, 680);
      lines.forEach((ln, i) => {
        ctx.strokeText(ln, PW - 44, 232 + i * 64);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(ln, PW - 44, 232 + i * 64);
      });
      ctx.restore();
    }
    void t;
  }

  private drawBackupPip(ctx: CanvasRenderingContext2D, cur: ParkingFramePose, fam: string, isAr: boolean, t: number): void {
    const px = 42;
    const py = PH - 258;
    const pw = 290;
    const ph = 188;
    const dist = cur.obs_dist ?? 140;
    const statusCol = dist < 48 ? '#EE4D4D' : dist < 110 ? '#F59E0B' : '#3AC77B';
    const statusTxt = dist < 48 ? (isAr ? 'خطر! توقف' : 'STOP') : dist < 110 ? (isAr ? 'حذر' : 'CAUTION') : isAr ? 'آمن' : 'CLEAR';

    ctx.save();
    roundRectPath(ctx, px, py, pw, ph, 20);
    ctx.fillStyle = 'rgba(15,20,32,0.94)';
    ctx.fill();
    ctx.strokeStyle = statusCol;
    ctx.lineWidth = 4;
    ctx.stroke();

    // Dynamic curved trajectory guide lines
    const bend = (cur.steer / 35) * 46;
    const segCols = ['#3AC77B', '#F59E0B', '#EE4D4D'];
    for (let s = 0; s < 3; s++) {
      const y0 = py + 58 + s * 40;
      const y1 = y0 + 34;
      const xOff0 = (s / 3) * bend;
      const xOff1 = ((s + 1) / 3) * bend;
      ctx.strokeStyle = segCols[s];
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(px + 82 - s * 14 + xOff0, y0);
      ctx.lineTo(px + 82 - (s + 1) * 14 + xOff1, y1);
      ctx.moveTo(px + pw - 82 + s * 14 + xOff0, y0);
      ctx.lineTo(px + pw - 82 + (s + 1) * 14 + xOff1, y1);
      ctx.stroke();
    }
    ctx.font = `900 18px ${fam}`;
    ctx.fillStyle = '#E2E8F0';
    ctx.textAlign = 'left';
    ctx.fillText(isAr ? 'كاميرا خلفية' : 'REAR CAM', px + 16, py + 26);
    ctx.fillStyle = statusCol;
    ctx.textAlign = 'right';
    ctx.fillText(statusTxt, px + pw - 16, py + 26);
    void t;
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

  private drawEndCard(ctx: CanvasRenderingContext2D, fam: string, isAr: boolean): void {
    ctx.fillStyle = '#0C101A';
    ctx.fillRect(0, 0, PW, PH);
    roundRectPath(ctx, 104, 540, 872, 820, 44);
    ctx.fillStyle = '#14192A';
    ctx.fill();
    ctx.strokeStyle = '#F4C430';
    ctx.lineWidth = 5;
    ctx.stroke();
    ctx.font = `900 54px ${fam}`;
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.fillText(this.spec.end_text ?? (isAr ? 'تابع للمزيد من دروس الركن' : 'FOLLOW FOR MORE'), PW / 2, 870);
    if (this.spec.handle) {
      roundRectPath(ctx, 270, 990, 540, 100, 50);
      ctx.fillStyle = '#F4C430';
      ctx.fill();
      ctx.fillStyle = '#0C101A';
      ctx.font = `900 38px ${fam}`;
      ctx.fillText(this.spec.handle, PW / 2, 1054);
    }
  }
}

export default makeScene2D('parking-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    lang: 'ar',
    total: 4,
    frames: [{t: 0, cx: 540, cy: 960, hd: 0, steer: 0, gear: 'P', kind: 'intro', pill: 'نصيحة ركن', text: 'معاينة محرك الركن'}],
  } as ParkingSpec)();
  const audioUrl = scene.variables.get('audioUrl', '')();

  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }
  const bgImg: HTMLImageElement | null = yield loadImage(rawSpec.bg_url ?? '');
  if (audioUrl) {
    view.add(<Audio src={audioUrl} play={true} />);
  }
  const dur = Math.max(0.5, rawSpec.total ?? rawSpec.frames.length / 30);
  const timeSig = createSignal(0);
  view.add(new ParkingCanvasNode(timeSig, rawSpec, bgImg));
  yield* timeSig(dur, dur, linear);
});
