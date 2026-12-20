@echo off
setlocal
cd /d "%~dp0Simulator" || exit /b 1

set "runner=.venv-rl\Scripts\python.exe"
if not exist "%runner%" set "runner=..\Tools\Python\python.exe"

set "msg=%~1"
if defined msg (
    "%runner%" rl_v2\relay_sync.py git-sync --message "%msg%"
) else (
    "%runner%" rl_v2\relay_sync.py git-sync
)
exit /b %errorlevel%
