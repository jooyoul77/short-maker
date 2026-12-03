@echo off
cd /d "%~dp0"
chcp 65001 >nul
echo === kill old hidden worker (started 07:35) === > kill_old_worker.log
powershell -NoProfile -Command "$w=Get-Process -Id 10164 -ErrorAction SilentlyContinue; if($w -and $w.ProcessName -eq 'wscript' -and $w.StartTime.ToString('HH:mm') -eq '07:35'){ 'killing wscript tree 10164'; taskkill /PID 10164 /T /F } else { 'PID 10164 is not the expected old worker - skipped' }" >> kill_old_worker.log 2>&1
ping -n 6 127.0.0.1 >nul
start "" wscript.exe //B //Nologo "%~dp0shorts_worker_hidden.vbs"
echo started new >> kill_old_worker.log
