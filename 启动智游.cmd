@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -m backend.launch %*
if errorlevel 1 pause
