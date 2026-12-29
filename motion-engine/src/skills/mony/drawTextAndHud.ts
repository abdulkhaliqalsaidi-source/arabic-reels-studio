import {fontFamilyFor, hasArabic, parseTokens, resolveColor, stripTokens, type ThemePalette} from '../../theme';
import type {MonyBeat, MonyStorySpec} from '../../types';
import {clamp, drawSparkle, easeOutBack, easeSmooth, hexToRgba, roundRectPath} from './motionHelpers';
import {STAGE_H, STAGE_W} from './drawStage';

function fitFontSize(
  ctx: CanvasRenderingContext2D,
  lines: string[],
  maxW: number,
  startSize: number,
  family: string,
  minSize = 30,
): number {
  let sz = startSize;
  while (sz > minSize) {
    ctx.font = `900 ${sz}px ${family}`;
    let widest = 0;
    for (const ln of lines) {
      widest = Math.max(widest, ctx.measureText(stripTokens(ln)).width);
    }
    if (widest <= maxW) return sz;
    sz -= 2;
  }
  return minSize;
}

function drawTokenLine(
  ctx: CanvasRenderingContext2D,
  y: number,
  line: string,
  size: number,
  family: string,
  th: ThemePalette,
  alpha = 1,
  strokeWidth = 7,
  activeWordIdx = -1,
  startWordIdx = 0,
): void {
  const rtl = hasArabic(line);
  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 1);
  ctx.font = `900 ${size}px ${family}`;
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.miterLimit = 2;
  ctx.direction = rtl ? 'rtl' : 'ltr';

  if (activeWordIdx >= 0) {
    // Word-by-word karaoke transparent text with crisp stroke outline (ZERO box background!)
    const words = line.split(/\s+/).filter(Boolean);
    const spaceW = ctx.measureText(' ').width;
    const widths = words.map((w) => ctx.measureText(stripTokens(w)).width);
    const totalW = widths.reduce((a, b) => a + b, 0) + spaceW * Math.max(0, words.length - 1);
    let cursor = rtl ? STAGE_W / 2 + totalW / 2 : STAGE_W / 2 - totalW / 2;
    ctx.textAlign = rtl ? 'right' : 'left';

    words.forEach((rawWord, idx) => {
      const wIdx = startWordIdx + idx;
      const isAct = wIdx === activeWordIdx;
      const clean = stripTokens(rawWord);
      const segs = parseTokens(rawWord, th.text, th.light);
      const col = isAct ? (th.light ? '#B8720C' : '#FFD54F') : segs[0]?.color ?? th.text;
      const wWidth = widths[idx];

      ctx.save();
      if (isAct) {
        const cx = rtl ? cursor - wWidth / 2 : cursor + wWidth / 2;
        ctx.translate(cx, y - 5);
        ctx.scale(1.09, 1.09);
        ctx.translate(-cx, -y);
        ctx.shadowColor = hexToRgba(col, 0.55);
        ctx.shadowBlur = 18;
      } else {
        ctx.shadowColor = 'rgba(0,0,0,0.45)';
        ctx.shadowBlur = 10;
      }
      ctx.strokeStyle = th.strokeOutline;
      ctx.lineWidth = strokeWidth;
      ctx.strokeText(clean, cursor, y);
      ctx.fillStyle = col;
      ctx.fillText(clean, cursor, y);
      ctx.restore();

      cursor += rtl ? -(wWidth + spaceW) : wWidth + spaceW;
    });
    ctx.restore();
    return;
  }

  // Multi-color token line with zero box background
  const segs = parseTokens(line, th.text, th.light);
  const widths = segs.map((s) => ctx.measureText(s.text).width);
  const totalW = widths.reduce((a, b) => a + b, 0);
  let cursor = rtl ? STAGE_W / 2 + totalW / 2 : STAGE_W / 2 - totalW / 2;
  ctx.textAlign = rtl ? 'right' : 'left';

  ctx.shadowColor = 'rgba(0,0,0,0.42)';
  ctx.shadowBlur = 12;
  segs.forEach((seg, idx) => {
    ctx.strokeStyle = th.strokeOutline;
    ctx.lineWidth = strokeWidth;
    ctx.strokeText(seg.text, cursor, y);
    ctx.fillStyle = seg.color;
    ctx.fillText(seg.text, cursor, y);
    cursor += rtl ? -widths[idx] : widths[idx];
  });
  ctx.restore();
}

function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxW: number, size: number, family: string): string[] {
  ctx.font = `900 ${size}px ${family}`;
  const words = text.split(/\s+/).filter(Boolean);
  const out: string[] = [];
  let cur = '';
  for (const w of words) {
    const test = cur ? `${cur} ${w}` : w;
    if (ctx.measureText(stripTokens(test)).width > maxW && cur) {
      out.push(cur);
      cur = w;
    } else {
      cur = test;
    }
  }
  if (cur) out.push(cur);
  return out;
}

export function drawBeatOverlays(
  ctx: CanvasRenderingContext2D,
  spec: MonyStorySpec,
  cur: MonyBeat,
  lt: number,
  t: number,
  th: ThemePalette,
): void {
  const isAr = Boolean(spec._ar) || hasArabic(cur.say) || (cur.title ?? []).some(hasArabic);
  const fam = fontFamilyFor(spec.font, isAr);

  const enter = easeOutBack(clamp(lt / 0.45, 0, 1));
  const beatDur = Math.max(0.8, cur.dur ?? 3.5);
  const exitFade = lt > beatDur - 0.22 ? clamp((beatDur - lt) / 0.22, 0, 1) : 1;
  const fade = easeSmooth(lt / 0.35) * exitFade;

  let y = 152;
  if (cur.tag) {
    ctx.save();
    ctx.globalAlpha = fade;
    const fSize = 26;
    ctx.font = `900 ${fSize}px ${fam}`;
    ctx.direction = hasArabic(cur.tag) ? 'rtl' : 'ltr';
    const tw = ctx.measureText(cur.tag).width + 54;
    const ty = y;
    roundRectPath(ctx, STAGE_W / 2 - tw / 2, ty - 26, tw, 52, 26);
    ctx.fillStyle = th.pillBg;
    ctx.fill();
    ctx.strokeStyle = th.accent;
    ctx.lineWidth = 2.8;
    ctx.stroke();
    ctx.fillStyle = th.accent;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(cur.tag, STAGE_W / 2, ty + 1);
    ctx.restore();
    y += 96;
  }

  if (cur.title && cur.title.length > 0) {
    const fSize = fitFontSize(ctx, cur.title, 940, isAr ? 68 : 72, fam, 36);
    const step = isAr ? 98 : 88;
    ctx.save();
    ctx.translate(0, (1 - enter) * -28);
    for (const ln of cur.title) {
      drawTokenLine(ctx, y, ln, fSize, fam, th, fade, 8);
      y += step;
    }
    ctx.restore();
  }

  if (cur.label) {
    ctx.save();
    ctx.globalAlpha = fade;
    ctx.font = `900 32px ${fam}`;
    ctx.direction = hasArabic(cur.label) ? 'rtl' : 'ltr';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.strokeStyle = th.strokeOutline;
    ctx.lineWidth = 6;
    ctx.strokeText(cur.label, STAGE_W / 2, Math.max(y + 12, 235));
    ctx.fillStyle = th.accent;
    ctx.fillText(cur.label, STAGE_W / 2, Math.max(y + 12, 235));
    ctx.restore();
  }

  // Animated countdown / step badge
  if (cur.badge) {
    const bPop = easeOutBack(clamp(lt / 0.36, 0, 1));
    const bCol = resolveColor(cur.badge_col, th.accent);
    const bx = STAGE_W / 2;
    const by = 480;
    ctx.save();
    ctx.translate(bx, by);
    ctx.scale(bPop, bPop);
    const ringR = 54 + 10 * Math.sin(t * 4);
    ctx.strokeStyle = hexToRgba(bCol, 0.35);
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(0, 0, ringR, 0, Math.PI * 2);
    ctx.stroke();

    ctx.fillStyle = bCol;
    ctx.beginPath();
    ctx.arc(0, 0, 44, 0, Math.PI * 2);
    ctx.fill();
    ctx.font = `900 44px Inter, Cairo, sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#0D111A';
    ctx.fillText(cur.badge, 0, 2);
    ctx.restore();
  }

  // Bottom transparent quote OR karaoke captions (ZERO box background!)
  if (cur.quote) {
    const lines = cur.quote.split('\n');
    const qSize = fitFontSize(ctx, lines, 920, isAr ? 50 : 54, fam, 30);
    const qy = cur.quote_y ?? 1445;
    const step = isAr ? 84 : 74;
    lines.forEach((ln, idx) => {
      drawTokenLine(ctx, qy + idx * step, ln, qSize, fam, th, fade, 8);
    });
  } else if (cur.say && spec.captions !== false) {
    const capSize = isAr ? 48 : 50;
    const lines = wrapLines(ctx, cur.say, 920, capSize, fam);
    const allWords = lines.flatMap((ln) => ln.split(/\s+/).filter(Boolean));
    const speechDur = cur._speech_dur ?? Math.max(0.8, (cur.dur ?? 3.5) - 0.6);
    const prog = clamp((lt - 0.12) / Math.max(0.2, speechDur), 0, 0.999);
    const activeIdx = allWords.length > 0 ? Math.floor(prog * allWords.length) : -1;
    const sy = cur.say_y ?? 1500;
    const step = isAr ? 76 : 68;
    let wordCounter = 0;
    for (let i = 0; i < lines.length; i++) {
      const ln = lines[i];
      drawTokenLine(
        ctx,
        sy + i * step,
        ln,
        capSize,
        fam,
        th,
        easeSmooth(lt / 0.25),
        8,
        spec.karaoke !== false ? activeIdx : -1,
        wordCounter,
      );
      wordCounter += ln.split(/\s+/).filter(Boolean).length;
    }
  }

  // Handle watermark at bottom
  if (spec.handle) {
    ctx.save();
    ctx.font = `900 24px ${hasArabic(spec.handle) ? fam : 'Inter, sans-serif'}`;
    ctx.direction = hasArabic(spec.handle) ? 'rtl' : 'ltr';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = th.handle;
    ctx.fillText(spec.handle, STAGE_W / 2, 1825);
    ctx.restore();
  }
}

export function drawEndCard(
  ctx: CanvasRenderingContext2D,
  spec: MonyStorySpec,
  ct: number,
  t: number,
  th: ThemePalette,
): void {
  const isAr = Boolean(spec._ar);
  const fam = fontFamilyFor(spec.font, isAr);
  const accent = resolveColor(spec.end_accent, th.accent);
  const u = easeOutBack(clamp(ct / 0.48, 0, 1));

  // Backdrop gradient + aura
  const bg = ctx.createLinearGradient(0, 0, 0, STAGE_H);
  bg.addColorStop(0, th.bgTop);
  bg.addColorStop(1, th.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, STAGE_W, STAGE_H);

  const aura = ctx.createRadialGradient(STAGE_W / 2, STAGE_H * 0.42, 40, STAGE_W / 2, STAGE_H * 0.42, 540);
  aura.addColorStop(0, hexToRgba(accent, 0.24));
  aura.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = aura;
  ctx.fillRect(0, 0, STAGE_W, STAGE_H);

  ctx.save();
  ctx.translate(STAGE_W / 2, STAGE_H / 2);
  ctx.scale(u, u);
  ctx.translate(-STAGE_W / 2, -STAGE_H / 2);

  // Rotating emblem ring
  ctx.save();
  ctx.translate(STAGE_W / 2, 740);
  ctx.rotate(t * 0.45);
  ctx.strokeStyle = hexToRgba(accent, 0.72);
  ctx.lineWidth = 4;
  ctx.setLineDash([16, 12]);
  ctx.beginPath();
  ctx.arc(0, 0, 96, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  ctx.fillStyle = th.pillBg;
  ctx.beginPath();
  ctx.arc(STAGE_W / 2, 740, 74, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = accent;
  ctx.lineWidth = 4;
  ctx.stroke();
  ctx.font = `900 58px Inter, Cairo, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = accent;
  ctx.fillText('$', STAGE_W / 2, 744);

  const cta = spec.end_text ?? (isAr ? 'تابع للمزيد من أسرار المال' : 'FOLLOW FOR MORE');
  drawTokenLine(ctx, 940, cta, fitFontSize(ctx, [cta], 840, 56, fam, 34), fam, th, 1, 7);

  if (spec.handle) {
    const btnW = 540;
    const btnH = 98;
    const bx = STAGE_W / 2 - btnW / 2;
    const by = 1090 - btnH / 2;
    const pulse = 1 + 0.025 * Math.sin(t * 5);
    ctx.save();
    ctx.translate(STAGE_W / 2, 1090);
    ctx.scale(pulse, pulse);
    ctx.translate(-STAGE_W / 2, -1090);
    ctx.shadowColor = hexToRgba(accent, 0.45);
    ctx.shadowBlur = 28;
    roundRectPath(ctx, bx, by, btnW, btnH, 49);
    ctx.fillStyle = accent;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.font = `900 38px ${hasArabic(spec.handle) ? fam : 'Inter, sans-serif'}`;
    ctx.direction = hasArabic(spec.handle) ? 'rtl' : 'ltr';
    ctx.fillStyle = '#0D111A';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(spec.handle, STAGE_W / 2, 1092);
    ctx.restore();
  }

  drawSparkle(ctx, 320, 680, 22 + Math.sin(t * 5) * 6, '#FFE066', 0.9);
  drawSparkle(ctx, 760, 790, 18 + Math.cos(t * 4) * 5, '#3CD8E6', 0.85);
  ctx.restore();
}
