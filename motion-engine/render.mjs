import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {renderVideo} from '@revideo/renderer';

const HERE = path.dirname(fileURLToPath(import.meta.url));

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

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const skill = args.skill || 'mony';
  const specPath = args.spec ? path.resolve(args.spec) : '';
  const outPath = path.resolve(args.out || path.join(HERE, 'output', `${skill}.mp4`));
  const width = Number(args.width || 1080);
  const height = Number(args.height || 1920);
  const fps = Number(args.fps || 30);

  if (!specPath || !fs.existsSync(specPath)) {
    throw new Error(`Missing or invalid --spec JSON path: ${specPath}`);
  }

  const rawSpec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const publicDir = path.join(HERE, 'public');
  const tmpMediaDir = path.join(publicDir, '_render_tmp');
  fs.mkdirSync(tmpMediaDir, {recursive: true});

  const tempFiles = [];
  if (args.bg && fs.existsSync(args.bg)) {
    const bgExt = path.extname(args.bg) || '.png';
    const bgName = `bg-${Date.now()}${bgExt}`;
    const dst = path.join(tmpMediaDir, bgName);
    fs.copyFileSync(path.resolve(args.bg), dst);
    tempFiles.push(dst);
    rawSpec.bg_url = `/_render_tmp/${bgName}`;
  }
  if (Array.isArray(rawSpec.scenes)) {
    rawSpec.scenes.forEach((sc, idx) => {
      if (sc.image_path && fs.existsSync(sc.image_path)) {
        const ext = path.extname(sc.image_path) || '.jpg';
        const nm = `sc-${Date.now()}-${idx}${ext}`;
        const dst = path.join(tmpMediaDir, nm);
        fs.copyFileSync(path.resolve(sc.image_path), dst);
        tempFiles.push(dst);
        sc.image_url = `/_render_tmp/${nm}`;
      }
    });
  }

  if (rawSpec.image_path && fs.existsSync(rawSpec.image_path)) {
    const ext = path.extname(rawSpec.image_path) || '.jpg';
    const nm = `hero-${Date.now()}${ext}`;
    const dst = path.join(tmpMediaDir, nm);
    fs.copyFileSync(path.resolve(rawSpec.image_path), dst);
    tempFiles.push(dst);
    rawSpec.image_url = `/_render_tmp/${nm}`;
  }

  let audioUrl = '';
  // Audio is muxed deterministically post-render by Python/FFmpeg for rock-solid Windows path handling.

  const outDir = path.dirname(outPath);
  fs.mkdirSync(outDir, {recursive: true});
  const outFile = path.basename(outPath);

  const projectCandidates = {
    mony: './src/projects/mony.ts',
    mapdocs: './src/projects/mapdocs.ts',
    stickman: './src/projects/stickman.ts',
    parking: './src/projects/parking.ts',
    ad2d: './src/projects/ad2d.ts',
    ad_studio: './src/projects/ad_studio.ts',
    kids: './src/projects/kids.ts',
  };
  const projectFile = projectCandidates[skill] || './src/project.ts';

  const browserCandidates = [
    process.env.CHROME_PATH,
    process.env.PUPPETEER_EXECUTABLE_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean);
  const executablePath = browserCandidates.find((p) => fs.existsSync(p));

  const workers = Number(args.workers || Math.max(1, Math.min(4, os.cpus().length - 1)));
  console.log(`[motion-engine] Rendering skill=${skill} -> ${outPath} (${width}x${height} @ ${fps}fps, workers=${workers})`);
  if (executablePath) {
    console.log(`[motion-engine] Using system browser: ${executablePath}`);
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
    console.log(`[motion-engine] DONE -> ${rendered}`);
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
  console.error('[motion-engine] ERROR:', err);
  process.exit(1);
});
