<#
.SYNOPSIS
  Stop only the processes started by start_webapp.ps1 (and their SUMO / child processes).
#>
$Root = $PSScriptRoot
$PidFile = Join-Path $Root "webapp\.webapp_pids.json"
if (-not (Test-Path $PidFile)) { Write-Host "TrafficFlow AI is not running (no PID file)."; exit 0 }

$info = Get-Content $PidFile -Raw | ConvertFrom-Json
foreach ($name in "frontend", "backend") {
    $entry = $info.$name
    if (-not $entry) { continue }
    $proc = Get-Process -Id $entry.pid -ErrorAction SilentlyContinue
    if (-not $proc) { Write-Host "  $name (PID $($entry.pid)) already stopped"; continue }
    # Guard against PID reuse: only stop the process we started.
    $recorded = [datetime]::Parse($entry.start)
    if ([math]::Abs(($proc.StartTime - $recorded).TotalSeconds) -gt 2) {
        Write-Host "  PID $($entry.pid) now belongs to another process; leaving it alone" -ForegroundColor Yellow
        continue
    }
    # /T also ends child processes (uvicorn workers, SUMO instances started by the backend).
    taskkill /PID $entry.pid /T /F | Out-Null
    Write-Host "  stopped $name (PID $($entry.pid))"
}
Remove-Item $PidFile -Force
Write-Host "TrafficFlow AI stopped."
