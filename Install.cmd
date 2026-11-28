@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
where uv >nul 2>nul || (
  echo Install uv first: winget install --id astral-sh.uv --exact
  exit /b 1
)
uv sync --project backtalk --python 3.12 --frozen --no-dev || exit /b 1
"backtalk\.venv\Scripts\python.exe" -X utf8 install.py %*
exit /b %errorlevel%

