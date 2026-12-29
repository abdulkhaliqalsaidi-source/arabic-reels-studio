import type {ThemePalette} from '../../theme';
import type {StageName} from '../../types';
import {clamp, drawFilmGrain, drawVolumetricShaft, hexToRgba, roundRectPath, seededRand} from './motionHelpers';

export const STAGE_W = 1080;
export const STAGE_H = 1920;
export const GROUND_Y = 1240;

interface DustParticle {
  x: number;
  y: number;
  r: number;
  vx: number;
  vy: number;
  phase: number;
  gold: boolean;
}

const DUST: DustParticle[] = (() => {
  const rnd = seededRand(20261228);
  const items: DustParticle[] = [];
  for (let i = 0; i < 48; i++) {
    items.push({
      x: rnd() * STAGE_W,
      y: 120 + rnd() * (STAGE_H - 280),
      r: 1.5 + rnd() * 3.8,
      vx: (rnd() - 0.5) * 14,
      vy: -8 - rnd() * 18,
      phase: rnd() * Math.PI * 2,
      gold: rnd() > 0.38,
    });
  }
  return items;
})();

export function drawAtmosphericBackdrop(
  ctx: CanvasRenderingContext2D,
  th: ThemePalette,
  stage: StageName,
  t: number,
  lights: Record<string, number>,
): void {
  // Base vertical gradient
  const bg = ctx.createLinearGradient(0, 0, 0, GROUND_Y);
  bg.addColorStop(0, th.bgTop);
  bg.addColorStop(1, th.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, STAGE_W, GROUND_Y);

  // Subtle ambient breathing glows
  const gx1 = STAGE_W * 0.25 + Math.sin(t * 0.45) * 55;
  const gy1 = 420 + Math.cos(t * 0.32) * 35;
  const g1 = ctx.createRadialGradient(gx1, gy1, 20, gx1, gy1, 560);
  g1.addColorStop(0, th.glowA);
  g1.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g1;
  ctx.fillRect(0, 0, STAGE_W, STAGE_H);

  const gx2 = STAGE_W * 0.78 + Math.cos(t * 0.38) * 50;
  const gy2 = 760 + Math.sin(t * 0.41) * 40;
  const g2 = ctx.createRadialGradient(gx2, gy2, 20, gx2, gy2, 520);
  g2.addColorStop(0, th.glowB);
  g2.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g2;
  ctx.fillRect(0, 0, STAGE_W, STAGE_H);

  // Moving subtle architectural grid
  if (th.grid) {
    ctx.save();
    ctx.strokeStyle = th.grid;
    ctx.lineWidth = 1.2;
    const step = 60;
    const shiftX = (t * 6) % step;
    const shiftY = (t * 4) % step;
    for (let x = -step + shiftX; x < STAGE_W + step; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, GROUND_Y);
      ctx.stroke();
    }
    for (let y = -step + shiftY; y < GROUND_Y + step; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(STAGE_W, y);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Floor plane with subtle reflective perspective lines
  const fg = ctx.createLinearGradient(0, GROUND_Y, 0, STAGE_H);
  fg.addColorStop(0, th.floorTop);
  fg.addColorStop(0.28, th.floorBottom);
  fg.addColorStop(1, th.bgTop);
  ctx.fillStyle = fg;
  ctx.fillRect(0, GROUND_Y, STAGE_W, STAGE_H - GROUND_Y);

  ctx.save();
  ctx.strokeStyle = hexToRgba(th.line, th.light ? 0.22 : 0.16);
  ctx.lineWidth = 1.2;
  const vpX = STAGE_W / 2;
  const vpY = GROUND_Y - 140;
  for (let i = -7; i <= 7; i++) {
    const bx = vpX + i * 165;
    ctx.beginPath();
    ctx.moveTo(vpX + (bx - vpX) * 0.4, GROUND_Y);
    ctx.lineTo(bx * 1.45 - vpX * 0.45, STAGE_H);
    ctx.stroke();
  }
  ctx.restore();

  // Stage architecture
  if (stage === 'bank') drawBankStage(ctx, th, t);
  else if (stage === 'office') drawOfficeStage(ctx, th, t);
  else if (stage === 'houses') drawHousesStage(ctx, th, t, lights);
  else if (stage === 'street') drawStreetStage(ctx, th, t, lights);
  else if (stage === 'split') drawSplitStage(ctx, th, t);

  // Crisp glowing horizon line + subtle floor specular reflection band
  const hg = ctx.createLinearGradient(0, 0, STAGE_W, 0);
  hg.addColorStop(0, hexToRgba(th.line, 0.2));
  hg.addColorStop(0.5, hexToRgba(th.accent, th.light ? 0.55 : 0.78));
  hg.addColorStop(1, hexToRgba(th.line, 0.2));
  ctx.fillStyle = hg;
  ctx.fillRect(0, GROUND_Y - 2, STAGE_W, 4);

  const floorRef = ctx.createLinearGradient(0, GROUND_Y, 0, GROUND_Y + 260);
  floorRef.addColorStop(0, hexToRgba(th.accent, th.light ? 0.08 : 0.16));
  floorRef.addColorStop(0.45, hexToRgba(th.struct, th.light ? 0.03 : 0.06));
  floorRef.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = floorRef;
  ctx.fillRect(0, GROUND_Y + 2, STAGE_W, 260);

  // Subtle moving sheen sweep along polished studio floor
  const sweepX = (((t * 140) % (STAGE_W + 520)) - 260);
  const shG = ctx.createLinearGradient(sweepX - 180, GROUND_Y, sweepX + 180, GROUND_Y + 140);
  shG.addColorStop(0, 'rgba(255,255,255,0)');
  shG.addColorStop(0.5, hexToRgba('#FFFFFF', th.light ? 0.09 : 0.06));
  shG.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = shG;
  ctx.fillRect(0, GROUND_Y + 2, STAGE_W, 220);

  // Volumetric angled cinema god-ray atmosphere
  drawVolumetricShaft(ctx, STAGE_W * 0.16, 0, 55, 290, GROUND_Y + 80, th.accent, th.light ? 0.055 : 0.085, 210);
  drawVolumetricShaft(ctx, STAGE_W * 0.84, 0, 45, 240, GROUND_Y + 60, '#3CD8E6', th.light ? 0.03 : 0.065, -180);

  // Dynamic spotlights / cones
  const spotMain = lights.spot ?? 0.5;
  if (spotMain > 0.02) {
    drawSpotCone(ctx, 540, 180, 70, 320, GROUND_Y + 40, th.accent, spotMain * (th.light ? 0.14 : 0.24));
  }
  const spotL = lights.spotL ?? 0;
  if (spotL > 0.02) {
    drawSpotCone(ctx, 290, 620, 40, 220, GROUND_Y + 30, '#EE4D4D', spotL * 0.24);
  }
  const spotR = lights.spotR ?? 0;
  if (spotR > 0.02) {
    drawSpotCone(ctx, 790, 620, 40, 220, GROUND_Y + 30, '#3AC77B', spotR * 0.24);
  }
  const disco = lights.disco ?? 0;
  if (disco > 0.02) {
    const colors = ['#EC5BA6', '#3CD8E6', '#F5C445'];
    for (let i = 0; i < 3; i++) {
      const sweep = Math.sin(t * (1.8 + i * 0.55) + i * 2.1) * 140;
      drawSpotCone(ctx, 220 + i * 85, 100, 16, 150, GROUND_Y, colors[i], disco * 0.18, sweep);
    }
  }

  // Floating ambient bokeh particles
  ctx.save();
  for (const p of DUST) {
    const px = ((p.x + p.vx * t) % STAGE_W + STAGE_W) % STAGE_W;
    const py = ((p.y + p.vy * t - 120) % (STAGE_H - 220) + (STAGE_H - 220)) % (STAGE_H - 220) + 120;
    const twinkle = 0.3 + 0.7 * Math.pow(0.5 + 0.5 * Math.sin(t * 1.9 + p.phase), 2);
    const col = p.gold ? th.accent : '#3CD8E6';
    const rg = ctx.createRadialGradient(px, py, 0, px, py, p.r * 3.2);
    rg.addColorStop(0, hexToRgba(col, twinkle * (th.light ? 0.25 : 0.45)));
    rg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rg;
    ctx.beginPath();
    ctx.arc(px, py, p.r * 3.2, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();

  // Organic film grain polish
  drawFilmGrain(ctx, STAGE_W, STAGE_H, t, th.light ? 0.022 : 0.032);
}

function drawSpotCone(
  ctx: CanvasRenderingContext2D,
  ax: number,
  ay: number,
  topHalf: number,
  botHalf: number,
  by: number,
  color: string,
  strength: number,
  offsetX = 0,
): void {
  ctx.save();
  const grad = ctx.createLinearGradient(ax, ay, ax + offsetX, by);
  grad.addColorStop(0, hexToRgba(color, strength * 1.15));
  grad.addColorStop(0.65, hexToRgba(color, strength * 0.42));
  grad.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.moveTo(ax - topHalf, ay);
  ctx.lineTo(ax + topHalf, ay);
  ctx.lineTo(ax + offsetX + botHalf, by);
  ctx.lineTo(ax + offsetX - botHalf, by);
  ctx.closePath();
  ctx.fill();

  // Floor pool reflection
  const pool = ctx.createRadialGradient(ax + offsetX, by - 25, 10, ax + offsetX, by - 25, botHalf * 0.85);
  pool.addColorStop(0, hexToRgba(color, strength * 0.65));
  pool.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = pool;
  ctx.beginPath();
  ctx.ellipse(ax + offsetX, by - 25, botHalf * 0.85, 36, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawBankStage(ctx: CanvasRenderingContext2D, th: ThemePalette, t: number): void {
  ctx.save();
  const pulse = 0.72 + 0.28 * Math.sin(t * 2.1);

  // Subtle monumental glow behind bank pediment
  const halo = ctx.createRadialGradient(540, 740, 40, 540, 740, 420);
  halo.addColorStop(0, hexToRgba(th.struct, th.light ? 0.14 : 0.2));
  halo.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = halo;
  ctx.fillRect(0, 320, STAGE_W, GROUND_Y - 320);

  // Roof pediment with sleek gradient fill
  const pg = ctx.createLinearGradient(0, 490, 0, 620);
  pg.addColorStop(0, hexToRgba(th.struct, th.light ? 0.18 : 0.26));
  pg.addColorStop(1, th.structFill);
  ctx.fillStyle = pg;
  ctx.strokeStyle = th.struct;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(95, 616);
  ctx.lineTo(540, 478);
  ctx.lineTo(985, 616);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Cornice frieze
  roundRectPath(ctx, 110, 616, 860, 36, 6);
  ctx.fillStyle = th.structFill;
  ctx.fill();
  ctx.stroke();

  // 4 fluted pillars with highlights
  for (const px of [165, 375, 650, 860]) {
    const cg = ctx.createLinearGradient(px, 0, px + 54, 0);
    cg.addColorStop(0, hexToRgba(th.struct, 0.28));
    cg.addColorStop(0.5, th.structFill);
    cg.addColorStop(1, hexToRgba(th.struct, 0.14));
    ctx.fillStyle = cg;
    ctx.fillRect(px, 652, 54, GROUND_Y - 652);
    ctx.strokeStyle = hexToRgba(th.struct, 0.85);
    ctx.lineWidth = 3.5;
    ctx.strokeRect(px, 652, 54, GROUND_Y - 652);
  }

  // Vault arch + slowly rotating lock ring
  ctx.save();
  roundRectPath(ctx, 445, GROUND_Y - 360, 190, 360, 95);
  ctx.fillStyle = hexToRgba(th.bgTop, 0.88);
  ctx.fill();
  ctx.strokeStyle = hexToRgba(th.accent, 0.55 * pulse + 0.25);
  ctx.lineWidth = 4.5;
  ctx.stroke();

  ctx.translate(540, GROUND_Y - 175);
  ctx.rotate(t * 0.28);
  ctx.strokeStyle = hexToRgba(th.accent, 0.65);
  ctx.lineWidth = 4;
  ctx.setLineDash([12, 10]);
  ctx.beginPath();
  ctx.arc(0, 0, 48, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * 14, Math.sin(a) * 14);
    ctx.lineTo(Math.cos(a) * 38, Math.sin(a) * 38);
    ctx.stroke();
  }
  ctx.restore();
  ctx.restore();
}

function drawStreetStage(
  ctx: CanvasRenderingContext2D,
  th: ThemePalette,
  t: number,
  lights: Record<string, number>,
): void {
  ctx.save();
  const moon = lights.moon ?? 0.6;
  if (moon > 0.05) {
    const mx = 190;
    const my = 470;
    const mg = ctx.createRadialGradient(mx, my, 10, mx, my, 150);
    mg.addColorStop(0, hexToRgba('#F6E9BA', 0.38 * moon));
    mg.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = mg;
    ctx.beginPath();
    ctx.arc(mx, my, 150, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = hexToRgba('#FFF4CC', 0.92 * moon);
    ctx.beginPath();
    ctx.arc(mx, my, 46, 0, Math.PI * 2);
    ctx.fill();
  }

  // Lamp post on right
  ctx.strokeStyle = th.struct;
  ctx.lineWidth = 10;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(930, GROUND_Y);
  ctx.lineTo(930, 560);
  ctx.lineTo(860, 545);
  ctx.stroke();
  const lampOn = lights.lamp ?? 1;
  if (lampOn > 0.05) {
    drawSpotCone(ctx, 855, 558, 18, 250, GROUND_Y + 25, '#FFD978', 0.24 * lampOn);
    ctx.fillStyle = '#FFF3C4';
    ctx.beginPath();
    ctx.ellipse(855, 556, 26, 10, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Soft city skyline silhouettes in background
  ctx.fillStyle = hexToRgba(th.struct, th.light ? 0.14 : 0.16);
  const towers = [
    [30, 960, 120],
    [165, 860, 110],
    [290, 920, 100],
    [680, 900, 110],
    [805, 830, 95],
  ];
  for (const [bx, by, bw] of towers) {
    ctx.fillRect(bx, by, bw, GROUND_Y - by);
  }
  // Subtle twinkling skyline windows
  ctx.fillStyle = hexToRgba('#FFD978', 0.35 + 0.15 * Math.sin(t * 1.4));
  for (let i = 0; i < 6; i++) {
    ctx.fillRect(190 + (i % 2) * 34, 900 + Math.floor(i / 2) * 44, 14, 18);
  }
  ctx.restore();
}

function drawHousesStage(
  ctx: CanvasRenderingContext2D,
  th: ThemePalette,
  t: number,
  lights: Record<string, number>,
): void {
  const drawOne = (x0: number, x1: number, tint: string, on: number) => {
    const top = GROUND_Y - 480;
    const mid = (x0 + x1) / 2;
    ctx.save();
    roundRectPath(ctx, x0, top, x1 - x0, GROUND_Y - top, 8);
    ctx.fillStyle = th.structFill;
    ctx.fill();
    ctx.strokeStyle = th.struct;
    ctx.lineWidth = 6;
    ctx.stroke();

    // Pitched roof
    ctx.beginPath();
    ctx.moveTo(x0 - 28, top + 4);
    ctx.lineTo(mid, top - 120);
    ctx.lineTo(x1 + 28, top + 4);
    ctx.closePath();
    ctx.fillStyle = hexToRgba(th.struct, 0.25);
    ctx.fill();
    ctx.stroke();

    // Window
    roundRectPath(ctx, x0 + 38, top + 72, 92, 92, 8);
    ctx.fillStyle = hexToRgba(tint, 0.16 * on + 0.04);
    ctx.fill();
    ctx.stroke();

    // Hanging ceiling bulb glow
    ctx.strokeStyle = th.struct;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(mid, top + 6);
    ctx.lineTo(mid, top + 52);
    ctx.stroke();
    ctx.fillStyle = hexToRgba(tint, 0.9 * on);
    ctx.beginPath();
    ctx.arc(mid, top + 58, 12, 0, Math.PI * 2);
    ctx.fill();
    if (on > 0.05) {
      const pulse = 0.92 + 0.08 * Math.sin(t * 2.5);
      drawSpotCone(ctx, mid, top + 62, 14, 175, GROUND_Y, tint, 0.18 * on * pulse);
    }
    ctx.restore();
  };
  drawOne(54, 514, '#F87171', lights.spotL ?? 0.8);
  drawOne(566, 1026, '#4ADE80', lights.spotR ?? 0.9);
}

function drawOfficeStage(ctx: CanvasRenderingContext2D, th: ThemePalette, t: number): void {
  ctx.save();
  // Window with animated twilight sky
  const wx = 110;
  const wy = 540;
  const sky = ctx.createLinearGradient(wx, wy, wx, wy + 300);
  sky.addColorStop(0, '#1D3557');
  sky.addColorStop(1, '#457B9D');
  roundRectPath(ctx, wx, wy, 300, 300, 12);
  ctx.fillStyle = sky;
  ctx.fill();
  ctx.strokeStyle = th.struct;
  ctx.lineWidth = 6;
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(wx + 150, wy);
  ctx.lineTo(wx + 150, wy + 300);
  ctx.moveTo(wx, wy + 150);
  ctx.lineTo(wx + 300, wy + 150);
  ctx.stroke();

  // Animated wall clock
  const cx = 845;
  const cy = 625;
  ctx.fillStyle = th.structFill;
  ctx.beginPath();
  ctx.arc(cx, cy, 66, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  const minA = t * 0.9;
  const hrA = t * 0.12 - 0.8;
  ctx.strokeStyle = th.accent;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.sin(hrA) * 32, cy - Math.cos(hrA) * 32);
  ctx.stroke();
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.sin(minA) * 48, cy - Math.cos(minA) * 48);
  ctx.stroke();
  ctx.restore();
}

function drawSplitStage(ctx: CanvasRenderingContext2D, th: ThemePalette, t: number): void {
  ctx.save();
  ctx.fillStyle = th.light ? 'rgba(238,77,77,0.09)' : 'rgba(238,77,77,0.12)';
  ctx.fillRect(0, 440, STAGE_W / 2, GROUND_Y - 440);
  ctx.fillStyle = th.light ? 'rgba(58,199,123,0.10)' : 'rgba(58,199,123,0.12)';
  ctx.fillRect(STAGE_W / 2, 440, STAGE_W / 2, GROUND_Y - 440);

  const glow = 0.55 + 0.45 * Math.sin(t * 2.8);
  ctx.strokeStyle = hexToRgba(th.accent, 0.55 + glow * 0.3);
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(STAGE_W / 2, 440);
  ctx.lineTo(STAGE_W / 2, GROUND_Y);
  ctx.stroke();
  ctx.restore();
}

export function drawStormAndLightning(
  ctx: CanvasRenderingContext2D,
  storm: number,
  lightning: boolean,
  lt: number,
  t: number,
): void {
  if (storm <= 0.02) return;
  ctx.save();
  const a = clamp(storm, 0, 1);

  // Dark storm cloud hovering on the left side
  const cx = 290 + Math.sin(t * 0.9) * 14;
  const cy = 540;
  ctx.globalAlpha = a * 0.92;
  ctx.fillStyle = '#2A3346';
  for (const [ox, oy, r] of [
    [-95, 18, 56],
    [-40, -18, 72],
    [35, -8, 66],
    [98, 20, 52],
    [0, 26, 60],
  ]) {
    ctx.beginPath();
    ctx.arc(cx + ox, cy + oy, r, 0, Math.PI * 2);
    ctx.fill();
  }

  // Diagonal rain streaks
  ctx.strokeStyle = 'rgba(148,198,255,0.65)';
  ctx.lineWidth = 2.6;
  ctx.lineCap = 'round';
  for (let i = 0; i < 34; i++) {
    const rx = 140 + ((i * 53 + t * 180) % 320);
    const ry = 590 + ((i * 97 + t * 760) % (GROUND_Y - 600));
    ctx.beginPath();
    ctx.moveTo(rx, ry);
    ctx.lineTo(rx - 14, ry + 38);
    ctx.stroke();
  }

  // Lightning bolt flash at start of beat
  if (lightning && lt > 0.25 && lt < 0.72) {
    const flash = Math.max(0, 1 - Math.abs(lt - 0.36) / 0.14);
    ctx.globalAlpha = flash * 0.9;
    ctx.strokeStyle = '#FFF5B8';
    ctx.lineWidth = 9;
    ctx.beginPath();
    ctx.moveTo(cx + 12, cy + 48);
    ctx.lineTo(cx - 24, cy + 190);
    ctx.lineTo(cx + 18, cy + 210);
    ctx.lineTo(cx - 32, cy + 380);
    ctx.stroke();

    ctx.globalAlpha = flash * 0.22;
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, STAGE_W, STAGE_H);
  }
  ctx.restore();
}
