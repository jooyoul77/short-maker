@echo off
setlocal
cd /d "%~dp0"
set HF_HOME=D:\ai-cache\hf
set LOG=%~dp0phase2_assets.log
echo ===== rebuild (refit to new clips) %DATE% %TIME% ===== >> "%LOG%"
studio\.venv\Scripts\python.exe -m studio.cli all --kit mop --force >> "%LOG%" 2>&1
if errorlevel 1 ( echo FAILED, see phase2_assets.log & pause & exit /b 1 )
echo Done. D:\shorts-maker\output\mop\final.mp4
pause
