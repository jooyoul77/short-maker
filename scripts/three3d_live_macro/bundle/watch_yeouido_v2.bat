@echo off
chcp 65001 >nul
setlocal EnableExtensions
rem ============================================================================
rem  YEOWIDO CINEMATIC V2  -  one-click live watch (double-click this file)
rem  Opens the live Blender studio window, assembles yeouido_cinematic_v2
rem  (daylight diagonal sun, OSM roads + vehicles, rooftop props) and starts
rem  timeline playback in camera view.
rem  NOTE: if a live Blender window is already open (from before this v2 install)
rem        it may not have the new v2 blocks in memory. Close it, then run again.
rem ============================================================================
set "STUDIO=%~dp0"
if "%STUDIO:~-1%"=="\" set "STUDIO=%STUDIO:~0,-1%"
set "RECIPE=yeouido_cinematic_v2"
set "PY="
if exist "%STUDIO%\.venv\Scripts\python.exe" set "PY=%STUDIO%\.venv\Scripts\python.exe"
if not defined PY if exist "D:\shorts-maker\studio\.venv\Scripts\python.exe" set "PY=D:\shorts-maker\studio\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
title Yeouido Cinematic v2 - Live Watch
echo ==========================================================
echo  Yeouido Cinematic v2  -  live Blender one-click watch
echo  studio : %STUDIO%
echo  python : %PY%
echo ==========================================================
echo.

echo [1/4] checking live Blender bridge...
"%PY%" "%STUDIO%\run_recipe.py" --status >nul 2>&1
if not errorlevel 1 goto :existing

echo [2/4] opening live Blender window (start_live_blender.cmd)...
start "Yeouido v2 Live Blender" cmd /c "%STUDIO%\start_live_blender.cmd"
set /a WAIT=0
:waitloop
timeout /t 2 /nobreak >nul
set /a WAIT+=2
"%PY%" "%STUDIO%\run_recipe.py" --status >nul 2>&1
if not errorlevel 1 goto :run
if %WAIT% GEQ 100 goto :notalive
goto :waitloop

:existing
echo.
echo [안내] 이미 라이브 Blender 창이 열려 있으면 새 창을 중복으로 열지 않습니다.
echo        - 2단계 설치 전에 연 창이라면 새 블록(s1.street_detail 등)이 메모리에 없을 수 있습니다.
echo          그 창을 닫은 뒤 이 bat 을 다시 더블클릭하세요.
echo        - 새 블록이 있는 창이면 그대로 이 창에 레시피를 보냅니다.
echo.
echo [note] A live Blender window seems to be already open.
echo        - This bat will NOT open a second Blender window.
echo        - If that window was opened BEFORE the v2 install, it may not have
echo          the new blocks (s1.street_detail, s1.rooftop_detail, ...).
echo          Close that window, then double-click this bat again.
echo        - Otherwise the recipe will be sent to the open window as is.
echo.
echo Press any key to send the recipe to the open window, or close this window to cancel...
pause >nul

:run
echo [3/4] assembling %RECIPE% in the live Blender window...
"%PY%" "%STUDIO%\run_recipe.py" --recipe %RECIPE% --all --pause 0.2 --view-material
if errorlevel 1 goto :failed

echo [4/4] switching to camera view and starting playback (frames 1-120)...
"%PY%" "%STUDIO%\live_macro.py" view --mode MATERIAL --view camera
"%PY%" "%STUDIO%\live_macro.py" send --block system.play --stage 4 --params "{\"action\":\"play\",\"frame_start\":1,\"frame_end\":120}"
echo.
echo [DONE] Live window is playing %RECIPE% (frames 1-120).
echo        Close the live Blender window when you are finished.
goto :end

:notalive
echo [ERROR] Live Blender did not become ready within 100 seconds.
echo         Double-click start_live_blender.cmd in "%STUDIO%" and read its console.
goto :end

:failed
echo [ERROR] Recipe driver reported a failure (see the lines above).
echo         Tip: close the old live window and run this bat again after installing.

:end
echo.
pause
endlocal
