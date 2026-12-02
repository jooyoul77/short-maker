@echo off
setlocal
cd /d "%~dp0"
set LOG=%~dp0push_code.log
echo ===== push code %DATE% %TIME% ===== > "%LOG%"
git add studio tools\comfy_i2v.py .gitignore 1_run_pipeline.bat 2_push_git.bat 3_install_comfyui.bat 4_download_models.bat 5_start_comfyui.bat 6_generate_assets.bat 7_rebuild.bat 8_redo_clips.bat 9_final.bat 10_push_video.bat 11_render_v2.bat 12_push_code.bat >> "%LOG%" 2>&1
git commit -m "Studio v2: xfade dissolves, constant-speed zoom, plain fps=30, lower subtitles; add rebuild/render/push bats" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> "%LOG%" 2>&1
git push origin main >> "%LOG%" 2>&1
if errorlevel 1 ( echo PUSH FAILED - see log ) else ( echo PUSH OK )
git log --oneline -2
pause
