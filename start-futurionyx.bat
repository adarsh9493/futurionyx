@echo off
setlocal EnableExtensions

REM ---------------------------------------------------------------------------
REM  Futurionyx - Windows double-click launcher (no console windows left open)
REM
REM  How it works:
REM    - The visible entry point immediately hands off to a hidden copy of this
REM      script and closes, so no command prompts stay open.
REM    - The hidden copy checks prerequisites, starts the documented services
REM      as hidden background processes with logs under data\logs\, waits for
REM      both to respond, then opens http://localhost:5173 in the browser.
REM
REM      Backend : cd backend  && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
REM      Frontend: cd frontend && npm run dev
REM
REM    - Problems are shown in a visible Notepad window (data\logs\launcher-error.txt)
REM      with the relevant log tail. Nothing is installed automatically.
REM    - Stop background services later with stop-futurionyx.bat.
REM ---------------------------------------------------------------------------

if /i "%~1"=="--hidden" goto :hidden_main

REM --- Visible entry point: start a hidden background copy and close at once ---
set "FUT_SELF=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath $env:FUT_SELF -ArgumentList '--hidden' -WindowStyle Hidden" >nul 2>&1
if errorlevel 1 goto :hidden_main
exit /b 0

:hidden_main
cd /d "%~dp0"
title Futurionyx Launcher (background)

set "ROOT=%~dp0"
set "FUT_ROOT=%ROOT%"
set "LOGDIR=%ROOT%data\logs"
set "FUT_LOGDIR=%LOGDIR%"
set "ERRFILE=%LOGDIR%\launcher-error.txt"
set "FUT_ERRFILE=%ERRFILE%"
set "ERR_LOG="
set "BACKEND_URL=http://127.0.0.1:8000"
set "FRONTEND_URL=http://localhost:5173"
set "BACKEND_PORT=8000"
set "FRONTEND_PORT=5173"
set "CURL="
where curl.exe >nul 2>&1 && set "CURL=curl.exe"
if not exist "%LOGDIR%" mkdir "%LOGDIR%" >nul 2>&1
if exist "%ERRFILE%" del "%ERRFILE%" >nul 2>&1

REM --- 1. Required project files ------------------------------------------------
set "PROBLEM="
if not exist "%ROOT%backend\app\main.py" set "PROBLEM=1"
if not exist "%ROOT%backend\requirements.txt" set "PROBLEM=1"
if not exist "%ROOT%frontend\package.json" set "PROBLEM=1"
if not exist "%ROOT%frontend\vite.config.ts" set "PROBLEM=1"
if defined PROBLEM goto :error_missing_files

REM --- 2. Prerequisites - check only, never install ------------------------------
set "SETUP_NEEDED="
set "MISS_VENV="
set "MISS_PKGS="
set "MISS_FE="
set "MISS_NPM="
if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
  set "MISS_VENV=1"
  set "SETUP_NEEDED=1"
) else (
  "%ROOT%backend\.venv\Scripts\python.exe" -c "import fastapi, uvicorn" >nul 2>&1
  if errorlevel 1 (
    set "MISS_PKGS=1"
    set "SETUP_NEEDED=1"
  )
)
if not exist "%ROOT%frontend\node_modules\vite\package.json" (
  set "MISS_FE=1"
  set "SETUP_NEEDED=1"
)
where npm >nul 2>&1
if errorlevel 1 (
  set "MISS_NPM=1"
  set "SETUP_NEEDED=1"
)
if defined SETUP_NEEDED goto :error_setup_needed

REM --- 3. Detect already-running services (avoid duplicate processes) ------------
set "BACKEND_UP="
call :http_up "%BACKEND_URL%/api/health" "Futurionyx" && set "BACKEND_UP=1"
set "FRONTEND_UP="
call :http_up "%FRONTEND_URL%/" "/src/main.tsx" && set "FRONTEND_UP=1"
set "BACKEND_STARTED="
set "FRONTEND_STARTED="

REM --- 4. Validate ports before launching anything --------------------------------
if not defined BACKEND_UP (
  call :port_listening %BACKEND_PORT%
  if not errorlevel 1 (
    set "BUSY_PORT=%BACKEND_PORT%"
    set "BUSY_KIND=backend"
    goto :error_port_busy
  )
)
if not defined FRONTEND_UP (
  call :port_listening %FRONTEND_PORT%
  if not errorlevel 1 (
    set "BUSY_PORT=%FRONTEND_PORT%"
    set "BUSY_KIND=frontend"
    goto :error_port_busy
  )
)

REM --- 5. Start the backend as a hidden background process -----------------------
echo [1/4] Backend service
if defined BACKEND_UP goto :backend_ready
if exist "%LOGDIR%\backend.pid" del "%LOGDIR%\backend.pid" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $out = Join-Path $env:FUT_LOGDIR 'backend.out.log'; $err = Join-Path $env:FUT_LOGDIR 'backend.err.log'; $p = Start-Process -FilePath (Join-Path $env:FUT_ROOT 'backend\.venv\Scripts\python.exe') -ArgumentList '-m','uvicorn','app.main:app','--reload','--port','8000' -WorkingDirectory (Join-Path $env:FUT_ROOT 'backend') -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err; Set-Content -LiteralPath (Join-Path $env:FUT_LOGDIR 'backend.pid') -Value $p.Id -Encoding ASCII" >nul 2>&1
if errorlevel 1 goto :error_backend_launch
set "BACKEND_STARTED=1"
:backend_ready

REM --- 6. Wait for the backend ----------------------------------------------------
if not defined BACKEND_STARTED goto :frontend_step
call :wait_for "%BACKEND_URL%/api/health" "Futurionyx" 60
if not errorlevel 1 goto :backend_ok
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo [ERROR] The backend did not become ready at %BACKEND_URL% within 60 seconds.
>>"%ERRFILE%" echo         Manual start: cd backend, then .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port %BACKEND_PORT%
set "ERR_LOG=%LOGDIR%\backend.err.log"
call :append_log
set "ERR_LOG=%LOGDIR%\backend.out.log"
call :append_log
goto :show_error_report
:backend_ok

REM --- 7. Start the frontend as a hidden background process -----------------------
:frontend_step
echo [2/4] Frontend service
if defined FRONTEND_UP goto :frontend_ready
if exist "%LOGDIR%\frontend.pid" del "%LOGDIR%\frontend.pid" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $out = Join-Path $env:FUT_LOGDIR 'frontend.out.log'; $err = Join-Path $env:FUT_LOGDIR 'frontend.err.log'; $p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/d','/c','npm run dev' -WorkingDirectory (Join-Path $env:FUT_ROOT 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err; Set-Content -LiteralPath (Join-Path $env:FUT_LOGDIR 'frontend.pid') -Value $p.Id -Encoding ASCII" >nul 2>&1
if errorlevel 1 goto :error_frontend_launch
set "FRONTEND_STARTED=1"
:frontend_ready

REM --- 8. Wait for the frontend, then open the browser ----------------------------
if not defined FRONTEND_STARTED goto :services_ready
echo [3/4] Waiting for the frontend to become ready...
call :wait_for "%FRONTEND_URL%/" "/src/main.tsx" 60
if not errorlevel 1 goto :frontend_ok
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo [ERROR] The frontend did not become ready at %FRONTEND_URL% within 60 seconds.
>>"%ERRFILE%" echo         Manual start: cd frontend, then npm run dev
set "ERR_LOG=%LOGDIR%\frontend.out.log"
call :append_log
set "ERR_LOG=%LOGDIR%\frontend.err.log"
call :append_log
goto :show_error_report
:frontend_ok

:services_ready
echo [4/4] Opening Futurionyx in your default browser...
del "%ERRFILE%" >nul 2>&1
start "" "%FRONTEND_URL%"
exit /b 0

REM ---------------------------------------------------------------------------
REM  Error messages (shown in Notepad when something goes wrong)
REM ---------------------------------------------------------------------------

:error_missing_files
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo [ERROR] Futurionyx project files were not found under:
>>"%ERRFILE%" echo         %ROOT%
>>"%ERRFILE%" echo         Keep start-futurionyx.bat in the Futurionyx repository root.
goto :show_error_report

:error_setup_needed
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo Missing prerequisites:
if defined MISS_VENV >>"%ERRFILE%" echo   - Backend virtual environment: backend\.venv\Scripts\python.exe
if defined MISS_PKGS >>"%ERRFILE%" echo   - Backend packages are missing from backend\.venv: fastapi / uvicorn cannot be imported.
if defined MISS_FE >>"%ERRFILE%" echo   - Frontend dependencies: frontend\node_modules does not contain Vite.
if defined MISS_NPM >>"%ERRFILE%" echo   - Node.js / npm was not found on PATH.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo One-time setup is required. Nothing was installed automatically.
>>"%ERRFILE%" echo Run these commands from: %ROOT%
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo   cd backend
>>"%ERRFILE%" echo   python -m venv .venv
>>"%ERRFILE%" echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
>>"%ERRFILE%" echo   cd ..\frontend
>>"%ERRFILE%" echo   npm install
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo Then run start-futurionyx.bat again.
goto :show_error_report

:error_port_busy
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo [ERROR] Port %BUSY_PORT% is already in use by another program that is not the Futurionyx %BUSY_KIND% service.
>>"%ERRFILE%" echo         Close that program or free port %BUSY_PORT%, then run start-futurionyx.bat again.
goto :show_error_report

:error_backend_launch
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo [ERROR] Could not launch the backend process.
>>"%ERRFILE%" echo         Check that backend\.venv\Scripts\python.exe works, then run start-futurionyx.bat again.
>>"%ERRFILE%" echo         Manual start: cd backend, then .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port %BACKEND_PORT%
goto :show_error_report

:error_frontend_launch
>>"%ERRFILE%" echo Futurionyx could not start.
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo [ERROR] Could not launch the frontend process.
>>"%ERRFILE%" echo         Check that Node.js/npm is installed and frontend\node_modules exists, then run start-futurionyx.bat again.
>>"%ERRFILE%" echo         Manual start: cd frontend, then npm run dev
goto :show_error_report

:show_error_report
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo You can close this Notepad window when you are done.
start "" notepad.exe "%ERRFILE%"
exit /b 1

REM ---------------------------------------------------------------------------
REM  Helpers
REM ---------------------------------------------------------------------------

:append_log
REM Appends the last lines of %ERR_LOG% (when that file exists) to the error report.
if not defined ERR_LOG exit /b 0
if not exist "%ERR_LOG%" exit /b 0
>>"%ERRFILE%" echo.
>>"%ERRFILE%" echo ----- Log: %ERR_LOG% -----
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $lines = @(Get-Content -LiteralPath $env:ERR_LOG -Tail 25 | ForEach-Object { $_ -replace '\x1b\[[0-9;]*[A-Za-z]','' }); if ($lines.Count -gt 0) { Add-Content -LiteralPath $env:FUT_ERRFILE -Value $lines -Encoding ASCII }" >nul 2>&1
exit /b 0

:http_up
REM Returns errorlevel 0 when %~1 answers HTTP 200 and (if given) contains %~2.
REM Uses goto instead of parenthesised blocks so errorlevel is read at run time.
set "PROBE=%TEMP%\futurionyx_probe_%RANDOM%.tmp"
if not defined CURL goto :http_up_ps
"%CURL%" -s -f --max-time 3 -o "%PROBE%" "%~1" >nul 2>&1
if errorlevel 1 goto :http_up_fail
if "%~2"=="" goto :http_up_ok
findstr /C:"%~2" "%PROBE%" >nul 2>&1
set "FOUND=%errorlevel%"
del "%PROBE%" >nul 2>&1
exit /b %FOUND%
:http_up_ok
del "%PROBE%" >nul 2>&1
exit /b 0
:http_up_fail
del "%PROBE%" >nul 2>&1
exit /b 1
:http_up_ps
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri '%~1'; if ($r.StatusCode -ne 200) { exit 1 }; if ('%~2' -ne '' -and ($r.Content -notmatch [regex]::Escape('%~2'))) { exit 1 }; exit 0 } catch { exit 1 }" >nul 2>&1
exit /b %errorlevel%

:port_listening
REM Returns errorlevel 0 when a LISTENING socket uses local port %~1.
netstat -ano 2>nul | findstr /R /C:":%~1 .*LISTENING" >nul
exit /b %errorlevel%

:wait_for
REM Polls %~1 (must contain %~2) for up to %~3 seconds. Returns errorlevel 0 when ready.
set /a WAIT_TRIES=0
:wait_for_loop
call :http_up "%~1" "%~2"
if not errorlevel 1 exit /b 0
set /a WAIT_TRIES+=1
if %WAIT_TRIES% GEQ %~3 exit /b 1
ping -n 2 127.0.0.1 >nul
goto :wait_for_loop
