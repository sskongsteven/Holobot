@echo off
setlocal
cd /d "%~dp0Simulator" || exit /b 1
set "target=%~1"
set "dev=%HOLOBOT_DEVICE%"
if not defined dev set "dev=auto"
set "prio=%HOLOBOT_PRIORITY%"
if not defined prio set "prio=below_normal"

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

set "resume="
if exist "runs\league_v2\latest.pt" set "resume=--resume"
if defined target (
    echo Launching HolobotNet-v2 Phase-5 Grandmaster EMA Warm-Restart ^(6 decks, batch=128, epochs=3, clip=0.12, kl=0.015, ema=0.995, baseline+champ PFSP 50%%, mirror=0.32+, ent=0.0022, 8736k Phase-5 baseline, weak-deck-focus=1.0, lr=4.0e-5 warm-restart 9.4M..11.4M floor=0.25, target=%target%, workers=%workers%, device=%dev%, priority=%prio%, %resume%^)...
    "%runner%" -u -m rl_v2.league_train --matches "%target%" --run runs\league_v2 --data-dirs data\expansion --mirror-prob 0.32 --batch-matches 128 --ppo-epochs 3 --clip-eps 0.12 --target-kl 0.015 --ema-decay 0.995 --lr 0.00004 --lr-start-matches 9400000 --lr-horizon 11400000 --lr-floor 0.25 --ent-coef 0.0022 --weak-deck-focus 1.0 --eval-every 8000 --eval-games 240 --baseline-name baseline_phase5_8736k.pt --workers %workers% --device "%dev%" --priority "%prio%" %resume%
) else (
    echo Launching HolobotNet-v2 Phase-5 Grandmaster EMA Warm-Restart ^(6 decks, batch=128, epochs=3, clip=0.12, kl=0.015, ema=0.995, baseline+champ PFSP 50%%, mirror=0.32+, ent=0.0022, 8736k Phase-5 baseline, weak-deck-focus=1.0, lr=4.0e-5 warm-restart 9.4M..11.4M floor=0.25, +500,000 matches, workers=%workers%, device=%dev%, priority=%prio%, %resume%^)...
    "%runner%" -u -m rl_v2.league_train --add-matches 500000 --run runs\league_v2 --data-dirs data\expansion --mirror-prob 0.32 --batch-matches 128 --ppo-epochs 3 --clip-eps 0.12 --target-kl 0.015 --ema-decay 0.995 --lr 0.00004 --lr-start-matches 9400000 --lr-horizon 11400000 --lr-floor 0.25 --ent-coef 0.0022 --weak-deck-focus 1.0 --eval-every 8000 --eval-games 240 --baseline-name baseline_phase5_8736k.pt --workers %workers% --device "%dev%" --priority "%prio%" %resume%
)
exit /b %errorlevel%
