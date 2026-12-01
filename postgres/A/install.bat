@echo off
chcp 65001 >nul
setlocal

set "A_DIR=%~dp0"
set "LOCAL_PYTHON=%A_DIR%..\..\.venv\Scripts\python.exe"

if exist "%LOCAL_PYTHON%" (
    "%LOCAL_PYTHON%" -m pip install -r "%A_DIR%requirements.txt"
    if errorlevel 1 goto failed
    "%LOCAL_PYTHON%" "%A_DIR%install.py"
    if errorlevel 1 goto failed
) else (
    py -3 -m pip install -r "%A_DIR%requirements.txt"
    if errorlevel 1 goto failed
    py -3 "%A_DIR%install.py"
    if errorlevel 1 goto failed
)

echo.
echo PostgreSQL A installation completed.
pause
exit /b 0

:failed
echo.
echo Installation failed. Send the first error shown above.
pause
exit /b 1
