param([int]$Port = 8000)
$WorkspaceRoot = Split-Path -Parent $PSScriptRoot
Set-Location $WorkspaceRoot
Write-Host "Opening Creative Showcase Studio at http://127.0.0.1:$Port" -ForegroundColor Green
python -m uvicorn studio.server:app --host 127.0.0.1 --port $Port
