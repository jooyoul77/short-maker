@echo off
setlocal
cd /d "%~dp0"
set LOG=push_phase3.log
echo === push phase3 === > %LOG%
git add studio tools presets 0_start_studio.bat 13_push_phase2.bat 14_all_i2v.bat 15_batch_dry_run.bat 16_batch_run.bat 17_push_phase3.bat .gitignore >> %LOG% 2>&1
git commit -m "Phase 3: presets, product_short template wizard, batch, cover, summary.csv, all-stills I2V, help modal" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01UC6j1h7NRYmHfwzTfWKzLy" >> %LOG% 2>&1
git push >> %LOG% 2>&1
type %LOG%
pause
