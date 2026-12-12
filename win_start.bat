@echo off
setlocal

set "PROJECT_DIR=%~dp0"
set "PYTHON=%PROJECT_DIR%.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo [ERROR] Minijmp virtual environment not found.
    echo Run setup_env.bat first.
    exit /b 1
)

if not exist "%PROJECT_DIR%web-ui\dist\index.html" (
    echo [ERROR] MiniJMP V2.0 frontend not built: web-ui\dist\index.html
    echo Run setup_env.bat first, or run "npm --prefix web-ui run build" from the project root.
    exit /b 1
)

"%PYTHON%" "%PROJECT_DIR%start_web.py"
set "EXIT_CODE=%ERRORLEVEL%"

endlocal & exit /b %EXIT_CODE%
