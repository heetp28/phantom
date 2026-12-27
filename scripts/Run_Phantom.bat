@echo off
title Phantom Developer Cockpit
cd /d "%~dp0.."

if exist ".\.venv\Scripts\pythonw.exe" (
    start "" ".\.venv\Scripts\pythonw.exe" "src\phantom\main.py"
) else if exist ".\.venv\Scripts\python.exe" (
    start "" ".\.venv\Scripts\python.exe" "src\phantom\main.py"
) else (
    start "" pythonw.exe "src\phantom\main.py"
)
exit
