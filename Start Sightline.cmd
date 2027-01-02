@echo off
setlocal
cd /d "%~dp0" || goto :problem
if not exist "dist\index.html" (
  where pnpm >nul 2>&1 || goto :needweb
  call pnpm install --frozen-lockfile || goto :problem
  call pnpm build || goto :problem
)
where uv >nul 2>&1 || goto :installed
rem Retry interrupted installs while preserving optional models and developer tools.
set "UV_PROJECT_ENVIRONMENT=.venv"
uv sync --frozen --no-dev --inexact || goto :problem
:installed
if not exist ".venv\Scripts\python.exe" goto :needuv
rem Reopen the video dashboard library when this checkout already has one.
if not defined SIGHTLINE_HOME if exist ".local\studio\sightline.sqlite3" (
  set "SIGHTLINE_HOME=%CD%\.local\studio"
  if not defined SIGHTLINE_PORT set "SIGHTLINE_PORT=8766"
)
echo Starting Sightline on this computer. Keep this window open while you use the app.
set "SIGHTLINE_MODE="
if /i "%~1"=="--astra" set "SIGHTLINE_MODE=--astra"
".venv\Scripts\python.exe" -m sightline --auto-device --open %SIGHTLINE_MODE%
if errorlevel 1 goto :problem
exit /b 0
:needweb
echo This source checkout needs pnpm and Node.js to build the UI. See README.md.
goto :problem
:needuv
echo Install uv from https://docs.astral.sh/uv/ and run this launcher again.
echo To try the offline demo without uv, open Sightline.html from the review package.
:problem
echo Could not start Sightline. Check the messages above.
pause
exit /b 1
