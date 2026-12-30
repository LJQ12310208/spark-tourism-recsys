@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -m backend.share
if errorlevel 1 pause
