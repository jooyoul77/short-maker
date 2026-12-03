@echo off
cd /d "%~dp0"
chcp 65001 >nul
echo === restart via scheduled task === > restart_task.log
schtasks /query /tn shorts-queue-worker /fo list >> restart_task.log 2>&1
schtasks /end /tn shorts-queue-worker >> restart_task.log 2>&1
ping -n 8 127.0.0.1 >nul
powershell -NoProfile -Command "Get-Process python,wscript -ErrorAction SilentlyContinue | Select-Object Id,ProcessName,@{n='start';e={$_.StartTime.ToString('HH:mm:ss')}} | Format-Table -AutoSize | Out-String -Width 200" >> restart_task.log 2>&1
schtasks /run /tn shorts-queue-worker >> restart_task.log 2>&1
echo done >> restart_task.log
