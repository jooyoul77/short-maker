@echo off
setlocal
cd /d "%~dp0"
echo === push phase6 === > push6.log
git add studio tools presets 18_watch_drive.bat 24_restart_worker.bat 25_push_phase6.bat >> push6.log 2>&1
git commit -m "Phase 6 (v5): viral cover (no box), viral subtitle preset, analyze_short benchmark tool, watcher bridge default" -m "- cover: white bold title at top, thick black outline, soft shadow; photo untouched" -m "- presets/subtitle_viral.json: white bold, black outline 6, soft shadow, lower third" -m "- tools/analyze_short.py: yt-dlp download + scene cuts + subtitle tempo/position -> summary.json" -m "- 18_watch_drive.bat: --bridge on by default" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> push6.log 2>&1
git push origin main >> push6.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push6.log
