param(
    [switch]$SkipStudioLaunch,
    [switch]$ConfigureBrand
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "=== Arabic Reels Studio - Windows Installer ===" -ForegroundColor Cyan

# 1) Check Python 3.10+
$PyCmd = $null
foreach ($cand in @("python", "py")) {
    if (Get-Command $cand -ErrorAction SilentlyContinue) {
        $ver = & $cand -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        if ($LASTEXITCODE -eq 0 -and [version]$ver -ge [version]"3.10") {
            $PyCmd = $cand
            Write-Host "[OK] Python $ver found ($cand)" -ForegroundColor Green
            break
        }
    }
}
if (-not $PyCmd) {
    throw "Python 3.10+ is required. Download from https://www.python.org/downloads/ and enable 'Add Python to PATH'."
}

# 2) Create / reuse .venv
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[...] Creating virtual environment (.venv)..." -ForegroundColor Yellow
    & $PyCmd -m venv .venv
}
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"

# 3) Install core + Studio dependencies
Write-Host "[...] Installing dependencies from requirements-studio.txt..." -ForegroundColor Yellow
& $VenvPy -m pip install --upgrade pip
& $VenvPy -m pip install -r requirements-studio.txt

# 4) Verify bundled FFmpeg (via imageio-ffmpeg) or system FFmpeg
$HasFfmpeg = & $VenvPy -c "from allskill_core.quality import ffmpeg_path; p = ffmpeg_path(); print(p or '')"
if ($HasFfmpeg) {
    Write-Host "[OK] FFmpeg ready: $HasFfmpeg" -ForegroundColor Green
} else {
    Write-Warning "FFmpeg was not detected. Install FFmpeg or reinstall imageio-ffmpeg."
}

# 5) Optional Node.js check for kids-stories Remotion engine
if (Get-Command node -ErrorAction SilentlyContinue) {
    $nodeVer = node --version
    Write-Host "[OK] Node.js detected ($nodeVer) - ready for optional kids-stories Remotion setup." -ForegroundColor Green
} else {
    Write-Host "[INFO] Node.js not found (optional: only required to render kids-stories via Remotion)." -ForegroundColor Gray
}

# 6) Optional brand configuration wizard
if ($ConfigureBrand) {
    & $VenvPy setup_brand.py
} else {
    Write-Host "[TIP] Run '.\.venv\Scripts\python.exe setup_brand.py' to apply your brand name & handle to all skills." -ForegroundColor Cyan
}

# 7) Launch Showcase Studio
if (-not $SkipStudioLaunch) {
    Write-Host "[OK] Installation complete! Launching Studio at http://127.0.0.1:8000 ..." -ForegroundColor Green
    & $VenvPy -m uvicorn studio.server:app --host 127.0.0.1 --port 8000
} else {
    Write-Host "[OK] Installation complete! Start Studio anytime with: .\studio\start.ps1" -ForegroundColor Green
}
