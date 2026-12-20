@echo off
setlocal
cd /d "%~dp0Simulator" || exit /b 1

set "runner=.venv-rl\Scripts\python.exe"
if not exist "%runner%" set "runner=..\Tools\Python\python.exe"

if exist "..\relay_config.local.json" goto :do_pull
if not "%~1"=="" goto :do_pull

echo No relay_config.local.json found on this PC yet.
set /p "syncdir=Enter your shared relay folder path (e.g. C:\Users\you\OneDrive\Holobot_Relay): "
if not defined syncdir (
    echo Cancelled.
    exit /b 1
)
set /p "workers=Enter default worker count for this PC [6]: "
if not defined workers set "workers=6"
"%runner%" rl_v2\relay_sync.py init-config --sync-dir "%syncdir%" --workers "%workers%"
if errorlevel 1 exit /b 1

:do_pull
echo Pulling latest Git code + verified checkpoint from shared relay folder...
"%runner%" rl_v2\relay_sync.py pull --git %*
exit /b %errorlevel%
