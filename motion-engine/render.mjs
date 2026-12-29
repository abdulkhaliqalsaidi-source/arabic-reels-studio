import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {renderVideo} from '@revideo/renderer';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const STALE_TMP_MS = 2 * 60 * 60 * 1000;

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

function uniqueTmpName(prefix, ext) {
  const safeExt = ext && ext.startsWith('.') ? ext : `.${ext || 'bin'}`;
  const id = typeof crypto.randomUUID === 'function' ? crypto.randomUUID().slice(0, 12) : Math.random().toString(16).slice(2, 14);
  return `${prefix}-${process.pid}-${Date.now()}-${id}${safeExt}`;
}

function pruneStaleTempMedia(dir) {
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

async function main() {
  const startedAt = Date.now();
  const args = parseArgs(process.argv.slice(2));
  const skill = args.skill || 'mony';
  const specPath = args.spec ? path.resolve(args.spec) : '';
  const outPath = path.resolve(args.out || path.join(HERE, 'output', `${skill}.mp4`));
  const width = Math.round(Number(args.width || 1080));
  const height = Math.round(Number(args.height || 1920));
  const fps = Math.round(Number(args.fps || 30));

  if (!specPath || !fs.existsSync(specPath)) {
    throw new Error(`Missing or invalid --spec JSON path: ${specPath}`);
  }
  if (!Number.isFinite(width) || width < 128 || width > 4096 || !Number.isFinite(height) || height < 128 || height > 4096) {
    throw new Error(`Invalid dimensions: ${width}x${height} (allowed: 128..4096)`);
  }
  if (!Number.isFinite(fps) || fps < 1 || fps > 60) {
    throw new Error(`Invalid fps: ${fps} (allowed: 1..60)`);
  }

  const projectCandidates = {
    mony: './src/projects/mony.ts',
    mapdocs: './src/projects/mapdocs.ts',
    stickman: './src/projects/stickman.ts',
    parking: './src/projects/parking.ts',
    ad2d: './src/projects/ad2d.ts',
    ad_studio: './src/projects/ad_studio.ts',
    kids: './src/projects/kids.ts',
  };
  const projectFile = projectCandidates[skill];
  if (!projectFile) {
    throw new Error(`Unknown skill "${skill}". Expected one of: ${Object.keys(projectCandidates).join(', ')}`);
  }

  const rawSpec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const publicDir = path.join(HERE, 'public');
  const tmpMediaDir = path.join(publicDir, '_render_tmp');
  fs.mkdirSync(tmpMediaDir, {recursive: true});
  pruneStaleTempMedia(tmpMediaDir);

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

  if (args.bg) {
    const staged = stageAsset(args.bg, 'bg', '.png');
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

  // Audio is muxed deterministically post-render by Python/FFmpeg for rock-solid Windows path handling.
  const audioUrl = '';

  const outDir = path.dirname(outPath);
  fs.mkdirSync(outDir, {recursive: true});
  const outFile = path.basename(outPath);

  const browserCandidates = [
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
  const executablePath = browserCandidates.find((p) => fs.existsSync(p));

  const workersRaw = Number(args.workers || Math.max(1, Math.min(4, os.cpus().length - 1)));
  const workers = Math.max(1, Math.min(8, Number.isFinite(workersRaw) ? Math.round(workersRaw) : 2));
  console.log(`[motion-engine] Rendering skill=${skill} -> ${outPath} (${width}x${height} @ ${fps}fps, workers=${workers})`);
  if (executablePath) {
    console.log(`[motion-engine] Using system browser: ${executablePath}`);
  } else {
    console.warn('[motion-engine] No system Chrome/Edge found; falling back to Puppeteer default browser.');
  }

  try {
    const rendered = await renderVideo({
      projectFile,
      variables: {
        skill,
        spec: rawSpec,
        audioUrl,
      },
      settings: {
        outDir: outDir.replace(/\\/g, '/'),
        outFile,
        workers,
        logProgress: true,
        projectSettings: {
          size: {x: width, y: height},
        },
        puppeteer: {
          ...(executablePath ? {executablePath} : {}),
          args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage'],
        },
      },
    });
    if (!fs.existsSync(outPath) || fs.statSync(outPath).size < 1024) {
      throw new Error(`Rendered output missing or unexpectedly empty: ${outPath}`);
    }
    const sizeMb = (fs.statSync(outPath).size / (1024 * 1024)).toFixed(2);
    const elapsedS = ((Date.now() - startedAt) / 1000).toFixed(1);
    console.log(`[motion-engine] DONE -> ${rendered} (${sizeMb} MB in ${elapsedS}s)`);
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
  }
}

main().catch((err) => {
  console.error('[motion-engine] ERROR:', err && err.stack ? err.stack : err);
  process.exit(1);
});
