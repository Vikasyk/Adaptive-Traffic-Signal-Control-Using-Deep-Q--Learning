<#
.SYNOPSIS
  Start TrafficFlow AI (FastAPI backend + React frontend) from the project root.
.EXAMPLE
  .\start_webapp.ps1
  .\start_webapp.ps1 -NoBrowser
#>
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [switch]$NoBrowser
)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root
$PidFile = Join-Path $Root "webapp\.webapp_pids.json"
$LogDir = Join-Path $Root "webapp\logs"
New-Item -ItemType Directory -Force $LogDir | Out-Null

function Write-Step($msg) { Write-Host "  > $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "  x $msg" -ForegroundColor Red; exit 1 }

function Test-PortFree([int]$Port) {
    try {
        $l = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $l.Start(); $l.Stop(); return $true
    } catch { return $false }
}
function Get-FreePort([int]$Start) {
    for ($p = $Start; $p -lt $Start + 50; $p++) { if (Test-PortFree $p) { return $p } }
    Fail "No free port found near $Start"
}

Write-Host "`nTrafficFlow AI" -ForegroundColor White

if (Test-Path $PidFile) {
    Write-Step "A previous session is recorded; stopping it first"
    & (Join-Path $Root "stop_webapp.ps1") | Out-Null
}

# 1. Python environment
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { Fail "Python virtual environment not found at .venv (run 'uv sync' first)" }
Write-Step "Python: $Python"

# 2. Trained model
$Model = Join-Path $Root "model\run-01\trained_model.pt"
if (-not (Test-Path $Model)) { Fail "Trained model not found: $Model" }
Write-Step "Trained model: model\run-01\trained_model.pt"

# 3. SUMO + backend packages
$check = & $Python -c "from sumolib import checkBinary; print(checkBinary('sumo'))" 2>$null
if ($LASTEXITCODE -ne 0 -or -not $check) { Fail "SUMO not found (eclipse-sumo package or SUMO_HOME)" }
Write-Step "SUMO: $check"
& $Python -c "import fastapi, uvicorn, pandas" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Step "Installing backend packages from webapp\backend\requirements.txt"
    # uv-created environments have no pip; prefer uv, fall back to pip.
    $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
    if (-not $uv) { $uv = & py -3.12 -c "import uv; print(uv.find_uv_bin())" 2>$null }
    if ($uv) { & $uv pip install --python $Python -r webapp\backend\requirements.txt }
    else { & $Python -m pip install -r webapp\backend\requirements.txt }
    if ($LASTEXITCODE -ne 0) { Fail "Could not install backend packages" }
}

# 4. Node / frontend packages
$Node = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $Node) { Fail "Node.js not found on PATH" }
$Frontend = Join-Path $Root "webapp\frontend"
if (-not (Test-Path (Join-Path $Frontend "node_modules\vite"))) {
    Write-Step "Installing frontend packages (npm install)"
    Push-Location $Frontend; npm install --no-audit --no-fund; $ok = $LASTEXITCODE; Pop-Location
    if ($ok -ne 0) { Fail "npm install failed" }
}

# 5. Ports
$bp = Get-FreePort $BackendPort
$fp = Get-FreePort $FrontendPort
if ($bp -ne $BackendPort) { Write-Step "Port $BackendPort busy, backend uses $bp" }
if ($fp -ne $FrontendPort) { Write-Step "Port $FrontendPort busy, frontend uses $fp" }

# 6. Start backend
$backend = Start-Process -FilePath $Python -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
    -ArgumentList "-m", "uvicorn", "webapp.backend.main:app", "--host", "127.0.0.1", "--port", "$bp" `
    -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") -RedirectStandardError (Join-Path $LogDir "backend.log")
Write-Step "Backend started (PID $($backend.Id)) on http://localhost:$bp"

# 7. Start frontend (node runs Vite directly so the recorded PID is the real server)
$env:TRAFFICFLOW_BACKEND = "http://127.0.0.1:$bp"
$env:TRAFFICFLOW_FRONTEND_PORT = "$fp"
$frontendProc = Start-Process -FilePath $Node -WorkingDirectory $Frontend -WindowStyle Hidden -PassThru `
    -ArgumentList "node_modules\vite\bin\vite.js", "--host", "127.0.0.1" `
    -RedirectStandardOutput (Join-Path $LogDir "frontend.log") -RedirectStandardError (Join-Path $LogDir "frontend.err.log")
Write-Step "Frontend started (PID $($frontendProc.Id)) on http://localhost:$fp"

@{
    backend  = @{ pid = $backend.Id; start = $backend.StartTime.ToString("o"); port = $bp }
    frontend = @{ pid = $frontendProc.Id; start = $frontendProc.StartTime.ToString("o"); port = $fp }
} | ConvertTo-Json | Set-Content -Encoding utf8 $PidFile

# 8. Wait until both answer
$deadline = (Get-Date).AddSeconds(90)
$backendOk = $false; $frontendOk = $false
while ((Get-Date) -lt $deadline -and -not ($backendOk -and $frontendOk)) {
    if (-not $backendOk) { try { $h = Invoke-RestMethod "http://127.0.0.1:$bp/api/health" -TimeoutSec 2; $backendOk = $h.model_available -and $h.sumo_available } catch {} }
    if (-not $frontendOk) { try { Invoke-WebRequest "http://127.0.0.1:$fp/" -UseBasicParsing -TimeoutSec 2 | Out-Null; $frontendOk = $true } catch {} }
    if ($backend.HasExited) { Fail "Backend exited. See webapp\logs\backend.log" }
    if ($frontendProc.HasExited) { Fail "Frontend exited. See webapp\logs\frontend.err.log" }
    Start-Sleep -Milliseconds 500
}
if (-not $backendOk) { Fail "Backend did not become healthy. See webapp\logs\backend.log" }
if (-not $frontendOk) { Fail "Frontend did not respond. See webapp\logs\frontend.err.log" }

$url = "http://localhost:$fp"
Write-Host "`n  TrafficFlow AI is running:  $url" -ForegroundColor Green
Write-Host "  API docs:                   http://localhost:$bp/docs"
Write-Host "  Stop with:                  .\stop_webapp.ps1`n"
if (-not $NoBrowser) { Start-Process $url }
