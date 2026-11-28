@echo off
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
"backtalk\.venv\Scripts\python.exe" -X utf8 "bdalak.py" --hands %*
if errorlevel 1 pause
