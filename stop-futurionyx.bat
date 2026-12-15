@echo off
setlocal EnableExtensions
title Futurionyx - Stop Services
cd /d "%~dp0"

REM ---------------------------------------------------------------------------
REM  Futurionyx - stops the background backend and frontend services that were
REM  started by start-futurionyx.bat. Uses the PID files in data\logs\ and
REM  verifies each process before stopping its process tree.
REM ---------------------------------------------------------------------------

set "ROOT=%~dp0"
set "FUT_ROOT=%ROOT%"

echo ============================================================
echo   Futurionyx - Stopping background services
echo ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $root = $env:FUT_ROOT; $logdir = Join-Path $root 'data\logs'; $targets = @(@{ Name = 'backend'; File = 'backend.pid'; Pattern = 'uvicorn|app\.main:app' }, @{ Name = 'frontend'; File = 'frontend.pid'; Pattern = 'npm run dev|vite' }); foreach ($t in $targets) { $pidFile = Join-Path $logdir $t.File; if (-not (Test-Path -LiteralPath $pidFile)) { Write-Output ('  [-] ' + $t.Name + ': not running under this launcher.'); continue }; $raw = [string]((Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)); $raw = $raw.Trim(); if ($raw -notmatch '^[0-9]+$') { Remove-Item -LiteralPath $pidFile -Force; Write-Output ('  [-] ' + $t.Name + ': cleared invalid PID file.'); continue }; $procId = [int]$raw; $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $procId); if (-not $p) { Remove-Item -LiteralPath $pidFile -Force; Write-Output ('  [-] ' + $t.Name + ': not running (cleared stale PID ' + $procId + ').'); continue }; if ([string]$p.CommandLine -notmatch $t.Pattern) { Remove-Item -LiteralPath $pidFile -Force; Write-Output ('  [-] ' + $t.Name + ': PID ' + $procId + ' now belongs to another program; left untouched.'); continue }; taskkill.exe /PID $procId /T /F *> $null; Remove-Item -LiteralPath $pidFile -Force; Write-Output ('  [OK] Stopped ' + $t.Name + ' (PID ' + $procId + ').') }; Start-Sleep -Milliseconds 700; $busy = @(); foreach ($port in 8000, 5173) { $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue; foreach ($c in $conns) { $owner = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $c.OwningProcess); $name = 'unknown'; if ($owner) { $name = [string]$owner.Name }; $busy += ('port ' + $port + ' is still in use by PID ' + $c.OwningProcess + ' (' + $name + ')') } }; if ($busy.Count -eq 0) { Write-Output ''; Write-Output 'Futurionyx background services are stopped.' } else { Write-Output ''; foreach ($b in $busy) { Write-Output ('  [!] ' + $b + ' - probably started outside the launcher; stop it manually if needed.') } }" 2>&1

echo.
pause
exit /b 0
