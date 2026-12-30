import {Audio, makeScene2D, Node} from '@revideo/2d';
import {createSignal, linear, useScene} from '@revideo/core';
import '../../fonts.css';
import {hasArabic, resolveColor} from '../../theme';
import {clamp, easeSmooth, lerp} from '../mony/motionHelpers';
import {drawMapBase, getMapTheme, lonLatToMerc, MAP_H, MAP_W, parseGeoJsonCountries, projectPoint} from './drawMap';
import {drawAnimatedRoute, drawMapEndCard, drawMapTextOverlays, drawMeasureBracket, drawPin, drawStatCard, drawZone} from './drawOverlays';
import type {GeoCountry, MapBeat, MapStorySpec} from './types';

function loadImage(url: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

class MapDocsCanvasNode extends Node {
  private readonly getTime: () => number;
  private readonly spec: MapStorySpec;
  private readonly beats: MapBeat[];
  private readonly endBeats: number;
  private readonly cardDur: number;
  private readonly countries: GeoCountry[];
  private readonly satImg: HTMLImageElement | null;

  public constructor(
    getTime: () => number,
    spec: MapStorySpec,
    beats: MapBeat[],
    endBeats: number,
    cardDur: number,
    countries: GeoCountry[],
    satImg: HTMLImageElement | null,
  ) {
    super({});
    this.getTime = getTime;
    this.spec = spec;
    this.beats = beats;
    this.endBeats = endBeats;
    this.cardDur = cardDur;
    this.countries = countries;
    this.satImg = satImg;
  }

  protected override async draw(ctx: CanvasRenderingContext2D): Promise<void> {
    const t = this.getTime();
    const spec = this.spec;
    const th = getMapTheme(spec.theme);
    const isAr = Boolean(spec._ar) || hasArabic(spec.handle);

    const size = this.view().size();
    ctx.save();
    ctx.scale(size.x / MAP_W, size.y / MAP_H);
    ctx.translate(-MAP_W / 2, -MAP_H / 2);

    if (this.cardDur > 0 && t >= this.endBeats) {
      drawMapEndCard(ctx, spec, t - this.endBeats, t, th);
      ctx.restore();
      return;
    }

    let i = 0;
    while (i + 1 < this.beats.length && (this.beats[i + 1].t0 ?? 0) <= t) i++;
    const cur = this.beats[i] ?? {dur: 4};
    const prev = i > 0 ? this.beats[i - 1] : cur;
    const lt = Math.max(0, t - (cur.t0 ?? 0));
    const u = easeSmooth(lt / Math.max(0.1, cur.ease ?? 1.25));

    const c0 = prev.cam ?? {lon: 43, lat: 16, zoom: 4, drift: 0.06};
    const c1 = cur.cam ?? c0;
    const lon = lerp(c0.lon, c1.lon, u);
    const lat = lerp(c0.lat, c1.lat, u);
    const z0 = Math.max(1, c0.zoom);
    const z1 = Math.max(1, c1.zoom);
    const drift = (c1.drift ?? 0.06) * clamp(lt / Math.max(0.1, cur.dur), 0, 1);
    const zoom = z0 * Math.pow(z1 / z0, u) * (1 + drift);

    const {cx, cy, scale} = drawMapBase(
      ctx,
      this.countries,
      this.satImg,
      lon,
      lat,
      zoom,
      th,
      cur.highlight ?? {},
      (c) => resolveColor(c, th.accent),
      t,
    );

    const toScr = (lo: number, la: number): [number, number] => {
      const [mx, my] = lonLatToMerc(lo, la);
      return projectPoint(mx, my, cx, cy, scale);
    };

    for (const zn of cur.zones ?? []) {
      const zp = zn.keep ? 1 : easeSmooth((lt - (zn.delay ?? 0.1)) / (zn.draw_sec ?? 1.4));
      drawZone(ctx, toScr, zn, zp, th, isAr);
    }

    for (const rt of cur.routes ?? []) {
      const rp = rt.keep ? 1 : easeSmooth((lt - (rt.delay ?? 0.15)) / (rt.draw_sec ?? 1.6));
      const pts = (rt.points ?? []).map(([lo, la]) => toScr(lo, la));
      drawAnimatedRoute(ctx, pts, rt, rp, t);
    }

    if (cur.measure) {
      const ma = easeSmooth((lt - 0.3) / 0.45);
      drawMeasureBracket(ctx, toScr(...cur.measure.from), toScr(...cur.measure.to), cur.measure, th, isAr, ma);
    }

    const placedBoxes: Array<[number, number, number, number]> = [];
    for (const pin of cur.pins ?? []) {
      const pa = easeSmooth((lt - (pin.delay ?? 0.1)) / 0.4);
      const [sx, sy] = toScr(pin.lon, pin.lat);
      drawPin(ctx, sx, sy, pin, t, th, isAr, pa, placedBoxes);
    }

    if (cur.stat) {
      drawStatCard(ctx, cur.stat, easeSmooth((lt - 0.2) / 1.1), th, isAr, easeSmooth((lt - 0.1) / 0.4));
    }

    drawMapTextOverlays(ctx, spec, cur, prev, lt, th);
    ctx.restore();
  }
}

export default makeScene2D('mapdocs-motion', function* (view) {
  const scene = useScene();
  const rawSpec = scene.variables.get('spec', {
    lang: 'ar',
    theme: 'satellite',
    beats: [
      {
        dur: 4.5,
        tag: 'خريطة قمر صناعي حية',
        title: ['رحلة ^البحر الأحمر^'],
        cam: {lon: 43.3, lat: 14.5, zoom: 12, drift: 0.08},
        highlight: {YEM: 'gold', EGY: 'cyan'},
        routes: [{points: [[54.0, 12.0], [45.0, 12.2], [43.35, 12.62], [38.5, 20.0], [32.5, 29.9]], color: 'gold', dashed: true, vehicle: 'ship'}],
        pins: [{lon: 43.35, lat: 12.62, label: 'باب المندب', color: 'red'}],
        say: 'هذه معاينة محرك الخرائط الوثائقية الجديد بسفن متحركة.',
      },
    ],
  } as MapStorySpec)();
  const audioUrl = scene.variables.get('audioUrl', '')();

  if (typeof document !== 'undefined' && document.fonts) {
    yield document.fonts.ready;
  }

  let countries: GeoCountry[] = [];
  const gjRes = yield fetch('/mapdocs/world.geojson').then((r) => r.json()).catch(() => null);
  if (gjRes) {
    countries = parseGeoJsonCountries(gjRes);
  }
  const satImg: HTMLImageElement | null = yield loadImage('/mapdocs/world_satellite.jpg');

  const beats = rawSpec._states ?? rawSpec.beats ?? [];
  let acc = 0;
  const timedBeats = beats.map((b) => {
    const out = {...b, t0: b.t0 ?? acc};
    acc = (out.t0 ?? 0) + (out.dur ?? 4.0);
    return out;
  });
  const endBeats = rawSpec._end_beats ?? acc;
  const cardDur = rawSpec._card ?? (rawSpec.endcard && rawSpec.handle ? 1.8 : 0);
  const totalDur = Math.max(0.5, rawSpec._len ?? endBeats + cardDur);

  if (audioUrl) {
    view.add(<Audio src={audioUrl} play={true} />);
  }

  const rStart = Array.isArray(rawSpec._range) ? clamp(Number(rawSpec._range[0]) || 0, 0, Math.max(0, totalDur - 0.1)) : 0;
  const rEnd = Array.isArray(rawSpec._range) ? clamp(Number(rawSpec._range[1]) || totalDur, rStart + 0.1, totalDur) : totalDur;
  const clipDur = Math.max(0.1, rEnd - rStart);

  const timeSig = createSignal(rStart);
  view.add(new MapDocsCanvasNode(timeSig, rawSpec, timedBeats, endBeats, cardDur, countries, satImg));
  yield* timeSig(rEnd, clipDur, linear);
});
