#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "=== Arabic Reels Studio - macOS / Linux Installer ==="

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: Python 3.10+ is required. Install python3 first." >&2
  exit 1
fi

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "[OK] Python $PY_VER found"

if [ ! -f ".venv/bin/python" ]; then
  echo "[...] Creating virtual environment (.venv)..."
  python3 -m venv .venv
fi

echo "[...] Installing dependencies from requirements-studio.txt..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-studio.txt

FF="$(.venv/bin/python -c "from allskill_core.quality import ffmpeg_path; print(ffmpeg_path() or '')")"
if [ -n "$FF" ]; then
  echo "[OK] FFmpeg ready: $FF"
else
  echo "[WARN] FFmpeg not detected; install ffmpeg via brew/apt." >&2
fi

if command -v node >/dev/null 2>&1; then
  echo "[OK] Node.js detected ($(node --version)) - optional for kids-stories Remotion."
else
  echo "[INFO] Node.js not found (optional: only required for kids-stories Remotion)."
fi

if [ "${1:-}" = "--configure-brand" ]; then
  .venv/bin/python setup_brand.py
else
  echo "[TIP] Run '.venv/bin/python setup_brand.py' to apply your brand identity to all skills."
fi

echo "[OK] Installation complete! Start Studio with:"
echo "  .venv/bin/python -m uvicorn studio.server:app --host 127.0.0.1 --port 8000"
