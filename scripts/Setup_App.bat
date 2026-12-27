@echo off
setlocal EnableDelayedExpansion
title Setup Phantom App & Auto-Start
cd /d "%~dp0.."

echo =======================================================
echo          PHANTOM — DESKTOP APP SETUP
echo =======================================================
echo.
echo [1/3] Verifying Python virtual environment...
if not exist ".\.venv\Scripts\python.exe" (
    echo Virtual environment not found. Creating .venv...
    python -m venv .venv
    .\.venv\Scripts\pip install -e .
) else (
    echo Virtual environment confirmed.
)

echo.
echo [2/3] Configuring Windows Startup and Desktop App Launcher...
.\.venv\Scripts\python.exe -c "from phantom.core.startup import enable_windows_startup, create_desktop_shortcut, create_start_menu_shortcut; enable_windows_startup(); create_desktop_shortcut(); create_start_menu_shortcut(); print('-> Windows Startup and Desktop shortcuts configured successfully.')"

echo.
echo [3/3] Launching Phantom Cockpit...
start "" ".\Phantom.vbs"

echo.
echo =======================================================
echo  Setup Completed!
echo  Phantom is now configured as a desktop application.
echo  It will automatically start whenever your laptop boots.
echo =======================================================
timeout /t 4 >nul
exit
