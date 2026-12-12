@echo off
setlocal
cd /d "%~dp0" || goto :failed

call npm --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Install Node.js 24 with npm before running setup.
    goto :failed
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating Minijmp virtual environment...
    py -3.11 -m venv .venv
    if errorlevel 1 goto :failed
)

echo Installing locked dependencies for Windows x64 Python 3.11...
".venv\Scripts\python.exe" tools\release_env.py --install-locked
if errorlevel 1 goto :failed

echo Installing and building the MiniJMP V2.0 frontend...
call npm --prefix web-ui ci
if errorlevel 1 goto :failed
call npm --prefix web-ui run build
if errorlevel 1 goto :failed

echo.
echo Environment ready. Run win_start.bat to start MiniJMP V2.0 with WebView2.
pause
exit /b 0

:failed
echo.
echo Environment setup failed.
pause
exit /b 1