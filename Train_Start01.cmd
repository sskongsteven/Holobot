@echo off
setlocal
cd /d "%~dp0Simulator" || exit /b 1
set "target=%~1"
if not defined target set "target=400"
if not exist ".venv-rl\Scripts\python.exe" (
    py -3 -m venv .venv-rl
    if errorlevel 1 goto :failed
)
set "runner=.venv-rl\Scripts\python.exe"
"%runner%" -c "import numpy, gymnasium" >nul 2>&1
if errorlevel 1 (
    "%runner%" -m pip install -r rl\requirements.txt
    if errorlevel 1 goto :failed
)
"%runner%" -m unittest tests.test_rl
if errorlevel 1 goto :failed
set "resume="
if exist "runs\start01\latest.npz" set "resume=--resume"
"%runner%" -m rl.train --matches "%target%" --run runs\start01 %resume%
if errorlevel 1 goto :failed
"%runner%" -m rl.evaluate runs\start01\latest.npz --matches 100 --output "runs\start01\validation_%target%.json"
if errorlevel 1 goto :failed
echo Results: Simulator\runs\start01\validation_%target%.json
exit /b 0
:failed
echo See the error above. Setup instructions are in Simulator\docs\RL_START.md.
exit /b 1
