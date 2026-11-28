@echo off
if not exist "%~dp0bdalak.exe" (
  echo Run Install.cmd to build the desktop app.
  pause
  exit /b 1
)
start "" "%~dp0bdalak.exe"
