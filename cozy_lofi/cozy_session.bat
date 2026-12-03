@echo off
chcp 65001 >nul
title Cozy Block Lofi - 녹화 세션
cd /d "%~dp0"

set "PY=%~dp0..\studio\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if not exist "bot\node_modules" (
  echo [setup] 봇 패키지 설치...
  pushd bot & call npm install & popd
)

rem 기본: 마인크래프트 창 녹화 → 봇이 오두막 건축 → 완성 장면 150초 더 녹화 → 30분 로파이 영상 합성
rem 다른 옵션 예:  cozy_session.bat --minutes 60 --bot-args "--design 숲속카페 --time 12500"
"%PY%" pack_video.py session --minutes 30 %*
echo.
echo 완성 영상은 output 폴더에 있습니다.
pause
