@echo off
setlocal
REM ---------------------------------------------------------------------------
REM  Futurionyx - Windows double-click launcher
REM
REM  Starts launcher\start.ps1 in a hidden Windows PowerShell process and closes
REM  this window immediately. The PowerShell launcher serializes operations with
REM  a named mutex, starts hidden services with logs under data\logs\ (or a
REM  %TEMP%\Futurionyx fallback), tracks them with verified ownership records,
REM  rolls back partial startups and opens errors in Notepad.
REM  Use stop-futurionyx.bat to stop the background services.
REM ---------------------------------------------------------------------------
set "FUT_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%FUT_PS%" set "FUT_PS=powershell.exe"
set "FUT_SCRIPT=%~dp0launcher\start.ps1"
if not exist "%FUT_SCRIPT%" (
  echo [ERROR] Missing launcher script: %FUT_SCRIPT%
  echo         Keep start-futurionyx.bat and the launcher folder in the Futurionyx repository root.
  pause
  exit /b 1
)
"%FUT_PS%" -NoProfile -ExecutionPolicy Bypass -Command "$q = [char]34; $argLine = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ' + $q + $env:FUT_SCRIPT + $q; Start-Process -FilePath $env:FUT_PS -ArgumentList $argLine -WindowStyle Hidden" >nul 2>&1
if errorlevel 1 (
  "%FUT_PS%" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%FUT_SCRIPT%"
)
exit /b 0
