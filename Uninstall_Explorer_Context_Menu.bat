@echo off
:: Removes "Add to Phantom" from Windows File Explorer right-click menu.
title Phantom - Uninstall File Explorer Context Menu
reg delete "HKCU\Software\Classes\Directory\shell\AddToPhantom" /f >nul 2>&1
reg delete "HKCU\Software\Classes\Directory\Background\shell\AddToPhantom" /f >nul 2>&1
echo [DONE] Removed "Add to Phantom" from File Explorer context menu.
pause
