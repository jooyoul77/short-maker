$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$log  = Join-Path $root 'install_control_tower_task.log'
function L($m) { ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) | Out-File -Append -Encoding utf8 $log }
"" | Out-File -Encoding utf8 $log
try {
  $vbs = Join-Path $root 'control_tower_hidden.vbs'
  $tray = Join-Path $root 'tray.py'
  $py = Join-Path $root '.venv\Scripts\python.exe'
  L ("root={0}" -f $root)
  L ("vbs={0} tray={1} venv python={2}" -f (Test-Path $vbs), (Test-Path $tray), (Test-Path $py))
  foreach ($f in @($vbs, $tray)) { if (-not (Test-Path $f)) { throw ("missing file: {0}" -f $f) } }
  if (-not (Test-Path $py)) { L 'WARN: .venv python 없음 -> run_collector.bat 을 먼저 한 번 실행해야 tray 가 뜬다' }

  $who = "$env:USERDOMAIN\$env:USERNAME"
  $act = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "{0}"' -f $vbs) -WorkingDirectory $root
  $trg = New-ScheduledTaskTrigger -AtLogOn -User $who
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
           -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
  $set.StartWhenAvailable = $false
  $set.WakeToRun = $false
  $set.RestartCount = 3
  $set.RestartInterval = 'PT1M'
  $pri = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName 'control-tower-mvp' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
  L 'registered: control-tower-mvp'
  $t = Get-ScheduledTask -TaskName 'control-tower-mvp'
  $i = Get-ScheduledTaskInfo -TaskName 'control-tower-mvp'
  L ("state={0} nextRun={1} lastResult={2}" -f $t.State, $i.NextRunTime, $i.LastTaskResult)
  L ("triggers={0}" -f @($t.Triggers).Count)
  L ("startWhenAvailable={0} wakeToRun={1} multiple={2} limit={3}" -f $t.Settings.StartWhenAvailable, $t.Settings.WakeToRun, $t.Settings.MultipleInstances, $t.Settings.ExecutionTimeLimit)
  L ("action={0} {1}" -f $t.Actions[0].Execute, $t.Actions[0].Arguments)
  L 'done OK'
  Write-Host ("registered: control-tower-mvp (AtLogOn {0}) state={1} nextRun={2}" -f $who, $t.State, $i.NextRunTime)
  Write-Host ("log: {0}" -f $log)
} catch {
  L ("ERROR: {0}" -f $_.Exception.Message)
  Write-Host ("ERROR: {0} (see {1})" -f $_.Exception.Message, $log)
}
