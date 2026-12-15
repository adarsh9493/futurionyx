@echo off
setlocal
REM ---------------------------------------------------------------------------
REM  Futurionyx - stops the background backend and frontend services started by
REM  start-futurionyx.bat. Run launcher\stop.ps1 through Windows PowerShell.
REM ---------------------------------------------------------------------------
set "FUT_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%FUT_PS%" set "FUT_PS=powershell.exe"
set "FUT_SCRIPT=%~dp0launcher\stop.ps1"
if not exist "%FUT_SCRIPT%" (
  echo [ERROR] Missing stop script: %FUT_SCRIPT%
  if /i not "%~1"=="--no-pause" pause
  exit /b 1
)
"%FUT_PS%" -NoProfile -ExecutionPolicy Bypass -File "%FUT_SCRIPT%"
set "FUT_RC=%ERRORLEVEL%"
echo.
if /i not "%~1"=="--no-pause" pause
exit /b %FUT_RC%
