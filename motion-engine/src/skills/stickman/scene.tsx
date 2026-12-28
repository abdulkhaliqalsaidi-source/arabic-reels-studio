import {Audio, makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {fontFamilyFor, hasArabic, stripTokens} from '../../theme';
import {clamp, easeOutBack, easeSmooth, lerp, roundRectPath} from '../mony/motionHelpers';
import {drawStickmanCharacter, drawStickmanSceneBg, SK_FLOOR, SK_H, SK_W} from './drawStickman';
import type {StickmanSkitSpec, StickmanTimelineLine} from './types';

class StickmanCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: StickmanSkitSpec;
  private readonly lines: StickmanTimelineLine[];
  private readonly endLines: number;
  private readonly cardDur: number;

  public constructor(getTime: () => number, spec: StickmanSkitSpec, lines: StickmanTimelineLine[], endLines: number, cardDur: number) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.lines = lines;
    this.endLines = endLines;
    this.cardDur = cardDur;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const isAr = Boolean(spec._ar) || this.lines.some((l) => hasArabic(l.say));
    const fam = fontFamilyFor(spec.font, isAr);

    const size = this.view().size();
    ctx.save();
    ctx.scale(size.x / SK_W, size.y / SK_H);
    ctx.translate(-SK_W / 2, -SK_H / 2);

    if (this.cardDur > 0 && t >= this.endLines) {
      this.drawEndCard(ctx, t - this.endLines, fam, isAr);
      ctx.restore();
      return;
    }

    const castKeys = Object.keys(spec.cast ?? {});
    const positions: Record<string, number> = {};
    castKeys.forEach((k, idx) => {
      positions[k] = spec.cast[k].x ?? (castKeys.length === 1 ? 540 : 285 + idx * (510 / Math.max(1, castKeys.length - 1)));
    });

    const cur = this.lines.find((l) => t >= l.t0 && t < l.t1) ?? null;
    const lt = cur ? t - cur.t0 : 0;

    // Smooth camera zoom/focus
    let zoom = 1;
    let camX = SK_W / 2;
    let camY = SK_H / 2;
    if (cur) {
      const targetName = cur.focus || cur.who;
      const fx = positions[targetName] ?? SK_W / 2;
      if (cur.shot === 'close') {
        zoom = 1.48;
        camX = lerp(SK_W / 2, fx, 0.72);
        camY = 1040;
      } else if (cur.shot === 'medium') {
        zoom = 1.24;
        camX = lerp(SK_W / 2, fx, 0.45);
        camY = 1080;
      }
      zoom += 0.04 * clamp(lt / Math.max(0.2, cur.t1 - cur.t0), 0, 1);
    }

    let shX = 0;
    let shY = 0;
    if (cur?.shake && lt < 0.35) {
      const mag = (1 - lt / 0.35) * 20;
      shX = Math.sin(t * 92) * mag;
      shY = Math.cos(t * 74) * mag;
    }

    ctx.save();
    ctx.translate(SK_W / 2 + shX, SK_H / 2 + shY);
    ctx.scale(zoom, zoom);
    ctx.translate(-camX, -camY);

    drawStickmanSceneBg(ctx, spec.scene ?? 'cafe', t, spec.sign, spec.props);

    // Draw each cast member with live reactions & props
    for (const k of castKeys) {
      const m = spec.cast[k];
      const cx = positions[k];
      const facing = m.facing ?? (cx < SK_W / 2 ? 1 : -1);
      const isSpeaker = cur?.who === k;
      const react = cur?.react?.[k];
      const face = isSpeaker ? cur?.face ?? m.face ?? 'normal' : react?.face ?? m.face ?? 'normal';
      const pose = isSpeaker ? cur?.pose ?? m.pose ?? 'idle' : react?.pose ?? m.pose ?? 'idle';
      const prop = isSpeaker && cur?.prop !== undefined ? cur.prop : m.prop;
      const mark = isSpeaker ? cur?.mark : react?.mark;

      drawStickmanCharacter(
        ctx,
        cx,
        SK_FLOOR - 80,
        m.scale ?? 0.92,
        facing,
        m.shirt ?? '#3B82F6',
        m.pants ?? '#1E3A8A',
        m.head ?? '#FFFFFF',
        face,
        pose,
        prop,
        mark,
        Boolean(isSpeaker),
        t,
      );
    }
    ctx.restore();

    // Quick white punch flash
    if (cur?.flash && lt < 0.16) {
      ctx.fillStyle = `rgba(255,255,255,${(1 - lt / 0.16) * 0.72})`;
      ctx.fillRect(0, 0, SK_W, SK_H);
    }

    // Transparent Arabic RTL karaoke captions (ZERO box background!)
    if (cur && cur.say) {
      const words = cur.say.split(/\s+/).filter(Boolean);
      const prog = clamp((lt - 0.05) / Math.max(0.2, cur.t1 - cur.t0 - 0.15), 0, 0.999);
      const activeIdx = Math.floor(prog * words.length);
      const cy = (spec.caption_y ?? 0.855) * SK_H;

      ctx.save();
      ctx.font = `900 ${isAr ? 62 : 66}px ${fam}`;
      ctx.textBaseline = 'middle';
      ctx.lineJoin = 'round';
      ctx.direction = isAr ? 'rtl' : 'ltr';
      const spW = ctx.measureText(' ').width;
      const widths = words.map((w) => ctx.measureText(stripTokens(w)).width);
      const totalW = widths.reduce((a, b) => a + b, 0) + spW * Math.max(0, words.length - 1);
      let cursor = isAr ? SK_W / 2 + totalW / 2 : SK_W / 2 - totalW / 2;
      ctx.textAlign = isAr ? 'right' : 'left';
      words.forEach((rw, idx) => {
        const clean = stripTokens(rw);
        const isStar = rw.includes('*');
        const isAct = spec.karaoke !== false && idx === activeIdx;
        const col = isAct ? '#FFD54F' : isStar ? '#FF6B9D' : '#FFFFFF';
        ctx.save();
        if (isAct) {
          const mid = isAr ? cursor - widths[idx] / 2 : cursor + widths[idx] / 2;
          ctx.translate(mid, cy - 6);
          ctx.scale(1.12, 1.12);
          ctx.translate(-mid, -cy);
        }
        ctx.strokeStyle = 'rgba(10,12,18,0.96)';
        ctx.lineWidth = 14;
        ctx.strokeText(clean, cursor, cy);
        ctx.fillStyle = col;
        ctx.fillText(clean, cursor, cy);
        ctx.restore();
        cursor += isAr ? -(widths[idx] + spW) : widths[idx] + spW;
      });
      ctx.restore();
    }

    if (spec.handle) {
      ctx.save();
      ctx.font = `900 28px ${fam}`;
      ctx.textAlign = 'left';
      ctx.strokeStyle = 'rgba(0,0,0,0.75)';
      ctx.lineWidth = 6;
      ctx.strokeText(spec.handle, 42, 220);
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(spec.handle, 42, 220);
      ctx.restore();
    }
    ctx.restore();
  }

  private drawEndCard(ctx: CanvasRenderingContext2D, ct: number, fam: string, isAr: boolean): void {
    const u = easeOutBack(clamp(ct / 0.45, 0, 1));
    ctx.fillStyle = '#0D101B';
    ctx.fillRect(0, 0, SK_W, SK_H);
    ctx.save();
    ctx.translate(SK_W / 2, SK_H / 2);
    ctx.scale(u, u);
    ctx.translate(-SK_W / 2, -SK_H / 2);
    roundRectPath(ctx, 110, 560, 860, 780, 44);
    ctx.fillStyle = '#14192A';
    ctx.fill();
    ctx.strokeStyle = '#FF5C8A';
    ctx.lineWidth = 5;
    ctx.stroke();
    ctx.font = `900 58px ${fam}`;
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.fillText(this.spec.end_text ?? (isAr ? 'تابع للجزء الثاني' : 'FOLLOW FOR PART 2'), SK_W / 2, 860);
    if (this.spec.handle) {
      roundRectPath(ctx, 270, 980, 540, 100, 50);
      ctx.fillStyle = '#FF5C8A';
      ctx.fill();
      ctx.font = `900 40px ${fam}`;
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(this.spec.handle, SK_W / 2, 1044);
    }
    ctx.restore();
  }
}

export default makeScene2D('stickman-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    lang: 'ar',
    scene: 'cafe',
    cast: {a: {shirt: '#e67e22', prop: 'coffee'}, b: {shirt: '#2e86de', prop: 'phone'}},
    _timeline: [{who: 'a', say: 'دفعت *خمسين* ريال على قهوة؟!', t0: 0, t1: 3.5, face: 'shock', pose: 'point', mark: '!'}],
  } as StickmanSkitSpec)();
  const audioUrl = scene.variables.get('audioUrl', '')();

  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }

  const lines = rawSpec._timeline ?? [];
  const endLines = rawSpec._end_lines ?? (lines.length > 0 ? lines[lines.length - 1].t1 : 4);
  const cardDur = rawSpec._card ?? (rawSpec.endcard && rawSpec.handle ? 1.6 : 0);
  const totalDur = Math.max(0.5, rawSpec._len ?? endLines + cardDur);

  if (audioUrl) {
    view.add(<Audio src={audioUrl} play={true} />);
  }

  const timeSig = createSignal(0);
  view.add(new StickmanCanvasNode(timeSig, rawSpec, lines, endLines, cardDur));
  yield* timeSig(totalDur, totalDur, linear);
});
