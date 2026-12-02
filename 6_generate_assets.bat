@echo off
setlocal
cd /d "%~dp0"
set HF_HOME=D:\ai-cache\hf
set LOG=%~dp0phase2_assets.log
set PY=studio\.venv\Scripts\python.exe
echo ===== Phase 2 (image + clip + render) %DATE% %TIME% ===== > "%LOG%"
echo ComfyUI must be running at 127.0.0.1:8188 (5_start_comfyui.bat)
for %%S in (s02 s03 s04 s05 s06) do (
  echo [image] %%S
  %PY% -m studio.cli image --kit mop --scene %%S >> "%LOG%" 2>&1
  if errorlevel 1 ( echo image %%S FAILED, see phase2_assets.log & pause & exit /b 1 )
)
for %%S in (s02 s03 s04 s05 s06) do (
  echo [clip] %%S
  %PY% -m studio.cli clip --kit mop --scene %%S >> "%LOG%" 2>&1
  if errorlevel 1 ( echo clip %%S FAILED, see phase2_assets.log & pause & exit /b 1 )
)
echo [all] render
%PY% -m studio.cli all --kit mop >> "%LOG%" 2>&1
if errorlevel 1 ( echo render FAILED, see phase2_assets.log & pause & exit /b 1 )
echo Done. D:\shorts-maker\output\mop\final.mp4
pause
