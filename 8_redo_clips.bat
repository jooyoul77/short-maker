@echo off
setlocal
cd /d "%~dp0"
set HF_HOME=D:\ai-cache\hf
set LOG=%~dp0phase2_assets.log
set PY=studio\.venv\Scripts\python.exe
echo ===== redo clips from real photos %DATE% %TIME% ===== >> "%LOG%"
for %%S in (s02 s03 s04 s05 s06) do (
  echo [clip] %%S
  %PY% -m studio.cli clip --kit mop --scene %%S >> "%LOG%" 2>&1
  if errorlevel 1 ( echo clip %%S FAILED, see phase2_assets.log & pause & exit /b 1 )
)
echo [all] refit and render
%PY% -m studio.cli all --kit mop --force >> "%LOG%" 2>&1
if errorlevel 1 ( echo FAILED, see phase2_assets.log & pause & exit /b 1 )
echo Done. D:\shorts-maker\output\mop\final.mp4
pause
