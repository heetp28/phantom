@echo off
setlocal EnableDelayedExpansion
title Setup Phantom App and Auto-Start
cd /d "%~dp0.."

echo =======================================================
echo          PHANTOM - DESKTOP APP SETUP
echo =======================================================
echo.
echo [1/3] Verifying Python virtual environment...
if not exist ".\.venv\Scripts\python.exe" (
    echo Virtual environment not found. Creating .venv...
    where py >nul 2>&1
    if %errorlevel%==0 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo [ERROR] Could not create virtual environment. Make sure Python 3.10+ is installed and on PATH.
        pause
        exit /b 1
    )
) else (
    echo Virtual environment confirmed.
)

echo.
echo Installing / verifying Phantom dependencies...
".\.venv\Scripts\python.exe" -m pip install --upgrade pip
".\.venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Check the error messages above.
    pause
    exit /b 1
)

echo.
echo [2/3] Configuring Windows Startup and Desktop App Launcher...
".\.venv\Scripts\python.exe" -c "from phantom.core.startup import enable_windows_startup, create_desktop_shortcut, create_start_menu_shortcut; enable_windows_startup(); create_desktop_shortcut(); create_start_menu_shortcut(); print('-> Windows Startup and Desktop shortcuts configured successfully.')"
if errorlevel 1 (
    echo [WARNING] Could not configure shortcuts or auto-start, continuing...
)

echo.
echo [3/3] Launching Phantom Cockpit...
start "" ".\Phantom.vbs"

echo.
echo =======================================================
echo  Setup Completed!
echo  Phantom is now configured as a desktop application.
echo  It will automatically start whenever your laptop boots.
echo =======================================================
pause
exit /b 0
