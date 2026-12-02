@echo off
setlocal
cd /d "%~dp0"
echo === push phase5 === > push5.log
git add studio tools presets 22_watch_drive_bridge.bat 23_push_phase5.bat >> push5.log 2>&1
git commit -m "Phase 5 (v4): hook title, cut tempo, transition SFX, cover badge, Claude bridge" -m "- tempo: split clips over 3.5s into punch-in cuts; scenes.split_long for long narration" -m "- hook: bold point title overlay for the first 2s (ASS)" -m "- sfx: whoosh/pop at scene transitions mixed at -14dB" -m "- cover: rounded badge behind text only" -m "- worker: --bridge runs new claude_task_*.txt via claude -p after a git snapshot" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> push5.log 2>&1
git push origin main >> push5.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push5.log
