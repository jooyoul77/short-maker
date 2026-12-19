@echo off
rem v3 A/B 렌더: 기준(none) + 실험별 단독 on + 전체(all). 출력 D:\shared_assets\blender_renders\npr_v3\
rem 사용: run_v3_ab.bat "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
setlocal
set BL=%~1
if "%BL%"=="" set BL=blender
set OUTD=D:\shared_assets\blender_renders\npr_v3
if not exist "%OUTD%" mkdir "%OUTD%"
set SC=%~dp0build_scene_v3.py
for %%F in (none ao edge break leaf all) do (
  echo === %%F ===
  "%BL%" -b --python "%SC%" -- "%OUTD%\v3_%%F.png" 48 %%F > "%OUTD%\v3_%%F.log" 2>&1
)
echo done
