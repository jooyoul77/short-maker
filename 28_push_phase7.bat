@echo off
setlocal
cd /d "%~dp0"
echo === push phase7 === > push7.log
git add studio tools presets 18_watch_drive.bat 24_restart_worker.bat 26_install_worker_task.bat 27_stop_worker.bat stop_worker.ps1 28_push_phase7.bat worker_loop.bat shorts_worker_hidden.vbs install_worker_task.ps1 >> push7.log 2>&1
git commit -m "Phase 7: hidden background worker (VBS + CREATE_NO_WINDOW), scheduled task at logon, single-instance lock" -m "- shorts_worker_hidden.vbs / worker_loop.bat: no terminal window; 18_watch_drive.bat now launches it hidden" -m "- worker: CREATE_NO_WINDOW for all child processes incl. ComfyUI (log to output/worker/comfyui.log), worker.lock" -m "- install_worker_task.ps1 + 26_install_worker_task.bat: task shorts-queue-worker (at logon, no time limit)" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> push7.log 2>&1
git push origin main >> push7.log 2>&1
echo === done rc=%ERRORLEVEL% === >> push7.log
