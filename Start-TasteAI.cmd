@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
    py -3 run_demo.py %*
) else (
    python run_demo.py %*
)
if errorlevel 1 (
    echo.
    echo Check that Python 3.12 or 3.13 is installed. The first setup needs internet access.
    if not defined CI pause
)
