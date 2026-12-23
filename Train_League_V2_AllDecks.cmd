@echo off
setlocal
cd /d "%~dp0Simulator" || exit /b 1
set "target=%~1"
set "start01_ratio=%~2"
if not defined start01_ratio set "start01_ratio=0.20"

if not exist ".venv-rl\Scripts\python.exe" (
    echo Creating Python virtual environment .venv-rl...
    py -3 -m venv .venv-rl
    if errorlevel 1 (
        echo Failed to create .venv-rl. Ensure Python 3.10+ is installed on this PC.
        exit /b 1
    )
)
set "runner=.venv-rl\Scripts\python.exe"
"%runner%" -c "import numpy, gymnasium, torch" >nul 2>&1
if errorlevel 1 (
    echo Installing HolobotNet-v2 dependencies from rl_v2\requirements.txt...
    "%runner%" -m pip install -r rl_v2\requirements.txt
    if errorlevel 1 exit /b 1
)

if not "%HOLOBOT_SKIP_RELAY_CHECK%"=="1" (
    "%runner%" rl_v2\relay_sync.py check-ready --run runs\league_v2
    if errorlevel 1 (
        echo.
        echo Training halted to protect relay alignment.
        echo Run Relay_Pull.cmd first, or set HOLOBOT_SKIP_RELAY_CHECK=1 to override.
        exit /b 1
    )
)

set "workers=6"
for /f %%w in ('"%runner%" rl_v2\relay_sync.py print-workers --default 6') do set "workers=%%w"

set "device=%HOLOBOT_DEVICE%"
if not defined device set "device=auto"
set "priority=%HOLOBOT_PRIORITY%"
if not defined priority set "priority=below_normal"

set "resume="
if exist "runs\league_v2\latest.pt" set "resume=--resume"
if defined target (
    echo Launching HolobotNet-v2 Phase-1 Multi-Deck League Trainer ^(target=%target%, start01_ratio=%start01_ratio%, workers=%workers%, device=%device%, priority=%priority%, %resume%^)...
    "%runner%" -u -m rl_v2.league_train --matches "%target%" --run runs\league_v2 --data-dirs data\start01 data\expansion --start01-ratio "%start01_ratio%" --mirror-prob 0.25 --workers %workers% --device "%device%" --priority "%priority%" %resume%
) else (
    echo Launching HolobotNet-v2 Phase-1 Multi-Deck League Trainer ^(+200,000 matches, start01_ratio=%start01_ratio%, workers=%workers%, device=%device%, priority=%priority%, %resume%^)...
    "%runner%" -u -m rl_v2.league_train --add-matches 200000 --run runs\league_v2 --data-dirs data\start01 data\expansion --start01-ratio "%start01_ratio%" --mirror-prob 0.25 --workers %workers% --device "%device%" --priority "%priority%" %resume%
)
exit /b %errorlevel%
