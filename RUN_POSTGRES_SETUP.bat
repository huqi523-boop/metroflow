@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Installing PostgreSQL Python driver...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m pip install -r postgres\requirements.txt
    if errorlevel 1 goto failed
    echo.
    ".venv\Scripts\python.exe" postgres\bootstrap.py
    if errorlevel 1 goto failed
) else (
    py -3 -m pip install -r postgres\requirements.txt
    if errorlevel 1 goto failed
    echo.
    py -3 postgres\bootstrap.py
    if errorlevel 1 goto failed
)

echo.
echo PostgreSQL initialization completed successfully.
pause
exit /b 0

:failed
echo.
echo PostgreSQL initialization failed. Review the message above.
pause
exit /b 1
