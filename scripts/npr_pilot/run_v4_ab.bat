@echo off
rem v4 A/B render: none + each flag alone + all. Output D:\shared_assets\blender_renders\npr_v4\
rem usage: run_v4_ab.bat "D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
setlocal
set BL=%~1
if "%BL%"=="" set BL=blender
set OUTD=D:\shared_assets\blender_renders\npr_v4
if not exist "%OUTD%" mkdir "%OUTD%"
set SC=%~dp0build_scene_v4.py
for %%F in (none ao edge break leaf all) do (
  echo === %%F ===
  "%BL%" -b --python "%SC%" -- "%OUTD%\v4_%%F.png" 48 %%F > "%OUTD%\v4_%%F.log" 2>&1
)
echo done
