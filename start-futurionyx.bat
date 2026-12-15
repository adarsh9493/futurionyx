@echo off
setlocal EnableExtensions
title Futurionyx Launcher
cd /d "%~dp0"

REM ---------------------------------------------------------------------------
REM  Futurionyx - Windows double-click launcher
REM
REM  Starts the documented development setup in two separate windows:
REM    Backend : cd backend  && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
REM    Frontend: cd frontend && npm run dev
REM  Waits for both services, then opens http://localhost:5173 in the browser.
REM
REM  This script never installs packages and never changes configuration.
REM ---------------------------------------------------------------------------

set "ROOT=%~dp0"
set "BACKEND_URL=http://127.0.0.1:8000"
set "FRONTEND_URL=http://localhost:5173"
set "BACKEND_PORT=8000"
set "FRONTEND_PORT=5173"
set "CURL="
where curl.exe >nul 2>&1 && set "CURL=curl.exe"

echo ============================================================
echo   Futurionyx - Local Launcher
echo ============================================================
echo.

REM --- 1. Required project files ------------------------------------------------
set "PROBLEM="
if not exist "%ROOT%backend\app\main.py" set "PROBLEM=1"
if not exist "%ROOT%backend\requirements.txt" set "PROBLEM=1"
if not exist "%ROOT%frontend\package.json" set "PROBLEM=1"
if not exist "%ROOT%frontend\vite.config.ts" set "PROBLEM=1"
if defined PROBLEM (
  echo [ERROR] Futurionyx project files were not found under:
  echo         %ROOT%
  echo         Keep start-futurionyx.bat in the Futurionyx repository root.
  echo.
  pause
  exit /b 1
)

REM --- 2. Prerequisites - check only, never install ------------------------------
set "SETUP_NEEDED="
if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
  echo [MISSING] Backend virtual environment: backend\.venv\Scripts\python.exe
  set "SETUP_NEEDED=1"
) else (
  "%ROOT%backend\.venv\Scripts\python.exe" -c "import fastapi, uvicorn" >nul 2>&1
  if errorlevel 1 (
    echo [MISSING] Backend packages in backend\.venv ^(fastapi / uvicorn cannot be imported^).
    set "SETUP_NEEDED=1"
  )
)
if not exist "%ROOT%frontend\node_modules\vite\package.json" (
  echo [MISSING] Frontend dependencies: frontend\node_modules ^(Vite is not installed^).
  set "SETUP_NEEDED=1"
)
where npm >nul 2>&1
if errorlevel 1 (
  echo [MISSING] Node.js / npm was not found on PATH.
  set "SETUP_NEEDED=1"
)
if defined SETUP_NEEDED (
  echo.
  echo One-time setup is required. Nothing was installed automatically.
  echo Run these commands from "%ROOT%":
  echo.
  echo   cd backend
  echo   python -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  echo   cd ..\frontend
  echo   npm install
  echo.
  echo Then double-click start-futurionyx.bat again.
  echo.
  pause
  exit /b 1
)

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
    echo [ERROR] Port %BACKEND_PORT% is already in use by another program that is not Futurionyx.
    echo         Close that program or free port %BACKEND_PORT%, then run this launcher again.
    echo.
    pause
    exit /b 1
  )
)
if not defined FRONTEND_UP (
  call :port_listening %FRONTEND_PORT%
  if not errorlevel 1 (
    echo [ERROR] Port %FRONTEND_PORT% is already in use by another program that is not the Futurionyx frontend.
    echo         Close that program or free port %FRONTEND_PORT%, then run this launcher again.
    echo.
    pause
    exit /b 1
  )
)

REM --- 5. Start the backend window if needed -------------------------------------
echo [1/4] Backend service
if defined BACKEND_UP (
  echo       Already running at %BACKEND_URL% - reusing it, no second copy started.
  goto :backend_ready
)
echo       Starting: .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port %BACKEND_PORT%
start "Futurionyx Backend" /D "%ROOT%backend" cmd /k .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port %BACKEND_PORT%
set "BACKEND_STARTED=1"
:backend_ready

REM --- 6. Wait for the backend ----------------------------------------------------
if not defined BACKEND_STARTED goto :frontend_step
call :wait_for "%BACKEND_URL%/api/health" "Futurionyx" 60
if errorlevel 1 (
  echo.
  echo       [ERROR] The backend did not become ready at %BACKEND_URL% within 60 seconds.
  echo               Read the error in the "Futurionyx Backend" window.
  echo               Manual start: cd backend ^&^& .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port %BACKEND_PORT%
  echo.
  pause
  exit /b 1
)
echo       Backend is responding.

REM --- 7. Start the frontend window if needed -------------------------------------
:frontend_step
echo [2/4] Frontend service
if defined FRONTEND_UP (
  echo       Already running at %FRONTEND_URL% - reusing it, no second copy started.
  goto :frontend_ready
)
echo       Starting: npm run dev
start "Futurionyx Frontend" /D "%ROOT%frontend" cmd /k npm run dev
set "FRONTEND_STARTED=1"
:frontend_ready

REM --- 8. Wait for the frontend, then open the browser ----------------------------
if not defined FRONTEND_STARTED goto :services_ready
echo [3/4] Waiting for the frontend to become ready...
call :wait_for "%FRONTEND_URL%/" "/src/main.tsx" 60
if errorlevel 1 (
  echo.
  echo       [ERROR] The frontend did not become ready at %FRONTEND_URL% within 60 seconds.
  echo               Read the error in the "Futurionyx Frontend" window.
  echo               Manual start: cd frontend ^&^& npm run dev
  echo.
  pause
  exit /b 1
)
echo       Frontend is responding.

:services_ready
echo [4/4] Opening Futurionyx in your default browser...
echo.
echo ============================================================
echo   Futurionyx is ready: %FRONTEND_URL%
echo   Backend API: %BACKEND_URL%/api    API docs: %BACKEND_URL%/docs
echo.
echo   Backend and frontend each run in their own console window
echo   ("Futurionyx Backend" and "Futurionyx Frontend").
echo   To stop Futurionyx, close both service windows or press
echo   Ctrl+C in each one. Closing this launcher does not stop them.
echo ============================================================
start "" "%FRONTEND_URL%"
exit /b 0

REM ---------------------------------------------------------------------------
REM  Helpers
REM ---------------------------------------------------------------------------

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
