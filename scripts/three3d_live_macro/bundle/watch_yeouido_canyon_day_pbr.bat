@echo off
chcp 65001 >nul
setlocal EnableExtensions
rem ============================================================================
rem  YEOUIDO CANYON DAY PBR v1  -  one-click live watch (double-click this file)
rem  Opens the live Blender studio window and assembles yeouido_canyon_day_pbr_v1
rem  (#451 look-dev stage 1: neutral white light, ZERO emission):
rem    stage 1: same canyon geometry as night v1 (avenue, plazas, 8 towers, far skyline)
rem    stage 2: per-building real-world facade PBR (s2.canyon_day_facade: parc1 /
rem             curtain / stone / podium) + daytime road, sidewalk, trees, cars
rem    stage 3: neutral world light + one weak neutral sun, AgX, EEVEE raytracing
rem    stage 4: low-angle 30.5mm canyon camera, frames 1-150 (5 s at 30 fps)
rem  Then switches to camera view and plays frames 1-150.
rem  NOTE: a live Blender window opened BEFORE this install does not have the
rem        new block (s2.canyon_day_facade) in memory. Close it, then run again.
rem ============================================================================
set "STUDIO=%~dp0"
if "%STUDIO:~-1%"=="\" set "STUDIO=%STUDIO:~0,-1%"
set "RECIPE=yeouido_canyon_day_pbr_v1"
set "PY="
if exist "%STUDIO%\.venv\Scripts\python.exe" set "PY=%STUDIO%\.venv\Scripts\python.exe"
if not defined PY if exist "D:\shorts-maker\studio\.venv\Scripts\python.exe" set "PY=D:\shorts-maker\studio\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
title Yeouido Canyon Day PBR v1 - Live Watch
echo ==========================================================
echo  Yeouido Canyon Day PBR v1  -  live Blender one-click watch
echo  studio : %STUDIO%
echo  python : %PY%
echo ==========================================================
echo.

echo [1/5] checking live Blender bridge...
"%PY%" "%STUDIO%\run_recipe.py" --status >nul 2>&1
if not errorlevel 1 goto :existing

echo [2/5] opening live Blender window (start_live_blender.cmd)...
start "Yeouido Canyon Day PBR v1 Live Blender" cmd /c "%STUDIO%\start_live_blender.cmd"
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
echo        - 이번 설치 전에 연 창이라면 새 블록(s2.canyon_day_facade)
echo          과 레시피가 메모리에 없을 수 있습니다. 그 창을 닫은 뒤 이 bat 을 다시 더블클릭하세요.
echo.
echo [note] A live Blender window seems to be already open.
echo        - This bat will NOT open a second Blender window.
echo        - If that window was opened BEFORE the day install, it may not have the
echo          new block / recipe in memory. Close it, then double-click again.
echo.
echo Press any key to send the recipe to the open window, or close this window to cancel...
pause >nul

:run
echo [3/5] assembling %RECIPE% in the live Blender window (watch it build)...
"%PY%" "%STUDIO%\run_recipe.py" --recipe %RECIPE% --all --pause 0.25 --view-material
if errorlevel 1 goto :failed

echo [4/5] switching the live viewport to the canyon camera (MATERIAL)...
"%PY%" "%STUDIO%\live_macro.py" view --mode MATERIAL --view camera

echo [5/5] playing day look-dev (frames 1-150, 30 fps = 5 s)...
"%PY%" "%STUDIO%\live_macro.py" send --block system.play --stage 4 --params "{\"action\":\"play\",\"frame_start\":1,\"frame_end\":150}"
echo.
echo [DONE] Live window is showing %RECIPE% and playing frames 1-150.
echo        Leave the window open and watch the headlights / taillights drive down the canyon.
echo        Optional - render the 1080x1920 day still (frame 1) from the last snapshot:
echo          "%PY%" "%STUDIO%\live_macro.py" still --frame 1 --prefix yeouido_canyon_day_pbr_v1_f
echo.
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
