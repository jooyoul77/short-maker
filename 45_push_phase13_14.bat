@echo off
cd /d "%~dp0"
chcp 65001 >nul
echo === push phase13_14 === > push13_14.log
git pull --rebase >> push13_14.log 2>&1
echo pull rc=%ERRORLEVEL% >> push13_14.log
git add config/radar_targets.json studio/radar.py studio/radar_batch.py 41_radar_daily.bat 42_install_radar_task.bat install_radar_task.ps1 radar_daily_hidden.vbs README.md tools/radar_smoke.py 44_radar_smoke.bat >> push13_14.log 2>&1
git commit -F msg13.txt >> push13_14.log 2>&1
git add studio/pipeline/upscale.py studio/pipeline/i2v.py studio/cli.py studio/worker.py studio/presets.py presets/export_quality_30fps.json tools/selftest_upscale_chain.py tools/selftest_upscale_mock_comfy.py 43_phase13_14.bat >> push13_14.log 2>&1
git commit -F msg14.txt >> push13_14.log 2>&1
git push origin main >> push13_14.log 2>&1
echo push rc=%ERRORLEVEL% >> push13_14.log
git log --oneline -5 >> push13_14.log 2>&1
git status --short >> push13_14.log 2>&1
