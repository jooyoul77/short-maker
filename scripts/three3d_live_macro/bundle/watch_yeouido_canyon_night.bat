@echo off
chcp 65001 >nul
setlocal EnableExtensions
rem ============================================================================
rem  YEOUIDO CANYON NIGHT v1  -  one-click live watch (double-click this file)
rem  Opens the live Blender studio window and assembles yeouido_canyon_night_v1
rem  on top of the clay v2 canyon layout:
rem    stage 1: avenue, median, crosswalk, sidewalks, lamps, 18 cars
rem             (sedan/SUV/van/bus) + night glow geometry (lamp bulbs, car
rem             headlight / taillight boxes parented to each car, rooftop
rem             facade sign panels), plazas / podiums / shop signs, 8 towers
rem             (hero L2 = Parc.1-style parc1_exo exoskeleton), rooftops,
rem             far skyline + backdrops
rem    stage 2: night materials - Parc.1 deep red metallic frame, dark glass
rem             + cool curtain walls (ambientCG Facade* 2K PBR + emission maps
rem             when present, procedural fallback otherwise) with warm office
rem             window emission, Max Hay noise-grime / AO / roughness layers,
rem             wet asphalt, bright lane paint, glowing lamps / signs, 18 car
rem             paints + white headlights / red taillights
rem    stage 3: deep blue sunset/night sky separated from lighting, warm
rem             sunset key + cool moon rim + city bounce fill, 30 warm street
rem             lamp point lights, distant volume haze, EEVEE raytracing,
rem             compositor Glare Bloom
rem    stage 4: low-angle 30.5mm canyon camera, frames 1-150 (5 s at 30 fps)
rem  Then switches to camera view and PLAYS frames 1-150 so the car lights
rem  drive down the avenue.
rem  NOTE: a live Blender window opened BEFORE this install does not have the
rem        new night blocks (s1.canyon_night_glow, s2.canyon_night_*, ...) in
rem        memory. Close it, then double-click this bat again.
rem ============================================================================
set "STUDIO=%~dp0"
if "%STUDIO:~-1%"=="\" set "STUDIO=%STUDIO:~0,-1%"
set "RECIPE=yeouido_canyon_night_v1"
set "PY="
if exist "%STUDIO%\.venv\Scripts\python.exe" set "PY=%STUDIO%\.venv\Scripts\python.exe"
if not defined PY if exist "D:\shorts-maker\studio\.venv\Scripts\python.exe" set "PY=D:\shorts-maker\studio\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
title Yeouido Canyon Night v1 - Live Watch
echo ==========================================================
echo  Yeouido Canyon Night v1  -  live Blender one-click watch
echo  studio : %STUDIO%
echo  python : %PY%
echo ==========================================================
echo.

echo [1/5] checking live Blender bridge...
"%PY%" "%STUDIO%\run_recipe.py" --status >nul 2>&1
if not errorlevel 1 goto :existing

echo [2/5] opening live Blender window (start_live_blender.cmd)...
start "Yeouido Canyon Night v1 Live Blender" cmd /c "%STUDIO%\start_live_blender.cmd"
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
echo        - 이번 설치 전에 연 창이라면 새 야경 블록(s1.canyon_night_glow, s2.canyon_night_*)
echo          과 레시피가 메모리에 없을 수 있습니다. 그 창을 닫은 뒤 이 bat 을 다시 더블클릭하세요.
echo.
echo [note] A live Blender window seems to be already open.
echo        - This bat will NOT open a second Blender window.
echo        - If that window was opened BEFORE the night install, it may not have the
echo          new night blocks / recipe in memory. Close it, then double-click again.
echo.
echo Press any key to send the recipe to the open window, or close this window to cancel...
pause >nul

:run
echo [3/5] assembling %RECIPE% in the live Blender window (watch it build)...
"%PY%" "%STUDIO%\run_recipe.py" --recipe %RECIPE% --all --pause 0.25 --view-material
if errorlevel 1 goto :failed

echo [4/5] switching the live viewport to the canyon camera (MATERIAL)...
"%PY%" "%STUDIO%\live_macro.py" view --mode MATERIAL --view camera

echo [5/5] playing night traffic (frames 1-150, 30 fps = 5 s)...
"%PY%" "%STUDIO%\live_macro.py" send --block system.play --stage 4 --params "{\"action\":\"play\",\"frame_start\":1,\"frame_end\":150}"
echo.
echo [DONE] Live window is showing %RECIPE% and playing frames 1-150.
echo        Leave the window open and watch the headlights / taillights drive down the canyon.
echo        Optional - render the 1080x1920 night still (frame 1) from the last snapshot:
echo          "%PY%" "%STUDIO%\live_macro.py" still --frame 1 --prefix yeouido_canyon_night_v1_f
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
