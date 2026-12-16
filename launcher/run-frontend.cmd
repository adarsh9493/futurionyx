@echo off
REM Futurionyx frontend dev-server wrapper used by the hidden launcher.
REM The full path to this file is recorded in the frontend ownership record so
REM the stop script can verify the process belongs to this repository.
setlocal
cd /d "%~dp0..\frontend"
if errorlevel 1 exit /b 1
npm run dev
exit /b %ERRORLEVEL%
