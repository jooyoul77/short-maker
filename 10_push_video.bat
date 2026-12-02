@echo off
setlocal
cd /d "%~dp0"
set LOG=%~dp0push_video.log
echo ===== push video %DATE% %TIME% ===== > "%LOG%"
if not exist samples mkdir samples
copy /y output\mop\final.mp4 samples\mop_final.mp4 >> "%LOG%" 2>&1
git add -f samples\mop_final.mp4 >> "%LOG%" 2>&1
git commit -m "Add sample output: mop shorts (30.9s, 1080x1920, 30fps)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> "%LOG%" 2>&1
git push origin main >> "%LOG%" 2>&1
if errorlevel 1 ( echo PUSH FAILED - see log ) else ( echo PUSH OK )
git log --oneline -2
pause
