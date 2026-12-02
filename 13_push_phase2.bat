@echo off
setlocal
cd /d "%~dp0"
set LOG=%~dp0push_phase2.log
echo ===== push phase2 %DATE% %TIME% ===== > "%LOG%"
git add studio tools\comfy_i2v.py tools\check_js_timeline.py .gitignore 0_start_studio.bat 13_push_phase2.bat >> "%LOG%" 2>&1
git commit -m "Phase 2: FastAPI web studio (127.0.0.1:8100) with 9:16 preview and V1/T1/A1/A2 timeline" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> "%LOG%" 2>&1
git push origin main >> "%LOG%" 2>&1
if errorlevel 1 ( echo PUSH FAILED - see log ) else ( echo PUSH OK )
git log --oneline -2
pause
