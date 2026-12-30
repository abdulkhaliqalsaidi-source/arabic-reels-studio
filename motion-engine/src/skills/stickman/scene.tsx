import {Audio, makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {fontFamilyFor, hasArabic, stripTokens} from '../../theme';
import {clamp, drawFilmGrain, drawSpeedLines, easeOutBack, easeSmooth, lerp, resolveActiveWordIndex, roundRectPath} from '../mony/motionHelpers';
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

    const curIdx = this.lines.findIndex((l) => t >= l.t0 && t < l.t1);
    const cur = curIdx >= 0 ? this.lines[curIdx] : null;
    const prev = curIdx > 0 ? this.lines[curIdx - 1] : null;
    const lt = cur ? t - cur.t0 : 0;

    // Smooth eased camera zoom/focus transition from previous shot (no harsh snap!)
    const camFor = (ln: StickmanTimelineLine | null): {zoom: number; cx: number; cy: number} => {
      if (!ln) return {zoom: 1, cx: SK_W / 2, cy: SK_H / 2};
      const fx = positions[ln.focus || ln.who] ?? SK_W / 2;
      if (ln.shot === 'close') return {zoom: 1.48, cx: lerp(SK_W / 2, fx, 0.72), cy: 1040};
      if (ln.shot === 'medium') return {zoom: 1.24, cx: lerp(SK_W / 2, fx, 0.45), cy: 1080};
      return {zoom: 1, cx: SK_W / 2, cy: SK_H / 2};
    };
    const c0 = camFor(prev);
    const c1 = camFor(cur);
    const cu = easeSmooth(clamp(lt / 0.42, 0, 1));
    let zoom = lerp(c0.zoom, c1.zoom, cu);
    const camX = lerp(c0.cx, c1.cx, cu);
    const camY = lerp(c0.cy, c1.cy, cu);
    if (cur) {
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

      let mouthAmp: number | undefined;
      if (isSpeaker && cur?.mouth && cur.mouth.length > 0) {
        const mIdx = clamp(Math.floor(lt * 30), 0, cur.mouth.length - 1);
        mouthAmp = cur.mouth[mIdx];
      }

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
        mouthAmp,
      );
    }
    ctx.restore();

    // Quick white punch flash
    if (cur?.flash && lt < 0.16) {
      ctx.fillStyle = `rgba(255,255,255,${(1 - lt / 0.16) * 0.72})`;
      ctx.fillRect(0, 0, SK_W, SK_H);
    }

    // Crisp horizontal whip-pan motion streaks when camera snaps focus between cast members
    const switchedFocus = Boolean(prev && cur && (prev.focus || prev.who) !== (cur.focus || cur.who));
    if (switchedFocus && lt < 0.24) {
      const env = Math.sin((lt / 0.24) * Math.PI);
      ctx.save();
      ctx.globalAlpha = env * 0.28;
      ctx.fillStyle = '#FFFFFF';
      for (let s = 0; s < 9; s++) {
        const sy = 160 + s * 175 + ((s * 37) % 35);
        const sw = 240 + ((s * 83) % 320);
        const sx = ((s * 193 + (lt / 0.24) * 980) % (SK_W + sw)) - sw;
        ctx.fillRect(sx, sy, sw, 4);
      }
      ctx.restore();
    }

    // Dynamic radial comic speed lines on punchlines, shocks & shakes!
    if (cur && (cur.mark === '!' || cur.shake)) {
      const spAlpha = cur.shake ? clamp(1 - lt / 0.65, 0, 0.55) : 0.24;
      drawSpeedLines(ctx, SK_W / 2, SK_H * 0.44, 620, '#FFFFFF', spAlpha, t);
    }

    // Soft cinematic bottom scrim so transparent karaoke captions pop on bright scenes
    const botScrim = ctx.createLinearGradient(0, SK_H - 460, 0, SK_H);
    botScrim.addColorStop(0, 'rgba(0,0,0,0)');
    botScrim.addColorStop(1, 'rgba(8,10,16,0.52)');
    ctx.fillStyle = botScrim;
    ctx.fillRect(0, SK_H - 460, SK_W, 460);

    // Subtle soft edge vignette + organic texture grain
    const vig = ctx.createRadialGradient(SK_W / 2, SK_H / 2, 460, SK_W / 2, SK_H / 2, 1180);
    vig.addColorStop(0, 'rgba(0,0,0,0)');
    vig.addColorStop(1, 'rgba(8,10,16,0.34)');
    ctx.fillStyle = vig;
    ctx.fillRect(0, 0, SK_W, SK_H);
    drawFilmGrain(ctx, SK_W, SK_H, t, 0.02);

    // Transparent multi-line Arabic RTL karaoke captions (ZERO box background, NEVER clips!)
    if (cur && cur.say) {
      const words = cur.say.split(/\s+/).filter(Boolean);
      const activeIdx = resolveActiveWordIndex(lt, words.length, Math.max(0.2, cur.t1 - cur.t0 - 0.15), cur.word_timings, 0.05);
      const fSize = isAr ? 56 : 60;
      const cy = (spec.caption_y ?? 0.855) * SK_H;

      ctx.save();
      ctx.font = `900 ${fSize}px ${fam}`;
      ctx.textBaseline = 'middle';
      ctx.lineJoin = 'round';
      ctx.direction = isAr ? 'rtl' : 'ltr';

      // Wrap words cleanly across up to 3 lines within 940px safe margin
      const wrapped: string[][] = [];
      let curRow: string[] = [];
      const maxRowW = 940;
      const spW = ctx.measureText(' ').width;
      for (const rw of words) {
        const candidate = [...curRow, rw].map(stripTokens).join(' ');
        if (ctx.measureText(candidate).width > maxRowW && curRow.length > 0) {
          wrapped.push(curRow);
          curRow = [rw];
        } else {
          curRow.push(rw);
        }
      }
      if (curRow.length > 0) wrapped.push(curRow);

      const lineStep = fSize * 1.38;
      let wordOffset = 0;
      wrapped.forEach((row, rIdx) => {
        const widths = row.map((w) => ctx.measureText(stripTokens(w)).width);
        const totalW = widths.reduce((a, b) => a + b, 0) + spW * Math.max(0, row.length - 1);
        let cursor = isAr ? SK_W / 2 + totalW / 2 : SK_W / 2 - totalW / 2;
        const ly = cy + (rIdx - (wrapped.length - 1) / 2) * lineStep;
        ctx.textAlign = isAr ? 'right' : 'left';
        row.forEach((rw, idx) => {
          const clean = stripTokens(rw);
          const isStar = rw.includes('*');
          const isAct = spec.karaoke !== false && wordOffset + idx === activeIdx;
          const col = isAct ? '#FFD54F' : isStar ? '#FF6B9D' : '#FFFFFF';
          ctx.save();
          if (isAct) {
            const mid = isAr ? cursor - widths[idx] / 2 : cursor + widths[idx] / 2;
            ctx.translate(mid, ly - 6);
            ctx.scale(1.1, 1.1);
            ctx.translate(-mid, -ly);
          }
          ctx.strokeStyle = 'rgba(10,12,18,0.96)';
          ctx.lineWidth = 13;
          ctx.strokeText(clean, cursor, ly);
          ctx.fillStyle = col;
          ctx.fillText(clean, cursor, ly);
          ctx.restore();
          cursor += isAr ? -(widths[idx] + spW) : widths[idx] + spW;
        });
        wordOffset += row.length;
      });
      ctx.restore();
    }

    if (spec.handle) {
      ctx.save();
      ctx.font = `900 28px ${fam}`;
      ctx.direction = hasArabic(spec.handle) ? 'rtl' : 'ltr';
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
    ctx.direction = isAr ? 'rtl' : 'ltr';
    ctx.font = `900 58px ${fam}`;
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(this.spec.end_text ?? (isAr ? 'تابع للجزء الثاني' : 'FOLLOW FOR PART 2'), SK_W / 2, 860);
    if (this.spec.handle) {
      const pulse = 1 + 0.03 * Math.sin(ct * 6);
      ctx.save();
      ctx.translate(SK_W / 2, 1030);
      ctx.scale(pulse, pulse);
      roundRectPath(ctx, -270, -50, 540, 100, 50);
      ctx.fillStyle = '#FF5C8A';
      ctx.fill();
      ctx.direction = hasArabic(this.spec.handle) ? 'rtl' : 'ltr';
      ctx.font = `900 40px ${fam}`;
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(this.spec.handle, 0, 2);
      ctx.restore();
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
