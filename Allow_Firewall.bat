@echo off
:: Phantom Developer Cockpit - Allow Port 8765 in Windows Defender Firewall
title Phantom - Windows Firewall Configurator
echo ======================================================================
echo   Phantom Developer Cockpit - Enable Mobile Access in Firewall
echo ======================================================================
echo.

:: Check for administrative rights and self-elevate if needed
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Requesting Administrator privileges to configure Windows Firewall...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

echo Adding Windows Defender Firewall Rule for Port 8765 (Inbound TCP)...
netsh advfirewall firewall delete rule name="Phantom Companion API" >nul 2>&1
netsh advfirewall firewall add rule name="Phantom Companion API" dir=in action=allow protocol=TCP localport=8765

echo Adding Windows Defender Firewall Rules for Phantom Controller (TCP 47500, UDP 47501-47502)...
netsh advfirewall firewall delete rule name="Phantom Controller TCP" >nul 2>&1
netsh advfirewall firewall add rule name="Phantom Controller TCP" dir=in action=allow protocol=TCP localport=47500
netsh advfirewall firewall delete rule name="Phantom Controller UDP" >nul 2>&1
netsh advfirewall firewall add rule name="Phantom Controller UDP" dir=in action=allow protocol=UDP localport=47501-47502

echo Adding Windows Defender Firewall Rules for Phantom Engine v2 (TCP 47503, UDP 47504)...
netsh advfirewall firewall delete rule name="Phantom Engine v2 TCP" >nul 2>&1
netsh advfirewall firewall add rule name="Phantom Engine v2 TCP" dir=in action=allow protocol=TCP localport=47503
netsh advfirewall firewall delete rule name="Phantom Engine v2 UDP" >nul 2>&1
netsh advfirewall firewall add rule name="Phantom Engine v2 UDP" dir=in action=allow protocol=UDP localport=47504

echo Adding Windows Defender Firewall Rule for Screen Mirror (TCP 47507)...
netsh advfirewall firewall delete rule name="Phantom Screen Mirror" >nul 2>&1
netsh advfirewall firewall add rule name="Phantom Screen Mirror" dir=in action=allow protocol=TCP localport=47507

echo.
if %errorlevel% equ 0 (
    echo [SUCCESS] Port 8765 is now successfully OPEN in Windows Defender Firewall!
    echo.
    echo Your smartphone can now connect to the Phantom Mobile Cockpit at:
    echo     http://192.168.0.100:8765/
    echo.
) else (
    echo [ERROR] Could not add firewall rule automatically.
)
echo Press any key to exit.
pause >nul
