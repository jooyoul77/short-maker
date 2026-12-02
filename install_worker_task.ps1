# Registers Task Scheduler task "shorts-queue-worker" (at logon, hidden, no time limit) and starts it once.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$log  = Join-Path $root 'install_worker_task.log'
function L($m) { ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) | Out-File -Append -Encoding utf8 $log }
"" | Out-File -Encoding utf8 $log
try {
  L 'step1: stop old workers'
  Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -match 'studio[.]worker|worker_loop[.]bat|18_watch_drive[.]bat|22_watch_drive_bridge[.]bat|shorts_worker_hidden[.]vbs' -and $_.ProcessId -ne $PID
  } | ForEach-Object { L ("  kill {0} {1}" -f $_.ProcessId, $_.Name); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Start-Sleep -Seconds 2

  L 'step2: register task'
  $vbs  = Join-Path $root 'shorts_worker_hidden.vbs'
  $who  = "$env:USERDOMAIN\$env:USERNAME"
  $act  = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "{0}"' -f $vbs) -WorkingDirectory $root
  $trg  = New-ScheduledTaskTrigger -AtLogOn -User $who
  $set  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
  $pri  = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
  try {
    Register-ScheduledTask -TaskName 'shorts-queue-worker' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
    L '  registered via Register-ScheduledTask'
  } catch {
    L ("  Register-ScheduledTask failed: {0} -> trying schtasks" -f $_.Exception.Message)
    $tr = 'wscript.exe //B //Nologo "{0}"' -f $vbs
    & schtasks.exe /Create /TN 'shorts-queue-worker' /SC ONLOGON /TR $tr /F 2>&1 | ForEach-Object { L ("  schtasks: $_") }
  }

  L 'step3: start task once'
  Start-ScheduledTask -TaskName 'shorts-queue-worker'
  Start-Sleep -Seconds 25

  L 'step4: verify'
  $t = Get-ScheduledTask -TaskName 'shorts-queue-worker'
  $i = Get-ScheduledTaskInfo -TaskName 'shorts-queue-worker'
  L ("  task state={0} lastRun={1} lastResult={2}" -f $t.State, $i.LastRunTime, $i.LastTaskResult)
  L ("  trigger: {0}" -f (($t.Triggers | ForEach-Object { $_.CimClass.CimClassName }) -join ','))
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'studio[.]worker|worker_loop[.]bat|shorts_worker_hidden[.]vbs' -and $_.ProcessId -ne $PID } |
    ForEach-Object { $p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue; L ("  proc {0} {1} window='{2}'" -f $_.ProcessId, $_.Name, $(if ($p) { $p.MainWindowTitle } else { '?' })) }
  $vis = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.Name -match '^(cmd|python|pythonw|wscript|conhost)$' }
  L ("  visible console/python windows: {0}" -f $(if ($vis) { ($vis | ForEach-Object { $_.Name + ':' + $_.MainWindowTitle }) -join '; ' } else { 'none' }))
  L 'done OK'
} catch {
  L ("ERROR: {0}" -f $_.Exception.Message)
}
