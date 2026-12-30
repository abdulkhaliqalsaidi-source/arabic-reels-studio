#!/usr/bin/env node
/**
 * Warm Persistent Render Server for Arabic Reels Studio motion-engine.
 *
 * Binds immediately (<200ms) and preloads @revideo/renderer + browser detection
 * in memory so consecutive render jobs skip process & module cold-start overhead.
 *
 * Usage:
 *   node server.mjs                 (listens on 127.0.0.1:4177)
 *   MOTION_SERVER_PORT=4188 node server.mjs
 *   MOTION_SERVER_URL=http://127.0.0.1:4177 python mony/engine/render.py ... --engine motion
 */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.MOTION_SERVER_PORT || 4177);
const HOST = process.env.MOTION_SERVER_HOST || '127.0.0.1';
const STARTED_AT = Date.now();
const PUBLIC_DIR = path.join(HERE, 'public');
const TMP_MEDIA_DIR = path.join(PUBLIC_DIR, '_render_tmp');

fs.mkdirSync(TMP_MEDIA_DIR, {recursive: true});

let renderMod = null;
let executablePath = null;
let loadError = null;
const warmPromise = import('./render.mjs')
  .then((mod) => {
    renderMod = mod;
    mod.pruneStaleTempMedia(TMP_MEDIA_DIR);
    executablePath = mod.findSystemBrowser() || null;
    console.log(`[motion-server] Engine warm (browser=${executablePath || 'puppeteer-default'})`);
    return mod;
  })
  .catch((err) => {
    loadError = err;
    console.error('[motion-server] Failed to preload render module:', err);
    throw err;
  });

let completedJobs = 0;
let activeJobs = 0;
let queueTail = Promise.resolve();

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
  });
  res.end(body);
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let bytes = 0;
    req.on('data', (chunk) => {
      bytes += chunk.length;
      if (bytes > 1024 * 1024) {
        reject(new Error('Request body too large'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      try {
        const raw = Buffer.concat(chunks).toString('utf8').trim();
        resolve(raw ? JSON.parse(raw) : {});
      } catch (err) {
        reject(new Error(`Invalid JSON body: ${err.message}`));
      }
    });
    req.on('error', reject);
  });
}

const server = http.createServer(async (req, res) => {
  const url = (req.url || '/').split('?')[0];

  if (req.method === 'GET' && url === '/health') {
    return sendJson(res, loadError ? 500 : 200, {
      ok: !loadError,
      warm: Boolean(renderMod),
      host: HOST,
      port: PORT,
      uptime_s: Number(((Date.now() - STARTED_AT) / 1000).toFixed(1)),
      browser: executablePath,
      active_jobs: activeJobs,
      completed_jobs: completedJobs,
      ...(loadError ? {error: String(loadError)} : {}),
    });
  }

  if (req.method === 'POST' && url === '/shutdown') {
    sendJson(res, 200, {ok: true, shutting_down: true});
    setTimeout(() => {
      if (typeof server.closeAllConnections === 'function') server.closeAllConnections();
      server.close(() => process.exit(0));
    }, 80);
    return;
  }

  if (req.method === 'POST' && url === '/render') {
    let payload;
    try {
      payload = await readJsonBody(req);
    } catch (err) {
      return sendJson(res, 400, {ok: false, error: err.message});
    }
    if (!payload || typeof payload !== 'object' || !payload.spec) {
      return sendJson(res, 400, {ok: false, error: 'Missing required "spec" path'});
    }

    const runSerialized = () =>
      new Promise((resolve, reject) => {
        queueTail = queueTail.then(async () => {
          activeJobs += 1;
          try {
            const mod = renderMod || (await warmPromise);
            mod.pruneStaleTempMedia(TMP_MEDIA_DIR);
            const result = await mod.renderJob(payload, executablePath, TMP_MEDIA_DIR);
            completedJobs += 1;
            resolve(result);
          } catch (err) {
            reject(err);
          } finally {
            activeJobs = Math.max(0, activeJobs - 1);
          }
        });
      });

    try {
      const result = await runSerialized();
      return sendJson(res, 200, result);
    } catch (err) {
      return sendJson(res, 500, {ok: false, error: err && err.message ? err.message : String(err)});
    }
  }

  return sendJson(res, 404, {ok: false, error: 'Not found'});
});

server.listen(PORT, HOST, () => {
  console.log(`[motion-server] Listening on http://${HOST}:${PORT} (preloading engine...)`);
});
