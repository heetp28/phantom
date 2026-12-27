@echo off
:: Adds "Add to Phantom" to Windows File Explorer right-click menu (no Admin needed).
title Phantom - Install File Explorer Context Menu
setlocal

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

set "SCRIPT=%ROOT%\src\phantom\modules\launcher\add_bookmark_cli.py"
set "ICON=%ROOT%\file.ico"

if exist "%ROOT%\.venv\Scripts\pythonw.exe" (
    set "PYW=%ROOT%\.venv\Scripts\pythonw.exe"
) else (
    for /f "delims=" %%i in ('where pythonw.exe 2^>nul') do set "PYW=%%i" & goto :found_py
    set "PYW=pythonw.exe"
)
:found_py

echo Registering "Add to Phantom" in HKCU File Explorer context menu...

:: Right-click ON a folder
reg add "HKCU\Software\Classes\Directory\shell\AddToPhantom" /ve /d "Add to Phantom" /f >nul
if exist "%ICON%" reg add "HKCU\Software\Classes\Directory\shell\AddToPhantom" /v "Icon" /d "%ICON%" /f >nul
reg add "HKCU\Software\Classes\Directory\shell\AddToPhantom\command" /ve /d "\"%PYW%\" \"%SCRIPT%\" \"%%1\"" /f >nul

:: Right-click INSIDE empty space of a folder
reg add "HKCU\Software\Classes\Directory\Background\shell\AddToPhantom" /ve /d "Add to Phantom" /f >nul
if exist "%ICON%" reg add "HKCU\Software\Classes\Directory\Background\shell\AddToPhantom" /v "Icon" /d "%ICON%" /f >nul
reg add "HKCU\Software\Classes\Directory\Background\shell\AddToPhantom\command" /ve /d "\"%PYW%\" \"%SCRIPT%\" \"%%V\"" /f >nul

echo.
echo [SUCCESS] "Add to Phantom" is now in your File Explorer right-click menu!
echo (On Windows 11, click "Show more options" or Shift+Right-Click to see it.)
echo.
pause
