import type {ThemePalette} from '../../theme';
import type {FlowType} from '../../types';
import {clamp, drawSparkle, easeOutCubic, hexToRgba, roundRectPath} from './motionHelpers';
import {GROUND_Y} from './drawStage';

export interface ActorParams {
  x: number;
  face: number;
  pose: string;
  expr: string;
  tone: string;
  sign?: string;
  signc?: string;
  t: number;
  th: ThemePalette;
  arabic: boolean;
  mouthAmp?: number;
}

export function drawActor(ctx: CanvasRenderingContext2D, p: ActorParams): void {
  const {x, face, pose, expr, tone, t, th} = p;
  const f = face >= 0 ? 1 : -1;
  const breath = Math.sin(t * 2.6 + x * 0.01) * 3.2;
  const bob = pose === 'dance' ? Math.abs(Math.sin(t * 6.5)) * -18 : pose === 'cheer' ? Math.abs(Math.sin(t * 5.2)) * -12 : breath * 0.45;
  const blink = (t * 0.9 + x * 0.003) % 4.2 > 4.02;

  ctx.save();
  // Grounded soft contact shadow
  const shW = 54 - bob * 0.5;
  ctx.fillStyle = th.light ? 'rgba(0,0,0,0.18)' : 'rgba(0,0,0,0.44)';
  ctx.beginPath();
  ctx.ellipse(x, GROUND_Y + 4, shW, 11, 0, 0, Math.PI * 2);
  ctx.fill();

  // Subtle rim aura behind hero
  const aura = ctx.createRadialGradient(x, GROUND_Y - 175 + bob, 12, x, GROUND_Y - 175 + bob, 155);
  aura.addColorStop(0, hexToRgba(th.actorRim, 0.28));
  aura.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = aura;
  ctx.beginPath();
  ctx.arc(x, GROUND_Y - 175 + bob, 155, 0, Math.PI * 2);
  ctx.fill();

  ctx.translate(x, GROUND_Y + bob);
  const strokeCol = tone;
  ctx.strokeStyle = strokeCol;
  ctx.fillStyle = strokeCol;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Pose joint offsets
  const hipY = -104;
  const shoulderY = -206 + breath;
  const headY = -256 + breath;

  let lLegX = -22;
  let rLegX = 22;
  if (pose === 'walk' || pose === 'dance') {
    const sw = Math.sin(t * (pose === 'dance' ? 6.5 : 4.5)) * 22;
    lLegX = -18 + sw;
    rLegX = 18 - sw;
  } else if (pose === 'sad' || pose === 'beg') {
    lLegX = -16;
    rLegX = 16;
  }

  let lHand: [number, number] = [-42, -138 + breath];
  let rHand: [number, number] = [f * 46, -138 + breath];
  let lean = 0;

  if (pose === 'cheer') {
    lHand = [-58, -280 + Math.sin(t * 7) * 10];
    rHand = [58, -280 - Math.sin(t * 7) * 10];
  } else if (pose === 'think') {
    lHand = [-38, -142];
    rHand = [f * 18, -236 + breath];
  } else if (pose === 'give' || pose === 'tend') {
    lHand = [-34, -144];
    rHand = [f * 78, -182 + Math.sin(t * 3.1) * 7];
  } else if (pose === 'plant') {
    lean = f * 0.14;
    lHand = [f * 42, -110];
    rHand = [f * 68, -92];
  } else if (pose === 'sad' || pose === 'beg') {
    lean = f * 0.12;
    lHand = [-30, -146];
    rHand = [f * 36, -150];
  } else if (pose === 'dance') {
    lHand = [-64, -220 + Math.sin(t * 6.5) * 32];
    rHand = [64, -220 - Math.sin(t * 6.5) * 32];
  } else if (pose === 'phone') {
    rHand = [f * 38, -210];
  } else if (pose === 'toss') {
    rHand = [f * 58, -255 + Math.sin(t * 6) * 18];
  }

  ctx.save();
  ctx.rotate(lean);

  // Legs
  ctx.lineWidth = 17;
  ctx.beginPath();
  ctx.moveTo(-10, hipY);
  ctx.lineTo(lLegX, -6);
  ctx.moveTo(10, hipY);
  ctx.lineTo(rLegX, -6);
  ctx.stroke();

  // Torso (capsule silhouette)
  ctx.lineWidth = 24;
  ctx.beginPath();
  ctx.moveTo(0, shoulderY + 12);
  ctx.lineTo(0, hipY - 6);
  ctx.stroke();

  // Arms
  ctx.lineWidth = 14;
  ctx.beginPath();
  ctx.moveTo(-12, shoulderY + 14);
  ctx.lineTo(lHand[0], lHand[1]);
  ctx.moveTo(12, shoulderY + 14);
  ctx.lineTo(rHand[0], rHand[1]);
  ctx.stroke();

  // Head with subtle shading
  ctx.fillStyle = strokeCol;
  ctx.beginPath();
  ctx.arc(0, headY, 37, 0, Math.PI * 2);
  ctx.fill();

  // Subtle rim edge on head
  ctx.strokeStyle = hexToRgba(th.accent, th.light ? 0.35 : 0.45);
  ctx.lineWidth = 2.5;
  ctx.stroke();

  // Expressive face (with optional real-audio RMS lip-sync!)
  drawExpression(ctx, f * 8, headY, expr, f, blink, th.light ? '#F8F5EE' : '#151822', p.mouthAmp);

  ctx.restore();
  ctx.restore();

  // Floating sign pill cleanly below feet
  if (p.sign) {
    const scol = p.signc === 'red' ? '#EE4D4D' : p.signc === 'green' ? '#3AC77B' : p.signc === 'cyan' ? '#3CD8E6' : th.accent;
    ctx.save();
    ctx.font = `900 26px ${p.arabic ? 'Cairo' : 'Inter'}, sans-serif`;
    const tw = ctx.measureText(p.sign).width;
    const pw = Math.max(150, tw + 48);
    const ph = 48;
    const py = GROUND_Y + 42;
    roundRectPath(ctx, x - pw / 2, py - ph / 2, pw, ph, 24);
    ctx.fillStyle = th.pillBg;
    ctx.fill();
    ctx.strokeStyle = scol;
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.direction = p.arabic ? 'rtl' : 'ltr';
    ctx.fillStyle = th.light ? '#1C1E26' : '#F6F8FC';
    ctx.fillText(p.sign, x, py + 1);
    ctx.restore();
  }
}

function drawExpression(
  ctx: CanvasRenderingContext2D,
  ex: number,
  ey: number,
  expr: string,
  f: number,
  blink: boolean,
  ink: string,
  mouthAmp?: number,
): void {
  ctx.save();
  ctx.fillStyle = ink;
  ctx.strokeStyle = ink;
  ctx.lineWidth = 3.6;
  ctx.lineCap = 'round';

  // Eyes
  const eyeY = ey - 5;
  if (blink) {
    ctx.beginPath();
    ctx.moveTo(ex - 14, eyeY);
    ctx.lineTo(ex - 5, eyeY);
    ctx.moveTo(ex + 5, eyeY);
    ctx.lineTo(ex + 14, eyeY);
    ctx.stroke();
  } else if (expr === 'shock') {
    ctx.beginPath();
    ctx.arc(ex - 9, eyeY, 5.5, 0, Math.PI * 2);
    ctx.arc(ex + 9, eyeY, 5.5, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.arc(ex - 9, eyeY, 4.2, 0, Math.PI * 2);
    ctx.arc(ex + 9, eyeY, 4.2, 0, Math.PI * 2);
    ctx.fill();
  }

  // Eyebrows
  if (expr === 'worried' || expr === 'sad') {
    ctx.beginPath();
    ctx.moveTo(ex - 15, eyeY - 12);
    ctx.lineTo(ex - 5, eyeY - 17);
    ctx.moveTo(ex + 5, eyeY - 17);
    ctx.lineTo(ex + 15, eyeY - 12);
    ctx.stroke();
  } else if (expr === 'confident') {
    ctx.beginPath();
    ctx.moveTo(ex - 15, eyeY - 15);
    ctx.lineTo(ex - 4, eyeY - 12);
    ctx.moveTo(ex + 4, eyeY - 13);
    ctx.lineTo(ex + 15, eyeY - 17);
    ctx.stroke();
  } else if (expr === 'think') {
    ctx.beginPath();
    ctx.moveTo(ex - 15, eyeY - 13);
    ctx.lineTo(ex - 4, eyeY - 13);
    ctx.moveTo(ex + 4, eyeY - 17);
    ctx.lineTo(ex + 15, eyeY - 14);
    ctx.stroke();
  }

  // Mouth (animated RMS lip-sync when speaking audio is active!)
  const my = ey + 13;
  if (typeof mouthAmp === 'number' && mouthAmp > 0.08) {
    const openH = 3.2 + clamp(mouthAmp, 0, 1) * 9.5;
    const openW = 7.0 + clamp(mouthAmp, 0, 1) * 5.0;
    ctx.fillStyle = ink;
    ctx.beginPath();
    ctx.ellipse(ex, my + 1, openW, openH, 0, 0, Math.PI * 2);
    ctx.fill();
    if (openH > 5.5) {
      ctx.fillStyle = '#E05A6D';
      ctx.beginPath();
      ctx.ellipse(ex, my + openH * 0.35, openW * 0.52, openH * 0.32, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
    return;
  }
  ctx.beginPath();
  if (expr === 'happy' || expr === 'confident') {
    ctx.arc(ex, my - 4, 11, 0.2, Math.PI - 0.2);
    ctx.stroke();
  } else if (expr === 'sad' || expr === 'worried') {
    ctx.arc(ex, my + 8, 9, Math.PI + 0.35, -0.35);
    ctx.stroke();
  } else if (expr === 'shock') {
    ctx.arc(ex, my + 1, 6, 0, Math.PI * 2);
    ctx.stroke();
  } else if (expr === 'think') {
    ctx.moveTo(ex - 7, my);
    ctx.lineTo(ex + 6 * f, my - 2);
    ctx.stroke();
  } else {
    ctx.moveTo(ex - 7, my);
    ctx.lineTo(ex + 7, my);
    ctx.stroke();
  }
  ctx.restore();
}

export function drawCoinFlow(
  ctx: CanvasRenderingContext2D,
  flow: FlowType,
  x: number,
  face: number,
  targetX: number,
  t: number,
): void {
  if (!flow || flow === 'none') return;
  const n = 7;
  const period = 1.65;
  ctx.save();
  for (let i = 0; i < n; i++) {
    const u = ((t + (i * period) / n) % period) / period;
    let cx = x;
    let cy = GROUND_Y - 180;
    let alpha = Math.sin(u * Math.PI);
    let r = 13;

    if (flow === 'payday') {
      cx = x + face * 55 + Math.sin(i * 1.9) * 28;
      cy = GROUND_Y - 560 + easeOutCubic(u) * 390;
    } else if (flow === 'save') {
      const sx = x + face * 48;
      const sy = GROUND_Y - 180;
      const ex = targetX;
      const ey = GROUND_Y - 185;
      cx = sx + (ex - sx) * u;
      cy = sy + (ey - sy) * u - Math.sin(u * Math.PI) * 195;
      // Glowing trail dots behind flying coin
      if (u > 0.12) {
        for (let k = 1; k <= 3; k++) {
          const tu = clamp(u - k * 0.045, 0, 1);
          const tx = sx + (ex - sx) * tu;
          const ty = sy + (ey - sy) * tu - Math.sin(tu * Math.PI) * 195;
          ctx.fillStyle = hexToRgba('#F5C445', 0.32 * (1 - k * 0.25));
          ctx.beginPath();
          ctx.arc(tx, ty, 8 - k * 1.5, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (u > 0.88) {
        drawSparkle(ctx, ex, ey, 16 * ((u - 0.88) / 0.12), '#FFE066', 1 - (u - 0.88) / 0.12);
      }
    } else if (flow === 'spend') {
      cx = x + face * 35 + Math.sin(i * 2.4) * 95 * u;
      cy = GROUND_Y - 180 - u * 310;
      alpha = 1 - u;
      r = 12 * (1 - u * 0.4);
    } else if (flow === 'harvest') {
      const sx = targetX;
      const sy = GROUND_Y - 380;
      const ex = x + 90;
      const ey = GROUND_Y - 40;
      cx = sx + (ex - sx) * u;
      cy = sy + (ey - sy) * u - Math.sin(u * Math.PI) * 85;
    }

    if (alpha <= 0.04) continue;
    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);
    const cg = ctx.createRadialGradient(cx - 3, cy - 3, 2, cx, cy, r);
    cg.addColorStop(0, '#FFF6BE');
    cg.addColorStop(0.58, '#F5C445');
    cg.addColorStop(1, '#B37A10');
    ctx.fillStyle = cg;
    ctx.strokeStyle = '#7A4F06';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }
  ctx.restore();
}
