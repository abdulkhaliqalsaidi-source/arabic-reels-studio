import {fontFamilyFor, hasArabic, parseTokens, resolveColor, stripTokens} from '../../theme';
import {clamp, drawSparkle, easeOutBack, easeSmooth, hexToRgba, roundRectPath} from '../mony/motionHelpers';
import {MAP_H, MAP_W, type MapThemePalette} from './drawMap';
import type {MapBeat, MapMeasure, MapPin, MapRoute, MapStat, MapStorySpec, MapZone} from './types';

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
    for (const ln of lines) widest = Math.max(widest, ctx.measureText(stripTokens(ln)).width);
    if (widest <= maxW) return sz;
    sz -= 2;
  }
  return minSize;
}

export function drawZone(
  ctx: CanvasRenderingContext2D,
  toScr: (lon: number, lat: number) => [number, number],
  zone: MapZone,
  progress: number,
  th: MapThemePalette,
  arabic: boolean,
): void {
  if (progress <= 0.01) return;
  const col = resolveColor(zone.color, '#EE4D4D');
  const p = clamp(progress, 0, 1);
  let pts: Array<[number, number]> = [];
  let cx = 0;
  let cy = 0;

  if (zone.points && zone.points.length >= 3) {
    const raw = zone.points.map(([lo, la]) => toScr(lo, la));
    cx = raw.reduce((a, b) => a + b[0], 0) / raw.length;
    cy = raw.reduce((a, b) => a + b[1], 0) / raw.length;
    const s = 0.35 + 0.65 * p;
    pts = raw.map(([x, y]) => [cx + (x - cx) * s, cy + (y - cy) * s]);
  } else {
    const lon = zone.lon ?? 30;
    const lat = zone.lat ?? 40;
    const rKm = (zone.radius_km ?? 120) * (0.25 + 0.75 * p);
    const dLat = rKm / 111;
    const dLon = rKm / Math.max(15, 111 * Math.cos((lat * Math.PI) / 180));
    for (let k = 0; k < 48; k++) {
      const a = (k / 48) * Math.PI * 2;
      pts.push(toScr(lon + Math.cos(a) * dLon, lat + Math.sin(a) * dLat));
    }
    [cx, cy] = toScr(lon, lat);
  }
  if (pts.length < 3) return;

  ctx.save();
  ctx.beginPath();
  pts.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.closePath();
  ctx.fillStyle = hexToRgba(col, ((zone.fill_alpha ?? 68) / 255) * p);
  ctx.fill();
  ctx.shadowColor = col;
  ctx.shadowBlur = 18;
  ctx.strokeStyle = hexToRgba(col, ((zone.line_alpha ?? 225) / 255) * p);
  ctx.lineWidth = 3.5;
  ctx.stroke();
  ctx.shadowBlur = 0;

  if (zone.label && p > 0.35) {
    const la = clamp((p - 0.35) / 0.4, 0, 1);
    ctx.globalAlpha = la;
    ctx.font = `900 26px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
    ctx.direction = hasArabic(zone.label) || arabic ? 'rtl' : 'ltr';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const [ox, oy] = zone.label_offset ?? [0, 0];
    ctx.strokeStyle = th.strokeOutline;
    ctx.lineWidth = 5;
    ctx.strokeText(zone.label, cx + ox, cy + oy);
    ctx.fillStyle = th.text;
    ctx.fillText(zone.label, cx + ox, cy + oy);
  }
  ctx.restore();
}

export function drawAnimatedRoute(
  ctx: CanvasRenderingContext2D,
  pts: Array<[number, number]>,
  route: MapRoute,
  progress: number,
  t: number,
): void {
  if (pts.length < 2 || progress <= 0.01) return;
  const col = resolveColor(route.color, '#F5C445');
  const width = route.width ?? 6;
  const dists = [0];
  for (let i = 1; i < pts.length; i++) {
    dists.push(dists[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  }
  const total = dists[dists.length - 1];
  if (total < 4) return;
  const target = total * clamp(progress, 0, 1);
  const vis: Array<[number, number]> = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    if (dists[i] <= target) vis.push(pts[i]);
    else {
      const seg = Math.max(1e-6, dists[i] - dists[i - 1]);
      const u = (target - dists[i - 1]) / seg;
      vis.push([pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * u, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * u]);
      break;
    }
  }
  if (vis.length < 2) return;

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Soft outer glow trail
  ctx.strokeStyle = hexToRgba(col, 0.3);
  ctx.lineWidth = width + 12;
  ctx.beginPath();
  vis.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();

  // Animated marching dashes or solid bright route
  ctx.strokeStyle = col;
  ctx.lineWidth = width;
  if (route.dashed) {
    ctx.setLineDash([18, 14]);
    ctx.lineDashOffset = -t * 48;
  }
  ctx.beginPath();
  vis.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
  ctx.setLineDash([]);

  // Animated moving vehicle (cargo ship with wake / jet plane / beacon arrowhead!)
  const [hx, hy] = vis[vis.length - 1];
  const [px, py] = vis[vis.length - 2];
  const ang = Math.atan2(hy - py, hx - px);
  const kind = route.vehicle ?? 'ship';

  ctx.save();
  ctx.translate(hx, hy);
  ctx.rotate(ang);

  if (kind === 'ship') {
    // Animated white V-shaped sea wake trailing behind cargo ship
    const wakePulse = 0.5 + 0.5 * Math.sin(t * 7);
    ctx.strokeStyle = `rgba(220,245,255,${0.32 + wakePulse * 0.25})`;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(-18, -4);
    ctx.lineTo(-56, -20);
    ctx.moveTo(-18, 4);
    ctx.lineTo(-56, 20);
    ctx.stroke();

    // Glowing halo
    ctx.fillStyle = hexToRgba(col, 0.28);
    ctx.beginPath();
    ctx.arc(0, 0, 26 + wakePulse * 5, 0, Math.PI * 2);
    ctx.fill();

    // Sleek maritime cargo ship hull (top-down!)
    ctx.fillStyle = '#F8FAFC';
    ctx.strokeStyle = '#1E293B';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(26, 0);
    ctx.quadraticCurveTo(14, -10, -20, -9);
    ctx.lineTo(-24, 0);
    ctx.lineTo(-20, 9);
    ctx.quadraticCurveTo(14, 10, 26, 0);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    // Colored shipping containers on deck
    ctx.fillStyle = col;
    ctx.fillRect(-13, -5, 10, 10);
    ctx.fillStyle = '#EE4D4D';
    ctx.fillRect(-1, -5, 9, 10);
    ctx.fillStyle = '#38BDF8';
    ctx.fillRect(10, -4, 6, 8);
  } else if (kind === 'plane') {
    // Soft contrail
    ctx.strokeStyle = 'rgba(255,255,255,0.45)';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(-20, -6);
    ctx.lineTo(-68, -6);
    ctx.moveTo(-20, 6);
    ctx.lineTo(-68, 6);
    ctx.stroke();
    // Jet silhouette
    ctx.fillStyle = '#FFFFFF';
    ctx.strokeStyle = '#0F172A';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(26, 0);
    ctx.lineTo(6, -5);
    ctx.lineTo(-8, -24);
    ctx.lineTo(-14, -24);
    ctx.lineTo(-6, -4);
    ctx.lineTo(-20, -4);
    ctx.lineTo(-25, -12);
    ctx.lineTo(-29, -12);
    ctx.lineTo(-24, 0);
    ctx.lineTo(-29, 12);
    ctx.lineTo(-25, 12);
    ctx.lineTo(-20, 4);
    ctx.lineTo(-6, 4);
    ctx.lineTo(-14, 24);
    ctx.lineTo(-8, 24);
    ctx.lineTo(6, 5);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else {
    // Glowing beacon arrowhead
    ctx.fillStyle = hexToRgba(col, 0.4);
    ctx.beginPath();
    ctx.arc(0, 0, 18 + Math.sin(t * 7) * 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.strokeStyle = col;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(18, 0);
    ctx.lineTo(-12, -12);
    ctx.lineTo(-6, 0);
    ctx.lineTo(-12, 12);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }

  ctx.restore();
  ctx.restore();
}

export function drawMeasureBracket(
  ctx: CanvasRenderingContext2D,
  p0: [number, number],
  p1: [number, number],
  meas: MapMeasure,
  th: MapThemePalette,
  arabic: boolean,
  alpha: number,
): void {
  if (alpha <= 0.02) return;
  const col = resolveColor(meas.color, '#EE4D4D');
  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 1);
  ctx.strokeStyle = col;
  ctx.lineWidth = 4.5;
  ctx.beginPath();
  ctx.moveTo(p0[0], p0[1]);
  ctx.lineTo(p1[0], p1[1]);
  ctx.stroke();
  for (const [px, py] of [p0, p1]) {
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(px, py, 8, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }
  if (meas.label) {
    const mx = (p0[0] + p1[0]) / 2;
    const my = (p0[1] + p1[1]) / 2 - 48;
    ctx.font = `900 28px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
    const pw = ctx.measureText(meas.label).width + 44;
    roundRectPath(ctx, mx - pw / 2, my - 26, pw, 52, 26);
    ctx.fillStyle = col;
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.direction = arabic ? 'rtl' : 'ltr';
    ctx.fillText(meas.label, mx, my + 1);
  }
  ctx.restore();
}

export function drawPin(
  ctx: CanvasRenderingContext2D,
  sx: number,
  sy: number,
  pin: MapPin,
  t: number,
  th: MapThemePalette,
  arabic: boolean,
  alpha: number,
  placedBoxes: Array<[number, number, number, number]>,
): void {
  if (alpha <= 0.02 || sx < -80 || sx > MAP_W + 80 || sy < -80 || sy > MAP_H + 80) return;
  const col = resolveColor(pin.color, '#F5C445');
  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 1);

  if (pin.pulse !== false) {
    for (let k = 0; k < 2; k++) {
      const u = (t * 0.85 + k * 0.5) % 1;
      const r = 10 + 48 * u;
      ctx.strokeStyle = hexToRgba(col, (1 - u) * 0.85);
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(sx, sy, r, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  ctx.fillStyle = col;
  ctx.strokeStyle = '#FFFFFF';
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.arc(sx, sy, 11, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  if (pin.label) {
    const isAr = hasArabic(pin.label) || arabic;
    ctx.font = `900 ${isAr ? 26 : 24}px ${isAr ? 'Cairo' : 'Inter'}, sans-serif`;
    const pw = ctx.measureText(pin.label).width + 40;
    let [ox, oy] = pin.offset ?? [0, -60];
    const lx = Math.max(pw / 2 + 24, Math.min(MAP_W - pw / 2 - 24, sx + ox));
    for (let attempt = 0; attempt < 6; attempt++) {
      const ly = sy + oy;
      const bx: [number, number, number, number] = [lx - pw / 2 - 6, ly - 30, lx + pw / 2 + 6, ly + 30];
      const clash = placedBoxes.some((ob) => !(bx[2] < ob[0] || bx[0] > ob[2] || bx[3] < ob[1] || bx[1] > ob[3]));
      if (!clash) {
        placedBoxes.push(bx);
        break;
      }
      oy += oy <= 0 ? -68 : 68;
    }
    const ly = sy + oy;
    ctx.strokeStyle = hexToRgba(col, 0.85);
    ctx.lineWidth = 2.8;
    ctx.beginPath();
    ctx.moveTo(sx, sy - 11);
    ctx.lineTo(lx, ly + 22);
    ctx.stroke();

    ctx.shadowColor = 'rgba(0,0,0,0.45)';
    ctx.shadowBlur = 14;
    roundRectPath(ctx, lx - pw / 2, ly - 25, pw, 50, 16);
    ctx.fillStyle = th.pillBg;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.8;
    ctx.stroke();

    ctx.fillStyle = th.text;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.direction = isAr ? 'rtl' : 'ltr';
    ctx.fillText(pin.label, lx, ly + 1);
  }
  ctx.restore();
}

export function drawStatCard(
  ctx: CanvasRenderingContext2D,
  stat: MapStat,
  u: number,
  th: MapThemePalette,
  arabic: boolean,
  alpha: number,
): void {
  if (alpha <= 0.02) return;
  const val = Number(stat.value ?? 0) * clamp(u, 0, 1);
  const dec = stat.decimals ?? 0;
  const numStr = stat.no_comma
    ? dec > 0
      ? val.toFixed(dec)
      : String(Math.round(val))
    : val.toLocaleString('en-US', {minimumFractionDigits: dec, maximumFractionDigits: dec});
  const big = `${stat.prefix ?? ''}${numStr}${stat.suffix ?? ''}`;
  const accent = resolveColor(stat.color, th.accent);
  const cy = stat.y ?? 1165;
  const cw = 540;
  const ch = stat.sub ? 196 : 162;
  const pop = easeOutBack(clamp(alpha, 0, 1));

  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 1);
  ctx.translate(MAP_W / 2, cy);
  ctx.scale(pop, pop);

  ctx.shadowColor = hexToRgba(accent, 0.3);
  ctx.shadowBlur = 28;
  roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 28);
  ctx.fillStyle = th.pillBg;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3.2;
  ctx.stroke();

  // Luminous top rim line
  ctx.strokeStyle = accent;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(-cw / 2 + 54, -ch / 2 + 2);
  ctx.lineTo(cw / 2 - 54, -ch / 2 + 2);
  ctx.stroke();

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.direction = hasArabic(big) ? 'rtl' : 'ltr';
  ctx.font = `900 66px Inter, Cairo, sans-serif`;
  ctx.fillStyle = accent;
  ctx.fillText(big, 0, -ch / 2 + 58);

  if (stat.label) {
    ctx.direction = hasArabic(stat.label) || arabic ? 'rtl' : 'ltr';
    ctx.font = `900 30px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
    ctx.fillStyle = th.text;
    ctx.fillText(stat.label, 0, -ch / 2 + 122);
  }
  if (stat.sub) {
    ctx.direction = hasArabic(stat.sub) || arabic ? 'rtl' : 'ltr';
    ctx.font = `700 22px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
    ctx.fillStyle = th.muted;
    ctx.fillText(stat.sub, 0, -ch / 2 + 162);
  }
  ctx.restore();
}

export function drawMapTextOverlays(
  ctx: CanvasRenderingContext2D,
  spec: MapStorySpec,
  cur: MapBeat,
  prev: MapBeat,
  lt: number,
  th: MapThemePalette,
): void {
  const isAr = Boolean(spec._ar) || hasArabic(cur.say) || (cur.title ?? []).some(hasArabic);
  const fam = fontFamilyFor(spec.font, isAr);
  const fade = easeSmooth(lt / 0.38);

  let y = 138;
  if (cur.year !== undefined && cur.year !== null) {
    const y0 = typeof prev.year === 'number' ? prev.year : Number(cur.year);
    const y1 = Number(cur.year);
    const yu = easeSmooth(lt / Math.max(0.2, cur.year_sec ?? 1.0));
    const yr = Number.isFinite(y1) ? Math.round(y0 + (y1 - y0) * yu) : cur.year;
    const yrTxt = `${yr}${isAr ? ' م' : ''}`;
    const wBox = cur.era ? 440 : 240;
    const ty = 82;
    ctx.save();
    ctx.globalAlpha = fade;
    roundRectPath(ctx, MAP_W / 2 - wBox / 2, ty - 31, wBox, 62, 31);
    ctx.fillStyle = th.pillBg;
    ctx.fill();
    ctx.strokeStyle = th.accent;
    ctx.lineWidth = 2.8;
    ctx.stroke();

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    if (cur.era) {
      ctx.font = `900 32px ${fam}`;
      ctx.fillStyle = th.accent;
      ctx.fillText(yrTxt, MAP_W / 2 - wBox / 2 + 98, ty + 1);
      ctx.strokeStyle = hexToRgba(th.muted, 0.5);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(MAP_W / 2 - wBox / 2 + 188, ty - 16);
      ctx.lineTo(MAP_W / 2 - wBox / 2 + 188, ty + 16);
      ctx.stroke();
      ctx.direction = isAr ? 'rtl' : 'ltr';
      ctx.font = `900 22px ${fam}`;
      ctx.fillStyle = th.text;
      ctx.fillText(cur.era, MAP_W / 2 + 88, ty + 1);
    } else {
      ctx.font = `900 32px ${fam}`;
      ctx.fillStyle = th.accent;
      ctx.fillText(yrTxt, MAP_W / 2, ty + 1);
    }
    if (spec.timeline_range && Number.isFinite(Number(yr))) {
      const [s0, s1] = spec.timeline_range;
      const prog = clamp((Number(yr) - s0) / Math.max(1, s1 - s0), 0.02, 1);
      const tx0 = MAP_W / 2 - wBox / 2 + 36;
      const tx1 = MAP_W / 2 + wBox / 2 - 36;
      ctx.strokeStyle = hexToRgba(th.muted, 0.35);
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(tx0, ty + 27);
      ctx.lineTo(tx1, ty + 27);
      ctx.stroke();
      ctx.strokeStyle = th.accent;
      ctx.beginPath();
      ctx.moveTo(tx0, ty + 27);
      ctx.lineTo(tx0 + (tx1 - tx0) * prog, ty + 27);
      ctx.stroke();
    }
    ctx.restore();
    y = 172;
  }

  if (cur.tag) {
    ctx.save();
    ctx.globalAlpha = fade;
    ctx.font = `900 24px ${fam}`;
    ctx.direction = hasArabic(cur.tag) ? 'rtl' : 'ltr';
    const pw = ctx.measureText(cur.tag).width + 48;
    roundRectPath(ctx, MAP_W / 2 - pw / 2, y - 24, pw, 48, 24);
    ctx.fillStyle = th.pillBg;
    ctx.fill();
    ctx.strokeStyle = th.accent;
    ctx.lineWidth = 2.5;
    ctx.stroke();
    ctx.fillStyle = th.light ? th.text : th.accent;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(cur.tag, MAP_W / 2, y + 1);
    ctx.restore();
    y += 82;
  }

  if (cur.title && cur.title.length > 0) {
    const fSize = fitFontSize(ctx, cur.title, 940, isAr ? 64 : 68, fam, 36);
    const step = isAr ? 96 : 86;
    for (const ln of cur.title) {
      drawMapTokenLine(ctx, y, ln, fSize, fam, th, fade, 7);
      y += step;
    }
    y += 10;
  }

  if (cur.label) {
    ctx.save();
    ctx.globalAlpha = fade;
    ctx.font = `900 30px ${fam}`;
    ctx.direction = hasArabic(cur.label) ? 'rtl' : 'ltr';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.strokeStyle = th.strokeOutline;
    ctx.lineWidth = 6;
    ctx.strokeText(cur.label, MAP_W / 2, Math.max(y, 200));
    ctx.fillStyle = th.muted;
    ctx.fillText(cur.label, MAP_W / 2, Math.max(y, 200));
    ctx.restore();
  }

  // Transparent bottom quote OR karaoke captions (ZERO box background!)
  if (cur.quote) {
    const lines = cur.quote.split('\n');
    const qSize = fitFontSize(ctx, lines, 920, isAr ? 52 : 58, fam, 32);
    const qy = cur.quote_y ?? 1480;
    const step = isAr ? 86 : 76;
    lines.forEach((ln, idx) => drawMapTokenLine(ctx, qy + idx * step, ln, qSize, fam, th, fade, 8));
  } else if (cur.say && spec.captions !== false) {
    const capSize = isAr ? 46 : 48;
    const words = cur.say.split(/\s+/).filter(Boolean);
    ctx.font = `900 ${capSize}px ${fam}`;
    const lines: string[] = [];
    let curLn = '';
    for (const w of words) {
      const test = curLn ? `${curLn} ${w}` : w;
      if (ctx.measureText(stripTokens(test)).width > 900 && curLn) {
        lines.push(curLn);
        curLn = w;
      } else curLn = test;
    }
    if (curLn) lines.push(curLn);
    const speechDur = cur._speech_dur ?? Math.max(0.8, (cur.dur ?? 3.5) - 0.6);
    const activeIdx = words.length > 0 ? Math.floor(clamp((lt - 0.16) / Math.max(0.2, speechDur), 0, 0.999) * words.length) : -1;
    const sy = cur.say_y ?? 1545;
    const step = isAr ? 72 : 64;
    let wc = 0;
    for (let i = 0; i < Math.min(3, lines.length); i++) {
      const ln = lines[i];
      drawMapTokenLine(ctx, sy + i * step, ln, capSize, fam, th, easeSmooth(lt / 0.25), 8, spec.karaoke !== false ? activeIdx : -1, wc);
      wc += ln.split(/\s+/).filter(Boolean).length;
    }
  }

  if (spec.handle) {
    ctx.save();
    ctx.font = `900 22px ${hasArabic(spec.handle) ? fam : 'Inter, sans-serif'}`;
    ctx.direction = hasArabic(spec.handle) ? 'rtl' : 'ltr';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = th.handle;
    ctx.fillText(spec.handle, MAP_W / 2, 1825);
    ctx.restore();
  }
}

function drawMapTokenLine(
  ctx: CanvasRenderingContext2D,
  y: number,
  line: string,
  size: number,
  family: string,
  th: MapThemePalette,
  alpha: number,
  strokeW: number,
  activeWordIdx = -1,
  startWordIdx = 0,
): void {
  const rtl = hasArabic(line);
  ctx.save();
  ctx.globalAlpha = clamp(alpha, 0, 1);
  ctx.font = `900 ${size}px ${family}`;
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.direction = rtl ? 'rtl' : 'ltr';

  if (activeWordIdx >= 0) {
    const words = line.split(/\s+/).filter(Boolean);
    const spaceW = ctx.measureText(' ').width;
    const widths = words.map((w) => ctx.measureText(stripTokens(w)).width);
    const totalW = widths.reduce((a, b) => a + b, 0) + spaceW * Math.max(0, words.length - 1);
    let cursor = rtl ? MAP_W / 2 + totalW / 2 : MAP_W / 2 - totalW / 2;
    ctx.textAlign = rtl ? 'right' : 'left';
    words.forEach((rw, idx) => {
      const isAct = startWordIdx + idx === activeWordIdx;
      const clean = stripTokens(rw);
      const segs = parseTokens(rw, th.text, th.light);
      const col = isAct ? (th.light ? '#B8720C' : '#FFD54F') : segs[0]?.color ?? th.text;
      ctx.save();
      if (isAct) {
        const cx = rtl ? cursor - widths[idx] / 2 : cursor + widths[idx] / 2;
        ctx.translate(cx, y - 4);
        ctx.scale(1.08, 1.08);
        ctx.translate(-cx, -y);
      }
      ctx.strokeStyle = th.strokeOutline;
      ctx.lineWidth = strokeW;
      ctx.strokeText(clean, cursor, y);
      ctx.fillStyle = col;
      ctx.fillText(clean, cursor, y);
      ctx.restore();
      cursor += rtl ? -(widths[idx] + spaceW) : widths[idx] + spaceW;
    });
    ctx.restore();
    return;
  }

  const segs = parseTokens(line, th.text, th.light);
  const widths = segs.map((s) => ctx.measureText(s.text).width);
  const totalW = widths.reduce((a, b) => a + b, 0);
  let cursor = rtl ? MAP_W / 2 + totalW / 2 : MAP_W / 2 - totalW / 2;
  ctx.textAlign = rtl ? 'right' : 'left';
  segs.forEach((s, idx) => {
    ctx.strokeStyle = th.strokeOutline;
    ctx.lineWidth = strokeW;
    ctx.strokeText(s.text, cursor, y);
    ctx.fillStyle = s.color;
    ctx.fillText(s.text, cursor, y);
    cursor += rtl ? -widths[idx] : widths[idx];
  });
  ctx.restore();
}

export function drawMapEndCard(
  ctx: CanvasRenderingContext2D,
  spec: MapStorySpec,
  ct: number,
  t: number,
  th: MapThemePalette,
): void {
  const isAr = Boolean(spec._ar);
  const fam = fontFamilyFor(spec.font, isAr);
  const accent = resolveColor(spec.end_accent, th.accent);
  const u = easeOutBack(clamp(ct / 0.48, 0, 1));

  ctx.fillStyle = th.cardBg;
  ctx.fillRect(0, 0, MAP_W, MAP_H);
  const aura = ctx.createRadialGradient(MAP_W / 2, MAP_H * 0.4, 40, MAP_W / 2, MAP_H * 0.4, 520);
  aura.addColorStop(0, hexToRgba(accent, 0.24));
  aura.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = aura;
  ctx.fillRect(0, 0, MAP_W, MAP_H);

  ctx.save();
  ctx.translate(MAP_W / 2, MAP_H / 2);
  ctx.scale(u, u);
  ctx.translate(-MAP_W / 2, -MAP_H / 2);

  // Rotating compass globe emblem
  ctx.save();
  ctx.translate(MAP_W / 2, 730);
  ctx.strokeStyle = accent;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.arc(0, 0, 82, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.ellipse(0, 0, 38, 82, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(-82, 0);
  ctx.lineTo(82, 0);
  ctx.stroke();
  ctx.rotate(t * 0.55);
  ctx.setLineDash([12, 10]);
  ctx.beginPath();
  ctx.arc(0, 0, 108, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  const cta = spec.end_text ?? (isAr ? 'تابع للمزيد من الوثائقيات' : 'FOLLOW FOR MORE');
  drawMapTokenLine(ctx, 945, cta, fitFontSize(ctx, [cta], 840, 56, fam, 34), fam, th, 1, 7);

  if (spec.handle) {
    const bw = 540;
    const bh = 96;
    const pulse = 1 + 0.025 * Math.sin(t * 5);
    ctx.save();
    ctx.translate(MAP_W / 2, 1090);
    ctx.scale(pulse, pulse);
    ctx.shadowColor = hexToRgba(accent, 0.45);
    ctx.shadowBlur = 24;
    roundRectPath(ctx, -bw / 2, -bh / 2, bw, bh, 48);
    ctx.fillStyle = accent;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.direction = hasArabic(spec.handle) ? 'rtl' : 'ltr';
    ctx.font = `900 36px ${hasArabic(spec.handle) ? fam : 'Inter, sans-serif'}`;
    ctx.fillStyle = '#0D111A';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(spec.handle, 0, 2);
    ctx.restore();
  }
  drawSparkle(ctx, 310, 690, 20 + Math.sin(t * 5) * 5, '#FFE066', 0.9);
  drawSparkle(ctx, 765, 780, 16 + Math.cos(t * 4) * 5, '#3CD8E6', 0.85);
  ctx.restore();
}
