@echo off
setlocal
cd /d "%~dp0"
set LOG=%~dp0push_git.log
echo ===== push %DATE% %TIME% ===== > "%LOG%"
where git >nul 2>&1 || ( echo git not found & pause & exit /b 1 )

if not exist .git git init -b main >> "%LOG%" 2>&1
git remote get-url origin >nul 2>&1 || git remote add origin https://github.com/jooyoul77/short-maker.git
git fetch origin >> "%LOG%" 2>&1
git reset origin/main >> "%LOG%" 2>&1

for /f "delims=" %%i in ('git config user.name') do set GUN=%%i
if not defined GUN git config user.name "jooyoul77"
for /f "delims=" %%i in ('git config user.email') do set GUE=%%i
if not defined GUE git config user.email "jooyoul77@users.noreply.github.com"

git add .gitignore studio tools\comfy_i2v.py 1_run_pipeline.bat 3_install_comfyui.bat 4_download_models.bat 5_start_comfyui.bat 6_generate_assets.bat 9_final.bat >> "%LOG%" 2>&1
git status --short
git commit -m "Phase 1 CLI pipeline (studio/): doctor, init, tts, align, proxy, build, render + ComfyUI image/I2V" -m "Ken Burns stills, per-scene I2V length (no freeze tails), blended 24->30fps, faster-whisper numpy-audio fix, ComfyUI workflows on D:" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> "%LOG%" 2>&1
git push origin main >> "%LOG%" 2>&1
if errorlevel 1 ( echo PUSH FAILED - see log ) else ( echo PUSH OK )
git log --oneline -3
echo.
echo Done. Log: %LOG%
pause
