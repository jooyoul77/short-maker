@echo off
chcp 65001 >nul
setlocal EnableExtensions
rem ============================================================================
rem  YEOUIDO CANYON CLAY  -  one-click live watch (double-click this file)
rem  Opens the live Blender studio window and assembles yeouido_canyon_clay_v1
rem  piece by piece: avenue -> median -> crosswalk -> sidewalks -> lamps -> cars
rem  -> plazas / podiums -> 8 towers one by one -> rooftops (parapet / HVAC /
rem  helipad H) -> far backdrop -> grey clay material -> diagonal sun -> 9:16
rem  canyon camera. Then leaves the window in camera view (MATERIAL shading).
rem  NOTE: a live Blender window opened BEFORE this install does not have the
rem        new blocks (s1.canyon_*, s2.clay_blueprint, s3.world_ambient) in
rem        memory. Close it, then double-click this bat again.
rem ============================================================================
set "STUDIO=%~dp0"
if "%STUDIO:~-1%"=="\" set "STUDIO=%STUDIO:~0,-1%"
set "RECIPE=yeouido_canyon_clay_v1"
set "PY="
if exist "%STUDIO%\.venv\Scripts\python.exe" set "PY=%STUDIO%\.venv\Scripts\python.exe"
if not defined PY if exist "D:\shorts-maker\studio\.venv\Scripts\python.exe" set "PY=D:\shorts-maker\studio\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
title Yeouido Canyon Clay v1 - Live Watch
echo ==========================================================
echo  Yeouido Canyon Clay v1  -  live Blender one-click watch
echo  studio : %STUDIO%
echo  python : %PY%
echo ==========================================================
echo.

echo [1/4] checking live Blender bridge...
"%PY%" "%STUDIO%\run_recipe.py" --status >nul 2>&1
if not errorlevel 1 goto :existing

echo [2/4] opening live Blender window (start_live_blender.cmd)...
start "Yeouido Canyon Clay Live Blender" cmd /c "%STUDIO%\start_live_blender.cmd"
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
echo        - 이번 설치 전에 연 창이라면 새 블록(s1.canyon_street 등)이 메모리에 없을 수 있습니다.
echo          그 창을 닫은 뒤 이 bat 을 다시 더블클릭하세요.
echo        - 새 블록이 있는 창이면 그대로 이 창에 레시피를 보냅니다.
echo.
echo [note] A live Blender window seems to be already open.
echo        - This bat will NOT open a second Blender window.
echo        - If that window was opened BEFORE the canyon-clay install, it may not
echo          have the new blocks (s1.canyon_*, s2.clay_blueprint, s3.world_ambient).
echo          Close that window, then double-click this bat again.
echo        - Otherwise the recipe will be sent to the open window as is.
echo.
echo Press any key to send the recipe to the open window, or close this window to cancel...
pause >nul

:run
echo [3/4] assembling %RECIPE% in the live Blender window (watch it build)...
"%PY%" "%STUDIO%\run_recipe.py" --recipe %RECIPE% --all --pause 0.35 --view-material
if errorlevel 1 goto :failed

echo [4/4] switching the live viewport to the 9:16 canyon camera (MATERIAL)...
"%PY%" "%STUDIO%\live_macro.py" view --mode MATERIAL --view camera
echo.
echo [DONE] Live window is showing %RECIPE% in camera view (material shading).
echo        Leave the window open and look at the clay canyon as it was built.
echo        Optional - render the 1080x1920 clay still from the last snapshot:
echo          "%PY%" "%STUDIO%\live_macro.py" still --frame 1 --prefix yeouido_canyon_clay_v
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
