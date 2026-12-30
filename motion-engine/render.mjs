import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {renderVideo} from '@revideo/renderer';

export const HERE = path.dirname(fileURLToPath(import.meta.url));
const STALE_TMP_MS = 2 * 60 * 60 * 1000;

export const PROJECT_CANDIDATES = {
  mony: './src/projects/mony.ts',
  mapdocs: './src/projects/mapdocs.ts',
  stickman: './src/projects/stickman.ts',
  parking: './src/projects/parking.ts',
  ad2d: './src/projects/ad2d.ts',
  ad_studio: './src/projects/ad_studio.ts',
  kids: './src/projects/kids.ts',
};

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    const tok = argv[i];
    if (tok.startsWith('--')) {
      const key = tok.slice(2);
      const val = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : 'true';
      out[key] = val;
    }
  }
  return out;
}

export function parseRange(raw) {
  if (!raw) return null;
  if (Array.isArray(raw) && raw.length === 2) {
    const a = Number(raw[0]);
    const b = Number(raw[1]);
    if (Number.isFinite(a) && Number.isFinite(b) && a >= 0 && b > a) return [a, b];
    return null;
  }
  const parts = String(raw).split(',');
  if (parts.length !== 2) return null;
  const a = Number(parts[0]);
  const b = Number(parts[1]);
  if (!Number.isFinite(a) || !Number.isFinite(b) || a < 0 || b <= a) {
    throw new Error(`Invalid --range "${raw}". Expected startSec,endSec with endSec > startSec >= 0`);
  }
  return [a, b];
}

function uniqueTmpName(prefix, ext) {
  const safeExt = ext && ext.startsWith('.') ? ext : `.${ext || 'bin'}`;
  const id = typeof crypto.randomUUID === 'function' ? crypto.randomUUID().slice(0, 12) : Math.random().toString(16).slice(2, 14);
  return `${prefix}-${process.pid}-${Date.now()}-${id}${safeExt}`;
}

export function pruneStaleTempMedia(dir) {
  try {
    const now = Date.now();
    for (const entry of fs.readdirSync(dir)) {
      const full = path.join(dir, entry);
      try {
        const st = fs.statSync(full);
        if (st.isFile() && now - st.mtimeMs > STALE_TMP_MS) {
          fs.unlinkSync(full);
        }
      } catch {
        // ignore per-file cleanup races
      }
    }
  } catch {
    // ignore missing dir errors
  }
}

export function findSystemBrowser() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.PUPPETEER_EXECUTABLE_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean);
  return candidates.find((p) => fs.existsSync(p));
}

export async function renderJob(job, executablePath, tmpMediaDir) {
  const startedAt = Date.now();
  const skill = job.skill || 'mony';
  const specPath = job.spec ? path.resolve(job.spec) : '';
  const outPath = path.resolve(job.out || path.join(HERE, 'output', `${skill}.mp4`));
  const width = Math.round(Number(job.width || 1080));
  const height = Math.round(Number(job.height || 1920));
  const fps = Math.round(Number(job.fps || 30));
  const range = parseRange(job.range);

  if (!specPath || !fs.existsSync(specPath)) {
    throw new Error(`Missing or invalid --spec JSON path: ${specPath}`);
  }
  if (!Number.isFinite(width) || width < 128 || width > 4096 || !Number.isFinite(height) || height < 128 || height > 4096) {
    throw new Error(`Invalid dimensions: ${width}x${height} (allowed: 128..4096)`);
  }
  if (!Number.isFinite(fps) || fps < 1 || fps > 60) {
    throw new Error(`Invalid fps: ${fps} (allowed: 1..60)`);
  }

  const projectFile = PROJECT_CANDIDATES[skill];
  if (!projectFile) {
    throw new Error(`Unknown skill "${skill}". Expected one of: ${Object.keys(PROJECT_CANDIDATES).join(', ')}`);
  }

  const rawSpec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const tempFiles = [];
  const stageAsset = (src, prefix, fallbackExt) => {
    const resolved = path.resolve(src);
    if (!fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) return '';
    const nm = uniqueTmpName(prefix, path.extname(resolved) || fallbackExt);
    const dst = path.join(tmpMediaDir, nm);
    fs.copyFileSync(resolved, dst);
    tempFiles.push(dst);
    return `/_render_tmp/${nm}`;
  };

  if (job.bg) {
    const staged = stageAsset(job.bg, 'bg', '.png');
    if (staged) rawSpec.bg_url = staged;
  }
  if (Array.isArray(rawSpec.scenes)) {
    rawSpec.scenes.forEach((sc, idx) => {
      if (sc && sc.image_path) {
        const staged = stageAsset(sc.image_path, `sc-${idx}`, '.jpg');
        if (staged) sc.image_url = staged;
      }
    });
  }
  if (rawSpec.image_path) {
    const staged = stageAsset(rawSpec.image_path, 'hero', '.jpg');
    if (staged) rawSpec.image_url = staged;
  }

  if (range && (skill === 'mony' || skill === 'mapdocs')) {
    rawSpec._range = range;
  }

  // Audio is muxed deterministically post-render by Python/FFmpeg for rock-solid Windows path handling.
  const audioUrl = '';
  const outDir = path.dirname(outPath);
  fs.mkdirSync(outDir, {recursive: true});

  // Isolate Revideo worker chunks (-0.mp4, -visuals.mp4, -audio.wav) inside a private temp directory
  const stagingOutDir = fs.mkdtempSync(path.join(os.tmpdir(), 'ars-revideo-'));
  const outFile = 'render.mp4';

  // For short single-beat ranges (<= 12s), 1 worker avoids Revideo's multi-worker startup overhead
  const isShortRange = Boolean(range && (range[1] - range[0]) <= 12);
  const defaultWorkers = isShortRange ? 1 : Math.max(1, Math.min(4, os.cpus().length - 1));
  const workersRaw = job.workers ? Number(job.workers) : defaultWorkers;
  const workers = Math.max(1, Math.min(8, Number.isFinite(workersRaw) ? Math.round(workersRaw) : 1));
  const rangeTag = range ? ` range=[${range[0]}s..${range[1]}s]` : '';
  console.log(`[motion-engine] Rendering skill=${skill} -> ${outPath} (${width}x${height} @ ${fps}fps, workers=${workers}${rangeTag})`);

  const projectSettings = {
    size: {x: width, y: height},
    ...(range && skill !== 'mony' && skill !== 'mapdocs' ? {range} : {}),
  };

  try {
    await renderVideo({
      projectFile,
      variables: {
        skill,
        spec: rawSpec,
        audioUrl,
      },
      settings: {
        outDir: stagingOutDir.replace(/\\/g, '/'),
        outFile,
        workers,
        logProgress: true,
        projectSettings,
        puppeteer: {
          ...(executablePath ? {executablePath} : {}),
          args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage'],
        },
      },
    });
    const renderedFile = path.join(stagingOutDir, outFile);
    if (!fs.existsSync(renderedFile) || fs.statSync(renderedFile).size < 1024) {
      throw new Error(`Rendered output missing or unexpectedly empty: ${renderedFile}`);
    }
    fs.copyFileSync(renderedFile, outPath);
    const sizeMb = (fs.statSync(outPath).size / (1024 * 1024)).toFixed(2);
    const elapsedS = ((Date.now() - startedAt) / 1000).toFixed(1);
    console.log(`[motion-engine] DONE -> ${outPath} (${sizeMb} MB in ${elapsedS}s)`);
    return {skill, out: outPath, sizeMb: Number(sizeMb), elapsedS: Number(elapsedS), ok: true};
  } finally {
    for (const p of tempFiles) {
      if (p && fs.existsSync(p)) {
        try {
          fs.unlinkSync(p);
        } catch {
          // ignore cleanup errors
        }
      }
    }
    try {
      fs.rmSync(stagingOutDir, {recursive: true, force: true});
    } catch {
      // ignore temp cleanup errors
    }
  }
}

async function tryWarmServer(serverUrl, job) {
  const endpoint = `${serverUrl.replace(/\/+$/, '')}/render`;
  const resp = await fetch(endpoint, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      skill: job.skill || 'mony',
      spec: job.spec ? path.resolve(job.spec) : '',
      out: job.out ? path.resolve(job.out) : '',
      bg: job.bg ? path.resolve(job.bg) : undefined,
      width: job.width ? Number(job.width) : undefined,
      height: job.height ? Number(job.height) : undefined,
      fps: job.fps ? Number(job.fps) : undefined,
      workers: job.workers ? Number(job.workers) : undefined,
      range: job.range || undefined,
    }),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok || !data.ok) {
    throw new Error(data.error || `Warm render server returned HTTP ${resp.status}`);
  }
  console.log(`[motion-engine] DONE via warm server -> ${data.out} (${data.sizeMb} MB in ${data.elapsedS}s)`);
  return data;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const publicDir = path.join(HERE, 'public');
  const tmpMediaDir = path.join(publicDir, '_render_tmp');
  fs.mkdirSync(tmpMediaDir, {recursive: true});
  pruneStaleTempMedia(tmpMediaDir);

  const serverUrl = args['use-server'] === 'true'
    ? (process.env.MOTION_SERVER_URL || 'http://127.0.0.1:4177')
    : (typeof args['use-server'] === 'string' && args['use-server'].startsWith('http')
      ? args['use-server']
      : (process.env.MOTION_SERVER_URL || ''));

  if (serverUrl && !args.batch) {
    try {
      await tryWarmServer(serverUrl, args);
      return;
    } catch (err) {
      console.warn(`[motion-engine] Warm server unavailable (${err.message}); falling back to local render.`);
    }
  }

  const executablePath = findSystemBrowser();
  if (executablePath) {
    console.log(`[motion-engine] Using system browser: ${executablePath}`);
  } else {
    console.warn('[motion-engine] No system Chrome/Edge found; falling back to Puppeteer default browser.');
  }

  if (args.batch) {
    const batchPath = path.resolve(args.batch);
    if (!fs.existsSync(batchPath)) {
      throw new Error(`Missing --batch manifest JSON: ${batchPath}`);
    }
    const jobs = JSON.parse(fs.readFileSync(batchPath, 'utf8'));
    if (!Array.isArray(jobs) || jobs.length === 0) {
      throw new Error('Batch manifest must be a non-empty JSON array of render job objects');
    }
    const batchStart = Date.now();
    const results = [];
    for (let i = 0; i < jobs.length; i++) {
      console.log(`[motion-engine] Batch [${i + 1}/${jobs.length}] starting...`);
      const res = await renderJob(jobs[i], executablePath, tmpMediaDir);
      results.push(res);
    }
    const totalS = ((Date.now() - batchStart) / 1000).toFixed(1);
    console.log(`[motion-engine] BATCH DONE: ${results.length}/${jobs.length} video(s) in ${totalS}s`);
    return;
  }

  await renderJob(args, executablePath, tmpMediaDir);
}

const isDirectEntry = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
if (isDirectEntry) {
  main().catch((err) => {
    console.error('[motion-engine] ERROR:', err && err.stack ? err.stack : err);
    process.exit(1);
  });
}
