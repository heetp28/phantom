@echo off
title Build PhantomSetup.exe
cd /d "%~dp0.."

echo =======================================================
echo           PHANTOM - BUILD WINDOWS SETUP.EXE
echo =======================================================
echo.

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [ERROR] PyInstaller is not installed in .venv.
    echo Run: .\.venv\Scripts\pip.exe install pyinstaller
    pause
    exit /b 1
)

echo [1/2] Bundling Phantom with PyInstaller...
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean "installer\phantom.spec"
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo.
echo [2/2] Compiling PhantomSetup.exe with Inno Setup...
set "ISCC="
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo [WARNING] Inno Setup 6 was not found.
    echo Standalone app built at: dist\Phantom\Phantom.exe
    echo Install Inno Setup 6 ^(winget install JRSoftware.InnoSetup^) and re-run to produce dist\PhantomSetup.exe.
    pause
    exit /b 0
)

"%ISCC%" "installer\phantom.iss"
if errorlevel 1 (
    echo [ERROR] Inno Setup compilation failed.
    pause
    exit /b 1
)

echo.
echo [SUCCESS] Built dist\PhantomSetup.exe!
pause
