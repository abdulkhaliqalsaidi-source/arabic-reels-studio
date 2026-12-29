import type {ThemePalette} from '../../theme';
import {clamp, drawSparkle, easeOutBack, hexToRgba, roundRectPath} from './motionHelpers';
import {GROUND_Y, STAGE_W} from './drawStage';

export function drawBills(
  ctx: CanvasRenderingContext2D,
  x: number,
  count: number,
  t: number,
  arabic: boolean,
  th: ThemePalette,
): void {
  const n = Math.min(6, Math.round(count));
  if (n <= 0) return;
  const cx = clamp(x, 105, STAGE_W - 105);
  ctx.save();
  for (let i = 0; i < n; i++) {
    const bx = cx + (i - (n - 1) / 2) * 26 + Math.sin(t * 2.1 + i) * 7;
    const by = GROUND_Y - 315 - i * 16 + Math.cos(t * 2.5 + i * 1.4) * 8;
    const rot = -0.18 + i * 0.08 + Math.sin(t * 1.8 + i) * 0.06;
    ctx.save();
    ctx.translate(bx, by);
    ctx.rotate(rot);
    // Soft shadow
    ctx.fillStyle = 'rgba(0,0,0,0.28)';
    roundRectPath(ctx, -40, -50, 80, 102, 8);
    ctx.fill();
    // Paper sheet
    ctx.fillStyle = '#FAF6EB';
    ctx.strokeStyle = '#C9BFA9';
    ctx.lineWidth = 2;
    roundRectPath(ctx, -42, -54, 80, 102, 8);
    ctx.fill();
    ctx.stroke();
    // Red urgency header bar
    ctx.fillStyle = '#E5484D';
    ctx.fillRect(-30, -34, 56, 9);
    ctx.fillStyle = '#9EA6B5';
    ctx.fillRect(-30, -14, 48, 5);
    ctx.fillRect(-30, 0, 42, 5);
    ctx.fillRect(-30, 14, 50, 5);
    ctx.fillStyle = '#E5484D';
    ctx.fillRect(-30, 28, 28, 6);
    ctx.restore();
  }
  ctx.font = `900 24px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
  ctx.textAlign = 'center';
  ctx.fillStyle = '#FF6B6B';
  ctx.strokeStyle = th.strokeOutline;
  ctx.lineWidth = 5;
  const lbl = arabic ? 'فواتير' : 'BILLS';
  ctx.direction = arabic ? 'rtl' : 'ltr';
  ctx.strokeText(lbl, cx, GROUND_Y - 405 - n * 10);
  ctx.fillText(lbl, cx, GROUND_Y - 405 - n * 10);
  ctx.restore();
}

export function drawWallet(
  ctx: CanvasRenderingContext2D,
  x: number,
  amt: number,
  t: number,
  th: ThemePalette,
): void {
  if (amt <= 0.02) return;
  const s = clamp(amt, 0.25, 1.15);
  const bob = Math.sin(t * 2.2) * 3;
  const wy = GROUND_Y - 62 + bob;
  ctx.save();
  ctx.translate(x, wy);
  ctx.scale(s, s);
  // Shadow
  ctx.fillStyle = 'rgba(0,0,0,0.34)';
  ctx.beginPath();
  ctx.ellipse(0, 58, 62, 12, 0, 0, Math.PI * 2);
  ctx.fill();
  // Cash bills peeking out
  const peek = 18 + 26 * clamp(amt, 0, 1);
  ctx.fillStyle = '#3AC77B';
  roundRectPath(ctx, -46, -42 - peek * 0.55, 76, 48, 6);
  ctx.fill();
  ctx.fillStyle = '#5BE39A';
  ctx.fillRect(-36, -38 - peek * 0.55, 56, 8);
  // Leather body
  const lg = ctx.createLinearGradient(0, -40, 0, 50);
  lg.addColorStop(0, '#8B522E');
  lg.addColorStop(1, '#583119');
  ctx.fillStyle = lg;
  ctx.strokeStyle = '#3B1E0D';
  ctx.lineWidth = 3;
  roundRectPath(ctx, -64, -40, 128, 90, 18);
  ctx.fill();
  ctx.stroke();
  // Stitching
  ctx.strokeStyle = hexToRgba(th.accent, 0.55);
  ctx.setLineDash([7, 6]);
  ctx.lineWidth = 2;
  roundRectPath(ctx, -56, -32, 112, 74, 13);
  ctx.stroke();
  ctx.setLineDash([]);
  // Clasp + gold button
  ctx.fillStyle = '#6E3E21';
  roundRectPath(ctx, 18, -12, 54, 34, 10);
  ctx.fill();
  ctx.fillStyle = '#F5C445';
  ctx.beginPath();
  ctx.arc(38, 5, 8, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

export function drawAnimatedChartCard(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  level: number,
  t: number,
  pu: number,
  th: ThemePalette,
  arabic: boolean,
): void {
  if (Math.abs(level) <= 0.02) return;
  const pop = easeOutBack(clamp(pu * 1.2, 0, 1));
  const positive = level >= 0;
  const mag = clamp(Math.abs(level), 0.1, 1);
  const accent = positive ? '#3AC77B' : '#EE4D4D';
  const cw = 290;
  const ch = 225;

  ctx.save();
  ctx.translate(x, y);
  ctx.scale(pop, pop);

  // Drop shadow & glassmorphic card
  ctx.shadowColor = hexToRgba(accent, 0.28);
  ctx.shadowBlur = 28;
  roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 24);
  ctx.fillStyle = th.light ? 'rgba(255,252,245,0.92)' : 'rgba(10,18,34,0.88)';
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = hexToRgba(accent, 0.65);
  ctx.lineWidth = 3;
  ctx.stroke();

  // Horizontal gridlines
  ctx.strokeStyle = hexToRgba(th.muted, 0.18);
  ctx.lineWidth = 1.5;
  for (let i = 0; i < 4; i++) {
    const gy = -ch / 2 + 54 + i * 38;
    ctx.beginPath();
    ctx.moveTo(-cw / 2 + 24, gy);
    ctx.lineTo(cw / 2 - 24, gy);
    ctx.stroke();
  }

  // Animated curve drawing smoothly
  const drawProg = clamp(0.15 + 0.85 * Math.min(1, mag * 0.65 + pu * 0.4), 0.1, 1);
  const px0 = -cw / 2 + 26;
  const px1 = cw / 2 - 26;
  const pyBase = ch / 2 - 30;
  const pyTop = -ch / 2 + 56;
  const samples = 24;
  const pts: Array<[number, number]> = [];
  for (let i = 0; i <= samples; i++) {
    const u = (i / samples) * drawProg;
    const xx = px0 + (px1 - px0) * u;
    const curve = positive ? Math.pow(u, 1.85) * mag : (1 - Math.pow(u, 1.35) * mag);
    const wave = Math.sin(u * Math.PI * 3 + t * 2.2) * 0.035;
    const yy = pyBase - clamp(curve + wave, 0.04, 0.96) * (pyBase - pyTop);
    pts.push([xx, yy]);
  }

  // Area fill underneath curve
  const ag = ctx.createLinearGradient(0, pyTop, 0, pyBase);
  ag.addColorStop(0, hexToRgba(accent, 0.42));
  ag.addColorStop(1, hexToRgba(accent, 0.02));
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pyBase);
  for (const [px, py] of pts) ctx.lineTo(px, py);
  ctx.lineTo(pts[pts.length - 1][0], pyBase);
  ctx.closePath();
  ctx.fillStyle = ag;
  ctx.fill();

  // Glowing stroke line
  ctx.strokeStyle = accent;
  ctx.lineWidth = 6;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  pts.forEach(([px, py], idx) => (idx === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py)));
  ctx.stroke();

  // Pulsing live dot at tip
  const [tipX, tipY] = pts[pts.length - 1];
  const rPulse = 12 + Math.sin(t * 5) * 4;
  ctx.fillStyle = hexToRgba(accent, 0.35);
  ctx.beginPath();
  ctx.arc(tipX, tipY, rPulse, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = '#FFFFFF';
  ctx.strokeStyle = accent;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.arc(tipX, tipY, 7, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Header label & animated percentage readout
  const pct = Math.round((positive ? 1 : -1) * mag * 100);
  const pctTxt = `${positive ? '+' : ''}${pct}%`;
  ctx.font = `900 28px Inter, Cairo, sans-serif`;
  ctx.textAlign = 'left';
  ctx.fillStyle = accent;
  ctx.fillText(pctTxt, -cw / 2 + 22, -ch / 2 + 36);

  ctx.font = `900 22px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
  ctx.textAlign = 'right';
  ctx.fillStyle = th.text;
  ctx.fillText(arabic ? 'نمو الأمان' : 'GROWTH', cw / 2 - 22, -ch / 2 + 35);

  ctx.restore();
}

export function drawLiquidJarAndGauge(
  ctx: CanvasRenderingContext2D,
  x: number,
  fill: number,
  t: number,
  th: ThemePalette,
  arabic: boolean,
): void {
  if (fill <= 0.02) return;
  const f = clamp(fill, 0, 1);
  const jw = 136;
  const jh = 188;
  const jx = x - jw / 2;
  const jy = GROUND_Y - jh;

  ctx.save();
  // Contact shadow
  ctx.fillStyle = 'rgba(0,0,0,0.34)';
  ctx.beginPath();
  ctx.ellipse(x, GROUND_Y + 4, 80, 14, 0, 0, Math.PI * 2);
  ctx.fill();

  // Glow halo behind full jar
  const halo = ctx.createRadialGradient(x, jy + jh / 2, 16, x, jy + jh / 2, 150);
  halo.addColorStop(0, hexToRgba('#F5C445', 0.25 * f));
  halo.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = halo;
  ctx.beginPath();
  ctx.arc(x, jy + jh / 2, 150, 0, Math.PI * 2);
  ctx.fill();

  // Glass interior clip with liquid gold wave
  ctx.save();
  roundRectPath(ctx, jx + 8, jy + 18, jw - 16, jh - 26, 26);
  ctx.clip();
  ctx.fillStyle = 'rgba(255,255,255,0.06)';
  ctx.fillRect(jx, jy, jw, jh);

  const liqH = (jh - 30) * f;
  const topY = GROUND_Y - 12 - liqH;
  const lg = ctx.createLinearGradient(0, topY, 0, GROUND_Y);
  lg.addColorStop(0, '#FFE066');
  lg.addColorStop(0.55, '#F5B928');
  lg.addColorStop(1, '#B87A14');
  ctx.fillStyle = lg;
  ctx.beginPath();
  ctx.moveTo(jx, GROUND_Y);
  for (let i = 0; i <= 20; i++) {
    const px = jx + (i / 20) * jw;
    const py = topY + Math.sin(t * 4.2 + i * 0.55) * 5;
    ctx.lineTo(px, py);
  }
  ctx.lineTo(jx + jw, GROUND_Y);
  ctx.closePath();
  ctx.fill();

  // Rising golden shimmer bubbles inside jar
  ctx.fillStyle = 'rgba(255,255,235,0.65)';
  for (let b = 0; b < 7; b++) {
    const bx = jx + 24 + ((b * 37) % (jw - 48)) + Math.sin(t * 2 + b) * 5;
    const by = GROUND_Y - 18 - ((t * 45 + b * 31) % Math.max(20, liqH));
    ctx.beginPath();
    ctx.arc(bx, by, 3.5 + (b % 3), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();

  // Glass outline + lid
  roundRectPath(ctx, jx + 8, jy + 18, jw - 16, jh - 26, 26);
  ctx.strokeStyle = 'rgba(220,238,255,0.8)';
  ctx.lineWidth = 4.5;
  ctx.stroke();
  roundRectPath(ctx, jx + 18, jy, jw - 36, 22, 9);
  ctx.fillStyle = '#D9B15F';
  ctx.fill();

  // Floating Donut Progress Gauge directly above the jar
  const gy = jy - 76;
  const gr = 44;
  ctx.fillStyle = th.light ? 'rgba(255,252,245,0.92)' : 'rgba(10,18,34,0.86)';
  ctx.beginPath();
  ctx.arc(x, gy, gr + 6, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = 'rgba(255,255,255,0.12)';
  ctx.lineWidth = 9;
  ctx.beginPath();
  ctx.arc(x, gy, gr - 2, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = f >= 0.9 ? '#3AC77B' : '#F5C445';
  ctx.lineWidth = 9;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.arc(x, gy, gr - 2, -Math.PI / 2, -Math.PI / 2 + f * Math.PI * 2);
  ctx.stroke();

  ctx.font = `900 24px Inter, Cairo, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = th.text;
  ctx.fillText(`${Math.round(f * 100)}%`, x, gy + 1);
  if (f >= 0.95) {
    drawSparkle(ctx, x + 54, gy - 34, 16 + Math.sin(t * 6) * 4, '#FFE066', 0.95);
    drawSparkle(ctx, x - 56, gy - 12, 12 + Math.cos(t * 5) * 3, '#3AC77B', 0.9);
  }
  ctx.font = `900 22px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
  ctx.fillStyle = '#3B2804';
  ctx.fillText(arabic ? 'صندوق' : 'SAVINGS', x, GROUND_Y - 38);
  ctx.restore();
}

export function drawGoldBars(
  ctx: CanvasRenderingContext2D,
  x: number,
  count: number,
  t: number,
  pu: number,
): void {
  const n = Math.min(12, Math.round(count));
  if (n <= 0) return;
  ctx.save();
  ctx.fillStyle = 'rgba(0,0,0,0.38)';
  ctx.beginPath();
  ctx.ellipse(x, GROUND_Y + 4, 108, 16, 0, 0, Math.PI * 2);
  ctx.fill();

  const cols = 3;
  const bw = 64;
  const bh = 28;
  for (let i = 0; i < n; i++) {
    const row = Math.floor(i / cols);
    const col = i % cols;
    const drop = easeOutBack(clamp((pu - i * 0.04) * 1.4, 0, 1));
    const bx = x + (col - 1) * (bw + 6) + (row % 2) * 14 - bw / 2;
    const targetY = GROUND_Y - bh - row * (bh + 3);
    const by = targetY - (1 - drop) * 90;

    const gg = ctx.createLinearGradient(bx, by, bx, by + bh);
    gg.addColorStop(0, '#FFF1A6');
    gg.addColorStop(0.42, '#F5C445');
    gg.addColorStop(1, '#A9700E');
    ctx.fillStyle = gg;
    ctx.strokeStyle = '#734A08';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(bx + 7, by);
    ctx.lineTo(bx + bw - 7, by);
    ctx.lineTo(bx + bw, by + bh);
    ctx.lineTo(bx, by + bh);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Animated glint sweep
    const shimmer = 0.5 + 0.5 * Math.sin(t * 3.8 + i * 0.8);
    if (shimmer > 0.82) {
      drawSparkle(ctx, bx + bw * 0.72, by + 6, 11 * ((shimmer - 0.82) / 0.18), '#FFFFFF', 0.95);
    }
  }
  ctx.restore();
}

export function drawCoinPile(
  ctx: CanvasRenderingContext2D,
  x: number,
  count: number,
  t: number,
): void {
  const n = Math.min(28, Math.round(count));
  if (n <= 0) return;
  ctx.save();
  for (let i = 0; i < n; i++) {
    const col = i % 5;
    const row = Math.floor(i / 5);
    const cx = x + (col - 2) * 20 + ((row % 2) - 0.5) * 6;
    const cy = GROUND_Y - 8 - row * 10;
    const g = ctx.createRadialGradient(cx - 5, cy - 3, 2, cx, cy, 18);
    g.addColorStop(0, '#FFF4B8');
    g.addColorStop(0.6, '#F5C445');
    g.addColorStop(1, '#B37A10');
    ctx.fillStyle = g;
    ctx.strokeStyle = '#7D5308';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.ellipse(cx, cy, 18, 7, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    if (i === n - 1 || (i % 7 === 0 && Math.sin(t * 3 + i) > 0.6)) {
      drawSparkle(ctx, cx + 6, cy - 6, 8, '#FFF7CC', 0.9);
    }
  }
  ctx.restore();
}

export function drawDebtBag(
  ctx: CanvasRenderingContext2D,
  x: number,
  size: number,
  t: number,
  arabic: boolean,
): void {
  if (size <= 0.04) return;
  const s = clamp(size, 0.25, 1.5);
  const pulse = 1 + 0.03 * Math.sin(t * 3.8);
  ctx.save();
  ctx.translate(x, GROUND_Y);
  ctx.scale(s * pulse, s * pulse);

  // Pulsing warning aura
  const aura = ctx.createRadialGradient(0, -68, 12, 0, -68, 110);
  aura.addColorStop(0, 'rgba(238,77,77,0.34)');
  aura.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = aura;
  ctx.beginPath();
  ctx.arc(0, -68, 110, 0, Math.PI * 2);
  ctx.fill();

  const sg = ctx.createRadialGradient(-18, -90, 12, 0, -65, 86);
  sg.addColorStop(0, '#F87171');
  sg.addColorStop(0.65, '#C82B2B');
  sg.addColorStop(1, '#7F1D1D');
  ctx.fillStyle = sg;
  ctx.beginPath();
  ctx.ellipse(0, -56, 62, 60, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(-24, -108);
  ctx.lineTo(-34, -138);
  ctx.lineTo(34, -138);
  ctx.lineTo(24, -108);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = '#F5C445';
  ctx.fillRect(-26, -116, 52, 8);

  ctx.font = `900 28px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = '#FFFFFF';
  ctx.fillText(arabic ? 'ديون' : 'DEBT', 0, -52);
  ctx.restore();
}

export function drawCoinTree(
  ctx: CanvasRenderingContext2D,
  x: number,
  growth: number,
  fruit: number,
  t: number,
): void {
  if (growth <= 0.02) return;
  const g = clamp(growth, 0.05, 1.15);
  const sway = Math.sin(t * 1.45) * 8 * g;
  ctx.save();

  // Terracotta pot
  ctx.fillStyle = '#B85A34';
  ctx.beginPath();
  ctx.moveTo(x - 36, GROUND_Y);
  ctx.lineTo(x + 36, GROUND_Y);
  ctx.lineTo(x + 48, GROUND_Y - 56);
  ctx.lineTo(x - 48, GROUND_Y - 56);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = '#924123';
  roundRectPath(ctx, x - 52, GROUND_Y - 64, 104, 14, 6);
  ctx.fill();

  const trunkH = 60 + 290 * g;
  const topX = x + sway;
  const topY = GROUND_Y - 58 - trunkH;

  // Curved trunk
  ctx.strokeStyle = '#6E472B';
  ctx.lineWidth = 10 + 18 * g;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(x, GROUND_Y - 58);
  ctx.quadraticCurveTo(x + sway * 0.4, GROUND_Y - 58 - trunkH * 0.5, topX, topY);
  ctx.stroke();

  if (g < 0.14) {
    // Sprout leaves
    ctx.fillStyle = '#3AC77B';
    ctx.beginPath();
    ctx.ellipse(topX - 18, topY, 20, 10, -0.5, 0, Math.PI * 2);
    ctx.ellipse(topX + 18, topY, 20, 10, 0.5, 0, Math.PI * 2);
    ctx.fill();
  } else {
    // Multi-layered lush glowing canopy
    const rMain = 55 + 95 * g;
    const cg = ctx.createRadialGradient(topX - 24, topY - 30, 18, topX, topY, rMain * 1.45);
    cg.addColorStop(0, '#5BE39A');
    cg.addColorStop(0.6, '#2EA063');
    cg.addColorStop(1, '#195E38');
    ctx.fillStyle = cg;
    for (const [ox, oy, rr] of [
      [-rMain * 0.55, 16, rMain * 0.65],
      [rMain * 0.55, 18, rMain * 0.62],
      [-rMain * 0.28, -rMain * 0.42, rMain * 0.66],
      [rMain * 0.30, -rMain * 0.38, rMain * 0.62],
      [0, -10, rMain * 0.85],
    ]) {
      ctx.beginPath();
      ctx.arc(topX + ox, topY + oy, rr, 0, Math.PI * 2);
      ctx.fill();
    }

    // Golden fruit coins pulsing on the canopy
    const nFruit = Math.min(14, Math.round(fruit));
    for (let i = 0; i < nFruit; i++) {
      const ang = (i / Math.max(1, nFruit)) * Math.PI * 2 + 0.4;
      const rad = rMain * (0.42 + (i % 2) * 0.24);
      const fx = topX + Math.cos(ang) * rad;
      const fy = topY - 6 + Math.sin(ang) * rad * 0.72;
      const pulse = 1 + 0.1 * Math.sin(t * 3.5 + i);
      ctx.fillStyle = '#F5C445';
      ctx.strokeStyle = '#925D0A';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(fx, fy, 13 * pulse, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FFF7CC';
      ctx.beginPath();
      ctx.arc(fx - 3, fy - 3, 4 * pulse, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.restore();
}

// ------------------------------------------------------------------ extended props (car, tv, hammock, phone, card, hourglass, bags, crowd)

export function drawCar(
  ctx: CanvasRenderingContext2D,
  x: number,
  owned: boolean,
  t: number,
): void {
  const cy = GROUND_Y - 6;
  const bounce = Math.sin(t * 6.5) * 1.6;
  ctx.save();
  ctx.translate(x, cy + bounce);

  // Soft contact shadow
  ctx.fillStyle = 'rgba(0,0,0,0.38)';
  ctx.beginPath();
  ctx.ellipse(0, 4, 108, 13, 0, 0, Math.PI * 2);
  ctx.fill();

  // Headlight glow beam
  const hg = ctx.createLinearGradient(88, -32, 210, -10);
  hg.addColorStop(0, 'rgba(255,244,175,0.42)');
  hg.addColorStop(1, 'rgba(255,244,175,0)');
  ctx.fillStyle = hg;
  ctx.beginPath();
  ctx.moveTo(88, -36);
  ctx.lineTo(205, -62);
  ctx.lineTo(205, 4);
  ctx.lineTo(88, -22);
  ctx.closePath();
  ctx.fill();

  // Body & cabin
  const cTop = owned ? '#5BE39A' : '#60A5FA';
  const cBot = owned ? '#1E7A48' : '#1E40AF';
  const bg = ctx.createLinearGradient(0, -82, 0, -16);
  bg.addColorStop(0, cTop);
  bg.addColorStop(1, cBot);
  ctx.fillStyle = bg;
  ctx.strokeStyle = '#0F172A';
  ctx.lineWidth = 3;
  roundRectPath(ctx, -96, -54, 192, 38, 14);
  ctx.fill();
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(-58, -52);
  ctx.lineTo(-34, -92);
  ctx.lineTo(42, -92);
  ctx.lineTo(66, -52);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Tinted windows
  ctx.fillStyle = 'rgba(220,242,255,0.72)';
  ctx.beginPath();
  ctx.moveTo(-46, -56);
  ctx.lineTo(-28, -84);
  ctx.lineTo(4, -84);
  ctx.lineTo(4, -56);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(12, -56);
  ctx.lineTo(12, -84);
  ctx.lineTo(36, -84);
  ctx.lineTo(54, -56);
  ctx.closePath();
  ctx.fill();

  // Wheels
  for (const wx of [-54, 54]) {
    ctx.fillStyle = '#18181B';
    ctx.beginPath();
    ctx.arc(wx, -16, 20, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#D4D4D8';
    ctx.beginPath();
    ctx.arc(wx, -16, 8, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

export function drawTV(
  ctx: CanvasRenderingContext2D,
  x: number,
  t: number,
): void {
  const y = GROUND_Y - 125;
  ctx.save();
  // Stand
  ctx.fillStyle = '#334155';
  roundRectPath(ctx, x - 36, GROUND_Y - 18, 72, 16, 6);
  ctx.fill();
  ctx.fillRect(x - 10, GROUND_Y - 65, 20, 52);

  // Ambient screen spill glow
  const flick = 0.25 + 0.14 * Math.sin(t * 7.5);
  const sg = ctx.createRadialGradient(x, y, 20, x, y, 165);
  sg.addColorStop(0, `rgba(96,195,255,${flick})`);
  sg.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = sg;
  ctx.beginPath();
  ctx.arc(x, y, 165, 0, Math.PI * 2);
  ctx.fill();

  // Bezel & screen
  roundRectPath(ctx, x - 86, y - 58, 172, 114, 14);
  ctx.fillStyle = '#0F172A';
  ctx.fill();
  ctx.strokeStyle = '#64748B';
  ctx.lineWidth = 4;
  ctx.stroke();

  const sc = ctx.createLinearGradient(x - 76, y - 48, x + 76, y + 48);
  sc.addColorStop(0, '#38BDF8');
  sc.addColorStop(1, '#6366F1');
  roundRectPath(ctx, x - 76, y - 48, 152, 94, 8);
  ctx.fillStyle = sc;
  ctx.fill();

  // Animated broadcast bars
  ctx.fillStyle = 'rgba(255,255,255,0.45)';
  for (let i = 0; i < 4; i++) {
    const bh = 18 + Math.abs(Math.sin(t * 4.5 + i * 1.1)) * 42;
    ctx.fillRect(x - 46 + i * 26, y + 32 - bh, 16, bh);
  }
  ctx.restore();
}

export function drawHammock(
  ctx: CanvasRenderingContext2D,
  treeX: number,
  anchorX: number,
  t: number,
): void {
  const sway = Math.sin(t * 1.55) * 14;
  const x0 = Math.min(treeX, anchorX) + 18;
  const x1 = Math.max(treeX, anchorX) - 18;
  const y0 = GROUND_Y - 155;
  const y1 = GROUND_Y - 135;
  const midX = (x0 + x1) / 2;
  const midY = GROUND_Y - 68 + sway * 0.45;
  ctx.save();
  // Anchor post
  ctx.strokeStyle = '#6E472B';
  ctx.lineWidth = 10;
  ctx.beginPath();
  ctx.moveTo(anchorX, GROUND_Y);
  ctx.lineTo(anchorX, y1 - 14);
  ctx.stroke();
  // Hammock ropes & fabric
  ctx.strokeStyle = '#D6C4A4';
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.quadraticCurveTo(midX, midY + 12, x1, y1);
  ctx.stroke();
  const hg = ctx.createLinearGradient(x0, midY - 16, x1, midY + 20);
  hg.addColorStop(0, '#F59E0B');
  hg.addColorStop(0.5, '#FDE68A');
  hg.addColorStop(1, '#10B981');
  ctx.fillStyle = hg;
  ctx.beginPath();
  ctx.moveTo(x0 + 18, y0 + 10);
  ctx.quadraticCurveTo(midX, midY + 28, x1 - 18, y1 + 8);
  ctx.quadraticCurveTo(midX, midY - 6, x0 + 18, y0 + 10);
  ctx.fill();
  ctx.restore();
}

export function drawPhoneProp(
  ctx: CanvasRenderingContext2D,
  x: number,
  t: number,
): void {
  const py = GROUND_Y - 190 + Math.sin(t * 2.8) * 6;
  ctx.save();
  roundRectPath(ctx, x - 34, py - 58, 68, 116, 14);
  ctx.fillStyle = '#0F172A';
  ctx.fill();
  ctx.strokeStyle = '#94A3B8';
  ctx.lineWidth = 4;
  ctx.stroke();
  const glow = 0.72 + 0.28 * Math.sin(t * 5);
  roundRectPath(ctx, x - 26, py - 46, 52, 86, 8);
  ctx.fillStyle = `rgba(56,189,248,${glow})`;
  ctx.fill();
  // Floating notification ping
  ctx.fillStyle = '#EF4444';
  ctx.beginPath();
  ctx.arc(x + 28, py - 48, 12 + Math.sin(t * 7) * 2.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

export function drawCreditCard(
  ctx: CanvasRenderingContext2D,
  x: number,
  kind: number | string,
  t: number,
  arabic: boolean,
): void {
  const isDebt = String(kind).toLowerCase() === 'debt';
  const y = GROUND_Y - 220 + Math.sin(t * 2.4) * 7;
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(Math.sin(t * 1.4) * 0.08);
  const cg = ctx.createLinearGradient(-68, -42, 68, 42);
  if (isDebt) {
    cg.addColorStop(0, '#F87171');
    cg.addColorStop(1, '#991B1B');
  } else {
    cg.addColorStop(0, '#FDE68A');
    cg.addColorStop(0.5, '#F59E0B');
    cg.addColorStop(1, '#92400E');
  }
  ctx.shadowColor = hexToRgba(isDebt ? '#EF4444' : '#F59E0B', 0.35);
  ctx.shadowBlur = 22;
  roundRectPath(ctx, -68, -42, 136, 84, 14);
  ctx.fillStyle = cg;
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.strokeStyle = '#FFFFFF';
  ctx.lineWidth = 2;
  ctx.stroke();
  // Gold EMV chip
  roundRectPath(ctx, -48, -10, 28, 22, 5);
  ctx.fillStyle = isDebt ? '#FDE68A' : '#1E293B';
  ctx.fill();
  ctx.font = `900 18px ${arabic ? 'Cairo' : 'Inter'}, sans-serif`;
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'right';
  ctx.fillText(isDebt ? (arabic ? 'قرض' : 'DEBT') : arabic ? 'ذهبية' : 'GOLD', 54, 24);
  ctx.restore();
}

export function drawHourglass(
  ctx: CanvasRenderingContext2D,
  x: number,
  t: number,
): void {
  const cy = GROUND_Y - 125;
  const u = (t * 0.32) % 1;
  ctx.save();
  ctx.translate(x, cy);
  // Frame caps
  ctx.fillStyle = '#D97706';
  roundRectPath(ctx, -46, -80, 92, 16, 6);
  ctx.fill();
  roundRectPath(ctx, -46, 64, 92, 16, 6);
  ctx.fill();
  // Glass outline
  ctx.strokeStyle = 'rgba(220,240,255,0.85)';
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(-36, -64);
  ctx.lineTo(36, -64);
  ctx.lineTo(6, 0);
  ctx.lineTo(36, 64);
  ctx.lineTo(-36, 64);
  ctx.lineTo(-6, 0);
  ctx.closePath();
  ctx.stroke();
  // Top draining sand
  const topH = (1 - u) * 52;
  ctx.fillStyle = '#F5C445';
  ctx.beginPath();
  ctx.moveTo(-28 * (1 - u), -topH - 4);
  ctx.lineTo(28 * (1 - u), -topH - 4);
  ctx.lineTo(4, -2);
  ctx.lineTo(-4, -2);
  ctx.closePath();
  ctx.fill();
  // Falling golden stream
  ctx.strokeStyle = '#FDE047';
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(0, -2);
  ctx.lineTo(0, 62);
  ctx.stroke();
  // Bottom growing sand
  const botH = 8 + u * 48;
  ctx.beginPath();
  ctx.moveTo(-30 * (0.35 + 0.65 * u), 62);
  ctx.lineTo(30 * (0.35 + 0.65 * u), 62);
  ctx.lineTo(0, 62 - botH);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

export function drawShoppingBags(
  ctx: CanvasRenderingContext2D,
  x: number,
  count: number,
  t: number,
): void {
  const n = Math.min(5, Math.round(count));
  if (n <= 0) return;
  const cols = ['#EC4899', '#8B5CF6', '#F97316', '#06B6D4', '#EF4444'];
  ctx.save();
  for (let i = 0; i < n; i++) {
    const bx = x + (i - (n - 1) / 2) * 38;
    const bob = Math.sin(t * 2.4 + i) * 3;
    const by = GROUND_Y - 62 + bob;
    ctx.strokeStyle = '#FAF5EB';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(bx, by, 14, Math.PI, 0);
    ctx.stroke();
    roundRectPath(ctx, bx - 22, by, 44, 58, 8);
    ctx.fillStyle = cols[i % cols.length];
    ctx.fill();
    ctx.strokeStyle = '#0F172A';
    ctx.lineWidth = 2.5;
    ctx.stroke();
  }
  ctx.restore();
}

export function drawCrowd(
  ctx: CanvasRenderingContext2D,
  centerX: number,
  count: number,
  t: number,
): void {
  const n = Math.min(6, Math.round(count));
  if (n <= 0) return;
  ctx.save();
  for (let i = 0; i < n; i++) {
    const spread = (i - (n - 1) / 2) * 68;
    const gx = centerX + spread;
    const bounce = Math.abs(Math.sin(t * 5.8 + i * 1.15)) * 16;
    ctx.globalAlpha = 0.56;
    ctx.fillStyle = '#64748B';
    ctx.beginPath();
    ctx.arc(gx, GROUND_Y - 196 - bounce, 20, 0, Math.PI * 2);
    ctx.fill();
    roundRectPath(ctx, gx - 16, GROUND_Y - 172 - bounce, 32, 92, 12);
    ctx.fill();
    // Raised dancing arms
    ctx.strokeStyle = '#64748B';
    ctx.lineWidth = 9;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(gx - 14, GROUND_Y - 154 - bounce);
    ctx.lineTo(gx - 32, GROUND_Y - 198 - bounce - Math.sin(t * 7 + i) * 14);
    ctx.moveTo(gx + 14, GROUND_Y - 154 - bounce);
    ctx.lineTo(gx + 32, GROUND_Y - 198 - bounce + Math.sin(t * 7 + i) * 14);
    ctx.stroke();
  }
  ctx.restore();
}
