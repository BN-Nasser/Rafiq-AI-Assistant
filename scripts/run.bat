@echo off
SETLOCAL EnableDelayedExpansion
REM ═══════════════════════════════════════════════════════
REM   Rafiq AI Assistant — Unified Launcher (Windows)
REM   Usage:  run              Start in foreground
REM           run start        Start in background
REM           run stop         Stop background service
REM           run restart      Restart
REM           run status       Show status
REM           run logs         Show logs
REM           run setup        Run first-time setup
REM ═══════════════════════════════════════════════════════

SET ANONYMIZED_TELEMETRY=False
SET CHROMA_TELEMETRY_ENABLED=False
SET PYTHONWARNINGS=ignore

SET "SCRIPT_DIR=%~dp0..\"
cd /d "%SCRIPT_DIR%"

SET "PID_FILE=%SCRIPT_DIR%rafiq.pid"
SET "LOG_FILE=%SCRIPT_DIR%logs\rafiq.log"
SET "SETUP_FILE=%SCRIPT_DIR%config\SETUP_COMPLETE.json"
SET "MAIN_SCRIPT=%SCRIPT_DIR%graph\main.py"

REM Create directories
if not exist "logs" mkdir "logs"
if not exist "data\uploads" mkdir "data\uploads"
if not exist "data\reports" mkdir "data\reports"
if not exist "data\chroma_db" mkdir "data\chroma_db"
if not exist "data\chats" mkdir "data\chats"
if not exist "data\scout" mkdir "data\scout"
if not exist "data\memory" mkdir "data\memory"

REM Setup env files from examples
for %%f in (config\envs\*.env.example) do (
    set "envfile=%%~dpnf"
    if not exist "!envfile!" (
        copy "%%f" "!envfile!" >nul
    )
)

REM Route to command
if "%~1"=="" goto :cmd_foreground
if /i "%~1"=="start" goto :cmd_start
if /i "%~1"=="stop" goto :cmd_stop
if /i "%~1"=="restart" goto :cmd_restart
if /i "%~1"=="status" goto :cmd_status
if /i "%~1"=="logs" goto :cmd_logs
if /i "%~1"=="setup" goto :cmd_setup
if /i "%~1"=="help" goto :cmd_help
if /i "%~1"=="--help" goto :cmd_help
if /i "%~1"=="-h" goto :cmd_help

echo Unknown command: %~1
echo Run: run help
goto :eof

REM ─── Banner ───
:show_banner
echo.
echo     ██████╗  █████╗ ███████╗██╗ ██████╗ 
echo     ██╔══██╗██╔══██╗██╔════╝██║██╔═══██╗
echo     ██████╔╝███████║█████╗  ██║██║   ██║
echo     ██╔══██╗██╔══██║██╔══╝  ██║██║▄▄ ██║
echo     ██║  ██║██║  ██║██║     ██║╚██████╔╝
echo     ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝     ╚═╝ ╚══▀▀═╝ 
echo.
echo     AI Assistant — Premium Core
echo.
goto :eof

REM ─── Activate Environment ───
:activate_env
where conda >nul 2>nul
if %ERRORLEVEL% equ 0 (
    call conda activate rafiq 2>nul
    if %ERRORLEVEL% neq 0 (
        echo Creating Rafiq conda environment...
        call conda create -n rafiq python=3.11 -y
        call conda activate rafiq
        pip install -r requirements/base.txt
    )
    pip install -q -r requirements/base.txt 2>nul
)

REM Start Ollama if available
where ollama >nul 2>nul
if %ERRORLEVEL% equ 0 (
    tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul 2>nul
    if %ERRORLEVEL% neq 0 (
        echo Starting Ollama...
        start /b ollama serve >nul 2>nul
        timeout /t 2 /nobreak >nul
    )
)

REM Check Node.js dependencies for WhatsApp
if exist "integrations\whatsapp\package.json" (
    if not exist "integrations\whatsapp\node_modules" (
        echo [INFO] Installing Node.js dependencies for WhatsApp...
        pushd "integrations\whatsapp"
        call npm install --no-fund --no-audit
        popd
    )
)
goto :eof

REM ─── Check Setup ───
:check_setup
if not exist "%SETUP_FILE%" (
    echo First-time setup required.
    echo.
    call :activate_env
    python "%SCRIPT_DIR%graph\setup.py"
    if not exist "%SETUP_FILE%" (
        echo Setup not completed. Aborting.
        pause
        exit /b 1
    )
)
goto :eof

REM ─── Foreground Start ───
:cmd_foreground
call :show_banner
echo   Starting Rafiq...
echo.
call :check_setup
call :activate_env
echo ==========================================
echo   Rafiq is running!
echo   Web UI: http://localhost:8000
echo   Press Ctrl+C to stop
echo ==========================================
echo.
python "%MAIN_SCRIPT%"
pause
goto :eof

REM ─── Background Start ───
:cmd_start
call :show_banner

REM Check if already running
if exist "%PID_FILE%" (
    set /p OLD_PID=<"%PID_FILE%"
    tasklist /fi "pid eq !OLD_PID!" | find /i "python" >nul 2>nul
    if %ERRORLEVEL% equ 0 (
        echo Rafiq is already running (PID !OLD_PID!).
        goto :eof
    ) else (
        del "%PID_FILE%" >nul 2>nul
    )
)

call :check_setup
call :activate_env

echo Starting Rafiq in background...
start /b python "%MAIN_SCRIPT%" >> "%LOG_FILE%" 2>&1

REM Wait and get PID
timeout /t 2 /nobreak >nul
for /f "tokens=2" %%a in ('tasklist /fi "imagename eq python.exe" /fo list ^| findstr "PID"') do (
    set "NEW_PID=%%a"
)

if defined NEW_PID (
    echo !NEW_PID!> "%PID_FILE%"
    echo [OK] Rafiq started (PID !NEW_PID!)
    echo   Logs: type "%LOG_FILE%"
) else (
    echo [ERROR] Failed to start. Check logs\rafiq.log
)
goto :eof

REM ─── Stop ───
:cmd_stop
if not exist "%PID_FILE%" (
    echo Rafiq is not running.
    goto :eof
)
set /p PID=<"%PID_FILE%"
echo Stopping Rafiq (PID %PID%)...
taskkill /pid %PID% /f >nul 2>nul
del "%PID_FILE%" >nul 2>nul
echo [OK] Rafiq stopped.
goto :eof

REM ─── Restart ───
:cmd_restart
call :cmd_stop
timeout /t 1 /nobreak >nul
call :cmd_start
goto :eof

REM ─── Status ───
:cmd_status
call :show_banner
if exist "%PID_FILE%" (
    set /p PID=<"%PID_FILE%"
    tasklist /fi "pid eq !PID!" | find /i "python" >nul 2>nul
    if %ERRORLEVEL% equ 0 (
        echo   Service:     [RUNNING] (PID !PID!)
    ) else (
        echo   Service:     [STOPPED]
        del "%PID_FILE%" >nul 2>nul
    )
) else (
    echo   Service:     [STOPPED]
)

if exist "config\config.json" (
    python -c "import json; c=json.load(open('config/config.json')); print(f'  Model:       {c.get(\"model_config\",{}).get(\"local_model\",\"?\")}')" 2>nul
    echo.
    echo   Channels:
    python -c "import json; c=json.load(open('config/config.json')); [print(f'    {\"v\" if on else \"x\"} {n.capitalize()}') for n,on in c.get('channels',{}).items()]" 2>nul
)

if exist "%SETUP_FILE%" (
    echo.
    echo   Setup:       Complete
) else (
    echo.
    echo   Setup:       Not done
)
echo.
goto :eof

REM ─── Logs ───
:cmd_logs
if exist "%LOG_FILE%" (
    powershell -command "Get-Content '%LOG_FILE%' -Tail 50"
) else (
    echo No log file found.
)
goto :eof

REM ─── Setup ───
:cmd_setup
call :activate_env
python "%SCRIPT_DIR%graph\setup.py"
goto :eof

REM ─── Help ───
:cmd_help
call :show_banner
echo   Usage:  run [command]
echo.
echo   (no command)  Start Rafiq in foreground
echo   start         Start in background
echo   stop          Stop background service
echo   restart       Restart
echo   status        Show current status
echo   logs          Show recent logs
echo   setup         Run setup wizard
echo.
goto :eof
