import {clamp, drawSparkle, hexToRgba, roundRectPath} from '../mony/motionHelpers';

export const SK_W = 1080;
export const SK_H = 1920;
export const SK_FLOOR = 1480;

export function drawStickmanSceneBg(
  ctx: CanvasRenderingContext2D,
  scene: string,
  t: number,
  sign?: string,
  props?: string[],
): void {
  const s = (scene || 'plain').toLowerCase();
  if (s === 'cafe' || s === 'restaurant') {
    const wall = ctx.createLinearGradient(0, 0, 0, 1180);
    wall.addColorStop(0, s === 'cafe' ? '#F3E5D0' : '#3E2228');
    wall.addColorStop(1, s === 'cafe' ? '#E5CFAF' : '#26141A');
    ctx.fillStyle = wall;
    ctx.fillRect(0, 0, SK_W, 1180);

    // Wainscoting + wooden floor
    ctx.fillStyle = s === 'cafe' ? '#8C5835' : '#4E2A22';
    ctx.fillRect(0, 960, SK_W, 240);
    const fl = ctx.createLinearGradient(0, 1200, 0, SK_H);
    fl.addColorStop(0, s === 'cafe' ? '#C49263' : '#6A3B2E');
    fl.addColorStop(1, s === 'cafe' ? '#9B6B40' : '#3D2019');
    ctx.fillStyle = fl;
    ctx.fillRect(0, 1200, SK_W, SK_H - 1200);
    ctx.strokeStyle = 'rgba(0,0,0,0.12)';
    ctx.lineWidth = 2;
    for (let x = 90; x < SK_W; x += 140) {
      ctx.beginPath();
      ctx.moveTo(x, 1200);
      ctx.lineTo(x + (x - SK_W / 2) * 0.25, SK_H);
      ctx.stroke();
    }

    // Menu board + framed art
    roundRectPath(ctx, 110, 440, 420, 380, 14);
    ctx.fillStyle = '#232730';
    ctx.fill();
    ctx.strokeStyle = '#5C3A21';
    ctx.lineWidth = 12;
    ctx.stroke();
    ctx.fillStyle = 'rgba(245,238,220,0.75)';
    for (let i = 0; i < 4; i++) {
      roundRectPath(ctx, 165, 515 + i * 68, 280 - (i % 2) * 70, 12, 6);
      ctx.fill();
    }
    roundRectPath(ctx, 645, 495, 310, 290, 10);
    ctx.fillStyle = '#FAF4E8';
    ctx.fill();
    ctx.strokeStyle = '#A66C3E';
    ctx.lineWidth = 16;
    ctx.stroke();
    ctx.fillStyle = '#7A4824';
    ctx.beginPath();
    ctx.arc(800, 650, 62, 0, Math.PI * 2);
    ctx.fill();

    // Gently swaying pendant lamps with warm glowing cones
    for (const lx of [260, 820]) {
      const sway = Math.sin(t * 1.15 + lx * 0.01) * 10;
      ctx.strokeStyle = '#2B211A';
      ctx.lineWidth = 5;
      ctx.beginPath();
      ctx.moveTo(lx, 0);
      ctx.lineTo(lx + sway, 400);
      ctx.stroke();
      const lg = ctx.createRadialGradient(lx + sway, 420, 14, lx + sway, 520, 320);
      lg.addColorStop(0, 'rgba(255,220,130,0.34)');
      lg.addColorStop(1, 'rgba(255,220,130,0)');
      ctx.fillStyle = lg;
      ctx.beginPath();
      ctx.arc(lx + sway, 490, 320, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#2B211A';
      ctx.beginPath();
      ctx.moveTo(lx + sway - 28, 392);
      ctx.lineTo(lx + sway + 28, 392);
      ctx.lineTo(lx + sway + 68, 444);
      ctx.lineTo(lx + sway - 68, 444);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = '#FFF2B2';
      ctx.beginPath();
      ctx.ellipse(lx + sway, 444, 24, 9, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    // Counter on right
    ctx.fillStyle = '#6B3E22';
    ctx.fillRect(580, 1110, 460, 300);
    ctx.fillStyle = '#8F5936';
    ctx.fillRect(560, 1090, 500, 32);
  } else if (s === 'office') {
    const bg = ctx.createLinearGradient(0, 0, 0, 1200);
    bg.addColorStop(0, '#DCE7F3');
    bg.addColorStop(1, '#BDD0E4');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, SK_W, 1200);
    ctx.fillStyle = '#8FA0B5';
    ctx.fillRect(0, 1200, SK_W, SK_H - 1200);
    // Clipped city window with animated clouds
    ctx.save();
    roundRectPath(ctx, 130, 340, 440, 420, 14);
    ctx.clip();
    const sky = ctx.createLinearGradient(130, 340, 130, 760);
    sky.addColorStop(0, '#5FA8D3');
    sky.addColorStop(1, '#BEE9E8');
    ctx.fillStyle = sky;
    ctx.fillRect(130, 340, 440, 420);
    ctx.fillStyle = 'rgba(255,255,255,0.75)';
    const cx = 140 + ((t * 18) % 520);
    ctx.beginPath();
    ctx.ellipse(cx, 440, 68, 26, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#4B6584';
    ctx.fillRect(180, 610, 80, 160);
    ctx.fillRect(280, 540, 90, 230);
    ctx.fillRect(400, 590, 100, 180);
    ctx.restore();
    roundRectPath(ctx, 130, 340, 440, 420, 14);
    ctx.strokeStyle = '#34495E';
    ctx.lineWidth = 10;
    ctx.stroke();
    // Ticking wall clock
    ctx.fillStyle = '#FFFFFF';
    ctx.strokeStyle = '#2C3E50';
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.arc(820, 450, 76, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(820, 450);
    ctx.lineTo(820 + Math.sin(t * 1.1) * 52, 450 - Math.cos(t * 1.1) * 52);
    ctx.stroke();
  } else if (s === 'park') {
    const sky = ctx.createLinearGradient(0, 0, 0, 1180);
    sky.addColorStop(0, '#4FA3E3');
    sky.addColorStop(1, '#BCE6FA');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, SK_W, 1180);
    // Warm sun + drifting clouds
    const sg = ctx.createRadialGradient(880, 270, 20, 880, 270, 180);
    sg.addColorStop(0, '#FFF5B8');
    sg.addColorStop(0.5, 'rgba(255,230,120,0.45)');
    sg.addColorStop(1, 'rgba(255,230,120,0)');
    ctx.fillStyle = sg;
    ctx.beginPath();
    ctx.arc(880, 270, 180, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,0.88)';
    for (let i = 0; i < 3; i++) {
      const cx = ((i * 390 + t * (16 + i * 5)) % (SK_W + 240)) - 120;
      const cy = 260 + i * 95;
      ctx.beginPath();
      ctx.ellipse(cx, cy, 88, 34, 0, 0, Math.PI * 2);
      ctx.ellipse(cx + 42, cy - 18, 56, 28, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = '#4B9B4E';
    ctx.fillRect(0, 1140, SK_W, SK_H - 1140);
    // Swaying trees
    for (const tx of [140, 940]) {
      const sway = Math.sin(t * 1.4 + tx) * 8;
      ctx.fillStyle = '#6E472B';
      ctx.fillRect(tx - 24, 880, 48, 300);
      ctx.fillStyle = '#2E7D32';
      ctx.beginPath();
      ctx.arc(tx + sway, 820, 128, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (s === 'jail') {
    ctx.fillStyle = '#2E3440';
    ctx.fillRect(0, 0, SK_W, 1200);
    ctx.fillStyle = '#1E222A';
    ctx.fillRect(0, 1200, SK_W, SK_H - 1200);
    // Iron bars + dramatic spotlight shaft
    const beam = ctx.createLinearGradient(0, 0, 0, 1500);
    beam.addColorStop(0, 'rgba(180,220,255,0.16)');
    beam.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = beam;
    ctx.beginPath();
    ctx.moveTo(220, 0);
    ctx.lineTo(740, 0);
    ctx.lineTo(980, 1500);
    ctx.lineTo(80, 1500);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = '#161920';
    for (let x = 80; x < SK_W; x += 130) {
      ctx.fillRect(x, 0, 22, 1200);
    }
    if ((props ?? []).includes('hole')) {
      ctx.fillStyle = '#0A0D12';
      ctx.beginPath();
      ctx.ellipse(540, 980, 145, 195, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  } else {
    // home / school / clinic / plain clean studio gradient
    const colA = s === 'clinic' ? '#EBF5F8' : s === 'school' ? '#EDF2E4' : '#F3EEE4';
    const colB = s === 'clinic' ? '#CFE5EC' : s === 'school' ? '#D6DFC8' : '#DDD4C3';
    const bg = ctx.createLinearGradient(0, 0, 0, 1200);
    bg.addColorStop(0, colA);
    bg.addColorStop(1, colB);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, SK_W, 1200);
    ctx.fillStyle = s === 'clinic' ? '#BFD6DE' : '#BAA991';
    ctx.fillRect(0, 1200, SK_W, SK_H - 1200);
    if (s === 'clinic') {
      // Scrolling ECG monitor wave
      roundRectPath(ctx, 640, 420, 320, 200, 18);
      ctx.fillStyle = '#0F1F26';
      ctx.fill();
      ctx.strokeStyle = '#3AC77B';
      ctx.lineWidth = 4;
      ctx.beginPath();
      for (let i = 0; i < 60; i++) {
        const px = 665 + i * 4.5;
        const phase = (i * 0.28 - t * 3.5) % (Math.PI * 2);
        const spike = Math.abs(Math.sin(phase)) > 0.96 ? -52 : Math.sin(phase) * 8;
        if (i === 0) ctx.moveTo(px, 520 + spike);
        else ctx.lineTo(px, 520 + spike);
      }
      ctx.stroke();
    }
  }

  // Optional wall sign
  if (sign) {
    ctx.save();
    roundRectPath(ctx, 340, 240, 400, 86, 18);
    ctx.fillStyle = '#1E293B';
    ctx.fill();
    ctx.strokeStyle = '#F5C445';
    ctx.lineWidth = 5;
    ctx.stroke();
    ctx.font = '900 38px Cairo, Inter, sans-serif';
    ctx.direction = /[\u0600-\u06FF]/.test(sign) ? 'rtl' : 'ltr';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(sign, 540, 285);
    ctx.restore();
  }
}

export function drawStickmanCharacter(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  scale: number,
  facing: number,
  shirt: string,
  pants: string,
  headCol: string,
  face: string,
  pose: string,
  prop: string | null | undefined,
  mark: string | undefined,
  talking: boolean,
  t: number,
  mouthAmp?: number,
): void {
  const f = facing >= 0 ? 1 : -1;
  const breath = Math.sin(t * 2.8 + x * 0.01) * 4;
  const blink = (t * 0.85 + x * 0.002) % 4.0 > 3.84;

  ctx.save();
  // Grounded contact shadow
  ctx.fillStyle = 'rgba(0,0,0,0.28)';
  ctx.beginPath();
  ctx.ellipse(x, y + 6, 86 * scale, 18 * scale, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.translate(x, y);
  ctx.scale(scale, scale);

  const hipY = -165;
  const shY = -335 + breath;
  const headY = -445 + breath;

  // Legs
  ctx.fillStyle = pants;
  ctx.strokeStyle = '#111827';
  ctx.lineWidth = 7;
  ctx.lineJoin = 'round';
  for (const [lx, skew] of [
    [-28, -10],
    [28, 10],
  ]) {
    ctx.beginPath();
    ctx.moveTo(lx - 22, hipY);
    ctx.lineTo(lx + 22, hipY);
    ctx.lineTo(lx + 18 + skew, -8);
    ctx.lineTo(lx - 18 + skew, -8);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#18181B';
    ctx.beginPath();
    ctx.ellipse(lx + skew + f * 12, -2, 34, 15, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = pants;
  }

  // Torso with vertical shading
  const tg = ctx.createLinearGradient(-56, shY, 56, hipY);
  tg.addColorStop(0, shirt);
  tg.addColorStop(1, hexToRgba('#000000', 0.25));
  roundRectPath(ctx, -58, shY, 116, hipY - shY + 14, 24);
  ctx.fillStyle = shirt;
  ctx.fill();
  ctx.fillStyle = hexToRgba('#FFFFFF', 0.14);
  roundRectPath(ctx, -52, shY + 6, 38, hipY - shY, 16);
  ctx.fill();
  roundRectPath(ctx, -58, shY, 116, hipY - shY + 14, 24);
  ctx.strokeStyle = '#111827';
  ctx.lineWidth = 7;
  ctx.stroke();

  // Arms based on pose
  let rHand: [number, number] = [f * 84, -220 + breath];
  let lHand: [number, number] = [-f * 76, -220 + breath];
  if (pose === 'point') rHand = [f * 165, -315 + Math.sin(t * 5) * 8];
  else if (pose === 'wave') rHand = [f * 122 + Math.sin(t * 10) * 18, -420];
  else if (pose === 'up') {
    rHand = [f * 98, -445 + Math.sin(t * 6) * 8];
    lHand = [-f * 98, -445 - Math.sin(t * 6) * 8];
  } else if (pose === 'shrug') {
    rHand = [f * 116, -295];
    lHand = [-f * 116, -295];
  } else if (pose === 'think' || pose === 'facepalm') rHand = [f * 28, -405];

  const drawArm = (sx: number, sy: number, hx: number, hy: number, bendDir = 1) => {
    // 2-bone articulated arm curve with natural elbow bend
    const mx = (sx + hx) * 0.5;
    const my = (sy + hy) * 0.5;
    const dx = hx - sx;
    const dy = hy - sy;
    const len = Math.max(1, Math.hypot(dx, dy));
    const ex = mx + (-dy / len) * 18 * bendDir;
    const ey = my + (dx / len) * 18 * bendDir;

    ctx.strokeStyle = '#111827';
    ctx.lineWidth = 22;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.quadraticCurveTo(ex, ey, hx, hy);
    ctx.stroke();

    ctx.strokeStyle = shirt;
    ctx.lineWidth = 10;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.quadraticCurveTo(ex, ey, hx, hy);
    ctx.stroke();

    ctx.fillStyle = '#FFFFFF';
    ctx.strokeStyle = '#111827';
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.arc(hx, hy, 20, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  };
  drawArm(-f * 50, shY + 26, lHand[0], lHand[1], -f);
  drawArm(f * 50, shY + 26, rHand[0], rHand[1], f);

  // Handheld animated props
  if (prop === 'phone') {
    ctx.save();
    ctx.translate(rHand[0], rHand[1] - 24);
    roundRectPath(ctx, -18, -32, 36, 58, 7);
    ctx.fillStyle = '#0F172A';
    ctx.fill();
    ctx.fillStyle = `rgba(96,195,255,${0.75 + 0.25 * Math.sin(t * 6)})`;
    roundRectPath(ctx, -13, -24, 26, 40, 4);
    ctx.fill();
    ctx.restore();
  } else if (prop === 'coffee') {
    ctx.save();
    ctx.translate(rHand[0], rHand[1] - 20);
    ctx.fillStyle = '#FAF6EF';
    ctx.strokeStyle = '#111827';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(-18, -26);
    ctx.lineTo(18, -26);
    ctx.lineTo(14, 22);
    ctx.lineTo(-14, 22);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#8C5229';
    ctx.fillRect(-16, -6, 32, 14);
    // Animated rising steam wisps!
    ctx.strokeStyle = 'rgba(255,255,255,0.68)';
    ctx.lineWidth = 3.5;
    for (let s = 0; s < 2; s++) {
      const sy = -36 - ((t * 36 + s * 18) % 38);
      ctx.globalAlpha = clamp(1 - (-36 - sy) / 38, 0, 0.7);
      ctx.beginPath();
      ctx.arc(-6 + s * 12 + Math.sin(t * 4 + s) * 4, sy, 5, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Head
  ctx.fillStyle = headCol;
  ctx.strokeStyle = '#111827';
  ctx.lineWidth = 8;
  ctx.beginPath();
  ctx.arc(0, headY, 82, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Eyes & animated mouth
  const ex = f * 12;
  const ey = headY - 8;
  ctx.fillStyle = '#111827';
  ctx.strokeStyle = '#111827';
  ctx.lineWidth = 6;
  if (blink) {
    ctx.beginPath();
    ctx.moveTo(ex - 36, ey);
    ctx.lineTo(ex - 12, ey);
    ctx.moveTo(ex + 12, ey);
    ctx.lineTo(ex + 36, ey);
    ctx.stroke();
  } else if (face === 'shock') {
    for (const ox of [-22, 22]) {
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(ex + ox, ey, 17, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#111827';
      ctx.beginPath();
      ctx.arc(ex + ox + f * 3, ey, 6, 0, Math.PI * 2);
      ctx.fill();
    }
  } else {
    ctx.beginPath();
    ctx.arc(ex - 20, ey, 8, 0, Math.PI * 2);
    ctx.arc(ex + 20, ey, 8, 0, Math.PI * 2);
    ctx.fill();
  }

  // Eyebrows
  if (face === 'smug') {
    ctx.beginPath();
    ctx.moveTo(ex - 34, ey - 22);
    ctx.lineTo(ex - 10, ey - 20);
    ctx.moveTo(ex + 8, ey - 32);
    ctx.lineTo(ex + 34, ey - 24);
    ctx.stroke();
  } else if (face === 'angry') {
    ctx.beginPath();
    ctx.moveTo(ex - 34, ey - 28);
    ctx.lineTo(ex - 8, ey - 16);
    ctx.moveTo(ex + 8, ey - 16);
    ctx.lineTo(ex + 34, ey - 28);
    ctx.stroke();
  }

  // Talking animated mouth (uses real audio RMS envelope when provided!)
  const my = headY + 28;
  const openH = talking
    ? mouthAmp !== undefined
      ? 4 + clamp(mouthAmp, 0, 1) * 22
      : 8 + Math.abs(Math.sin(t * 18)) * 16
    : 0;
  ctx.beginPath();
  if (face === 'shock' || (talking && openH > 12)) {
    ctx.fillStyle = '#7F1D1D';
    ctx.ellipse(ex, my, 18, Math.max(10, openH), 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (face === 'happy' || face === 'smug') {
    ctx.arc(ex, my - 10, 22, 0.2, Math.PI - 0.2);
    ctx.stroke();
  } else if (face === 'sad' || face === 'scared') {
    ctx.arc(ex, my + 16, 18, Math.PI + 0.3, -0.3);
    ctx.stroke();
  } else {
    ctx.moveTo(ex - 16, my);
    ctx.lineTo(ex + 16, my);
    ctx.stroke();
  }

  // Comic reaction mark above head
  if (mark === 'sparkle') {
    drawSparkle(ctx, f * 96, headY - 76, 26 + Math.sin(t * 8) * 6, '#FFD54F', 0.96);
  } else if (mark === '!' || mark === '?' || mark === '؟') {
    const bounce = Math.sin(t * 10) * 6;
    ctx.font = '900 72px Cairo, Inter, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.strokeStyle = '#111827';
    ctx.lineWidth = 10;
    ctx.strokeText(mark, f * 92, headY - 82 + bounce);
    ctx.fillStyle = mark === '!' ? '#FF5252' : '#FFD54F';
    ctx.fillText(mark, f * 92, headY - 82 + bounce);
  } else if (mark === 'sweat') {
    const dy = (t * 45) % 24;
    ctx.fillStyle = '#38BDF8';
    ctx.beginPath();
    ctx.moveTo(-f * 68, headY - 28 + dy);
    ctx.quadraticCurveTo(-f * 80, headY - 6 + dy, -f * 68, headY + 2 + dy);
    ctx.quadraticCurveTo(-f * 56, headY - 6 + dy, -f * 68, headY - 28 + dy);
    ctx.fill();
  }

  ctx.restore();
}
