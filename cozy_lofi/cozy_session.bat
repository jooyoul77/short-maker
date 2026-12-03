@echo off
title Cozy Block Lofi - recording session
cd /d "%~dp0"

set "PY=%~dp0..\studio\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if not exist "bot\node_modules" (
  echo [setup] installing bot packages...
  pushd bot
  call npm install
  popd
)

rem Default: record the Minecraft window, the bot builds the cabin, record the finished scene 150s more, then pack a 60-min lofi video.
rem Other options, for example:  cozy_session.bat --minutes 60 --bot-args "--design forest_cafe --time 12500"
"%PY%" pack_video.py session --minutes 60 %*
echo.
echo The finished video is in the output folder.
pause
