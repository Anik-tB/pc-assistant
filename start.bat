@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo First start: installing what is needed...
    py -3 -m venv .venv || python -m venv .venv || goto failed
    .venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto failed
)

:menu
echo.
echo  [1] Command line
echo  [2] Web page
echo  [3] Voice
echo  [0] Exit
set "choice="
set /p "choice=Choose: "
if "%choice%"=="1" .venv\Scripts\python.exe main.py
if "%choice%"=="2" goto web
if "%choice%"=="3" goto voice
if "%choice%"=="0" exit /b 0
goto menu

:web
if not exist frontend\dist\index.html (
    echo Building the page, this needs Node.js...
    pushd frontend
    call npm ci && call npm run build
    popd
)
.venv\Scripts\python.exe main.py --web
goto menu

:voice
.venv\Scripts\python.exe -m pip install -q -r requirements-voice.txt || goto failed
.venv\Scripts\python.exe main.py --voice
goto menu

:failed
echo The installation did not work. The lines above say why.
pause
exit /b 1
