@echo off
setlocal
cd /d "%~dp0Simulator" || exit /b 1

set "runner=.venv-rl\Scripts\python.exe"
if not exist "%runner%" (
    echo Virtual environment .venv-rl not found. Run Train_League_V2.cmd first so PyTorch can inspect latest.pt.
    exit /b 1
)

if exist "..\relay_config.local.json" goto :do_push
if not "%~1"=="" goto :do_push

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

:do_push
echo Handing off latest.pt + incremental league checkpoints + Git sync...
"%runner%" rl_v2\relay_sync.py push --git %*
exit /b %errorlevel%
