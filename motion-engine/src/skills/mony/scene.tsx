import {Audio, makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {getTheme, hasArabic} from '../../theme';
import type {FlowType, MonyBeat, MonyProps, MonySideState, MonyStorySpec} from '../../types';
import {drawActor, drawCoinFlow} from './drawActor';
import {
  drawAnimatedChartCard,
  drawBills,
  drawCar,
  drawCoinPile,
  drawCoinTree,
  drawCreditCard,
  drawCrowd,
  drawDebtBag,
  drawGoldBars,
  drawHammock,
  drawHourglass,
  drawLiquidJarAndGauge,
  drawPhoneProp,
  drawShoppingBags,
  drawTV,
  drawWallet,
} from './drawProps';
import {drawAtmosphericBackdrop, drawStormAndLightning, GROUND_Y, STAGE_H, STAGE_W} from './drawStage';
import {drawBeatOverlays, drawEndCard} from './drawTextAndHud';
import {clamp, easeSmooth, lerp} from './motionHelpers';

const NUM_KEYS: Array<keyof MonyProps> = ['tree', 'fruit', 'pile', 'bars', 'jar', 'debt', 'bills', 'bags', 'chart', 'wallet'];

function numVal(obj: Record<string, unknown> | undefined, k: string, fallback = 0): number {
  const v = obj?.[k];
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback;
}

class MonyCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: MonyStorySpec;
  private readonly beats: MonyBeat[];
  private readonly endBeats: number;
  private readonly cardDur: number;

  public constructor(getTime: () => number, spec: MonyStorySpec, beats: MonyBeat[], endBeats: number, cardDur: number) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.beats = beats;
    this.endBeats = endBeats;
    this.cardDur = cardDur;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const th = getTheme(spec.theme);
    const stage = spec.stage ?? 'street';
    const isAr = Boolean(spec._ar) || hasArabic(spec.handle);

    // Center Revideo coords & scale cleanly to any render resolution (540x960 or 1080x1920)
    const size = this.view().size();
    ctx.save();
    ctx.scale(size.x / STAGE_W, size.y / STAGE_H);
    ctx.translate(-STAGE_W / 2, -STAGE_H / 2);

    if (this.cardDur > 0 && t >= this.endBeats) {
      drawEndCard(ctx, spec, t - this.endBeats, t, th);
      ctx.restore();
      return;
    }

    // Active beat lookup
    let i = 0;
    while (i + 1 < this.beats.length && (this.beats[i + 1].t0 ?? 0) <= t) {
      i++;
    }
    const cur = this.beats[i] ?? {dur: 4};
    const prev = i > 0 ? this.beats[i - 1] : cur;
    const lt = Math.max(0, t - (cur.t0 ?? 0));
    const u = easeSmooth(lt / Math.max(0.1, cur.ease ?? 1.05));

    // Smooth camera transform (zoom + subtle continuous push-in + focus pan + shake)
    const camZoom = lerp(cur.cam?.zoom ?? 1, (cur.cam?.zoom ?? 1) + (cur.cam?.push ?? 0.035), clamp(lt / Math.max(0.5, cur.dur), 0, 1));
    const focus = cur.cam?.focus ?? 'center';
    const targetPanX = focus === 'left' ? 140 : focus === 'right' ? -140 : 0;
    let shakeX = 0;
    let shakeY = 0;
    if ((cur.shake || cur.cam?.shake) && lt < 0.45) {
      const mag = (1 - lt / 0.45) * 14;
      shakeX = Math.sin(t * 78) * mag;
      shakeY = Math.cos(t * 64) * mag;
    }

    // Interpolated lighting
    const lights: Record<string, number> = {};
    const keys = new Set([...Object.keys(prev.lights ?? {}), ...Object.keys(cur.lights ?? {})]);
    for (const k of keys) {
      lights[k] = lerp(prev.lights?.[k] ?? 0, cur.lights?.[k] ?? 0, u);
    }

    ctx.save();
    ctx.translate(STAGE_W / 2 + shakeX, STAGE_H / 2 + shakeY);
    ctx.scale(camZoom, camZoom);
    ctx.translate(-STAGE_W / 2 + targetPanX * 0.25, -STAGE_H / 2);

    drawAtmosphericBackdrop(ctx, th, stage, t, lights);

    // Draw storm behind actors if active
    const storm = lerp(prev.storm ?? 0, cur.storm ?? 0, u);
    drawStormAndLightning(ctx, storm, Boolean(cur.lightning), lt, t);

    // Pass 1: background props (trees, bills, debt sacks) behind actors so heroes are never occluded
    const sides = (['left', 'right'] as const).map((sideKey) => {
      const ps: MonySideState = prev[sideKey] ?? {};
      const cs: MonySideState = cur[sideKey] ?? {};
      const x = lerp(ps.x ?? (sideKey === 'left' ? 290 : 790), cs.x ?? (sideKey === 'left' ? 290 : 790), u);
      const face = cs.face ?? (sideKey === 'left' ? 1 : -1);
      const at = cs.at ?? {};
      const vals: Record<string, number> = {};
      for (const k of NUM_KEYS) {
        vals[k] = lerp(numVal(ps.props as Record<string, unknown>, k), numVal(cs.props as Record<string, unknown>, k), u);
      }
      return {sideKey, cs, x, face, at, vals};
    });

    // Party crowd silhouettes bouncing behind spender when cur.crowd > 0
    const crowdN = lerp(prev.crowd ?? 0, cur.crowd ?? 0, u);
    if (crowdN > 0.25) {
      const leftX = lerp(prev.left?.x ?? 290, cur.left?.x ?? 290, u);
      drawCrowd(ctx, leftX, crowdN, t);
    }

    for (const s of sides) {
      if (s.cs.show === false) continue;
      if (s.vals.tree > 0.02) {
        const tx = s.x + (s.at.tree ?? -150);
        drawCoinTree(ctx, tx, s.vals.tree, s.vals.fruit, t);
        if (s.cs.props?.hammock) drawHammock(ctx, tx, s.x + 85, t);
      }
      if (Math.abs(s.vals.chart) > 0.02) drawAnimatedChartCard(ctx, s.x + (s.at.chart ?? 185), GROUND_Y - 305, s.vals.chart, t, easeSmooth(lt / 0.65), th, isAr);
      if (s.vals.bills > 0.05) drawBills(ctx, s.x + (s.at.bills ?? -160), s.vals.bills, t, isAr, th);
      if (s.cs.props?.tv) drawTV(ctx, s.x + (s.at.tv ?? -165), t);
      if (s.cs.props?.car) drawCar(ctx, s.x + (s.at.car ?? -160), String(s.cs.props.car).toLowerCase() === 'owned', t);
      if (s.cs.props?.hourglass) drawHourglass(ctx, s.x + (s.at.hourglass ?? -145), t);
    }

    // Pass 2: foreground props, living heroes, and coin particle flows
    for (const s of sides) {
      if (s.cs.show === false) continue;
      if (s.vals.debt > 0.04) drawDebtBag(ctx, s.x + (s.at.debt ?? -125), s.vals.debt, t, isAr);
      if (s.vals.jar > 0.02) drawLiquidJarAndGauge(ctx, s.x + (s.at.jar ?? 165), s.vals.jar, t, th, isAr);
      if (s.vals.wallet > 0.02) drawWallet(ctx, s.x + (s.at.wallet ?? -175), s.vals.wallet, t, th);
      if (s.vals.bags > 0.2) drawShoppingBags(ctx, s.x + (s.at.bags ?? 115), s.vals.bags, t);
      if (s.cs.props?.phone) drawPhoneProp(ctx, s.x + (s.at.phone ?? 140), t);
      if (s.cs.props?.card) drawCreditCard(ctx, s.x + (s.at.card ?? -130), s.cs.props.card, t, isAr);
      if (s.vals.pile > 0.2) drawCoinPile(ctx, s.x + (s.at.pile ?? 110), s.vals.pile, t);
      if (s.vals.bars > 0.2) drawGoldBars(ctx, s.x + (s.at.bars ?? 185), s.vals.bars, t, easeSmooth(lt / 0.65));

      drawActor(ctx, {
        x: s.x,
        face: s.face,
        pose: s.cs.pose ?? 'stand',
        expr: s.cs.expr ?? 'none',
        tone: s.cs.tone ?? th.actor,
        sign: s.cs.sign,
        signc: s.cs.signc,
        t,
        th,
        arabic: isAr,
      });

      const flow: FlowType = s.cs.flow ?? 'none';
      const targetX =
        flow === 'save'
          ? s.x + (s.vals.jar > 0.02 ? (s.at.jar ?? 165) : s.vals.pile > 0.2 ? (s.at.pile ?? 110) : (s.at.tree ?? -150))
          : s.x + (s.at.tree ?? -150);
      drawCoinFlow(ctx, flow, s.x, s.face, targetX, t);
    }

    ctx.restore(); // end camera transform

    // Soft top & bottom subtle vignette so transparent Arabic text pops effortlessly
    const topV = ctx.createLinearGradient(0, 0, 0, 340);
    topV.addColorStop(0, th.light ? 'rgba(248,243,233,0.72)' : 'rgba(4,7,14,0.72)');
    topV.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = topV;
    ctx.fillRect(0, 0, STAGE_W, 340);

    const botV = ctx.createLinearGradient(0, STAGE_H - 490, 0, STAGE_H);
    botV.addColorStop(0, 'rgba(0,0,0,0)');
    botV.addColorStop(1, th.light ? 'rgba(232,222,204,0.82)' : 'rgba(4,7,14,0.86)');
    ctx.fillStyle = botV;
    ctx.fillRect(0, STAGE_H - 490, STAGE_W, 490);

    drawBeatOverlays(ctx, spec, cur, lt, t, th);

    ctx.restore();
  }
}

export default makeScene2D('mony-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    lang: 'ar',
    theme: 'blueprint',
    stage: 'bank',
    beats: [
      {
        dur: 4,
        tag: 'موشن جرافيكس مالي',
        title: ['ابدأ ^صندوقك^ اليوم'],
        say: 'هذه معاينة محرك الموشن جرافيكس الجديد.',
        right: {x: 500, pose: 'cheer', expr: 'happy', flow: 'save', props: {jar: 0.85, chart: 0.9, bars: 6}},
      },
    ],
  } as MonyStorySpec)();
  const audioUrl = scene.variables.get('audioUrl', '')();

  // Wait for custom Arabic fonts in headless Chromium
  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }

  const beats = rawSpec._states ?? rawSpec.beats ?? [];
  let acc = 0;
  const timedBeats = beats.map((b) => {
    const out = {...b, t0: b.t0 ?? acc};
    acc = (out.t0 ?? 0) + (out.dur ?? 3.5);
    return out;
  });
  const endBeats = rawSpec._end_beats ?? acc;
  const cardDur = rawSpec._card ?? (rawSpec.endcard && rawSpec.handle ? 1.8 : 0);
  const totalDur = Math.max(0.5, rawSpec._len ?? endBeats + cardDur);

  if (audioUrl) {
    view.add(<Audio src={audioUrl} play={true} />);
  }

  const timeSig = createSignal(0);
  view.add(new MonyCanvasNode(timeSig, rawSpec, timedBeats, endBeats, cardDur));
  yield* timeSig(totalDur, totalDur, linear);
});
