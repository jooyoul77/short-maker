@echo off
setlocal
cd /d "%~dp0"
echo === push phase4 === > push4.log
git add studio tools presets 18_watch_drive.bat 19_test_rife.bat 20_rife_debug.bat 21_push_phase4.bat >> push4.log 2>&1
git commit -m "Phase 4: RIFE 프레임 보간, 구글 드라이브 무인 워커, 풀모션 렌더" -m "- ComfyUI 네이티브 RIFE(rife426) 보간, 24fps->30/60fps, strict 모드(잔상 있는 대체 엔진 금지)" -m "- studio/worker.py: Drive orders 감시 -> 전체 파이프라인 -> rendered/failed" -m "- 부드러운 모션 프리셋(30/60fps)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> push4.log 2>&1
git push origin main >> push4.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push4.log
