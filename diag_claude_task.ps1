# runs tools\diag_claude_auth.py once through Task Scheduler (hidden, same chain as the worker), then removes the task
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$who  = "$env:USERDOMAIN\$env:USERNAME"
$act  = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "{0}"' -f (Join-Path $root 'diag_hidden.vbs')) -WorkingDirectory $root
$pri  = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'shorts-claude-diag' -Action $act -Principal $pri -Force | Out-Null
Start-ScheduledTask -TaskName 'shorts-claude-diag'
Start-Sleep -Seconds 75
Unregister-ScheduledTask -TaskName 'shorts-claude-diag' -Confirm:$false -ErrorAction SilentlyContinue
'done' | Out-File -Encoding ascii (Join-Path $root 'diag_task_done.txt')
