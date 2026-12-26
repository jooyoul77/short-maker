# 작업 스케줄러 "shorts-git-backup-0500" 등록: 매일 05:00 1회 git 백업 push. 늦게 도는 실행 금지.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py   = Join-Path $root 'studio\.venv\Scripts\python.exe'
$act = New-ScheduledTaskAction -Execute $py -Argument 'tools\git_backup_push.py' -WorkingDirectory $root
$trg = New-ScheduledTaskTrigger -Daily -At '05:00'
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
$set.StartWhenAvailable = $false
$pri = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'shorts-git-backup-0500' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
Get-ScheduledTask -TaskName 'shorts-git-backup-0500' | Get-ScheduledTaskInfo | Select-Object NextRunTime
