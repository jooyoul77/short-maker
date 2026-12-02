# Registers Task Scheduler task "shorts-radar-daily" (every day 03:30, hidden). Does NOT start a collection run.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$log  = Join-Path $root 'install_radar_task.log'
function L($m) { ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) | Out-File -Append -Encoding utf8 $log }
"" | Out-File -Encoding utf8 $log
try {
  L 'step1: register task (schtasks)'
  $vbs = Join-Path $root 'radar_daily_hidden.vbs'
  $tr  = 'wscript.exe //B //Nologo "{0}"' -f $vbs
  schtasks.exe /Create /TN 'shorts-radar-daily' /SC DAILY /ST 03:30 /TR $tr /RL LIMITED /F 2>&1 | ForEach-Object { L ("  schtasks: $_") }

  L 'step2: tune settings (best effort)'
  try {
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
             -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
    Set-ScheduledTask -TaskName 'shorts-radar-daily' -Settings $set | Out-Null
    L '  settings applied: StartWhenAvailable, IgnoreNew, 2h limit, battery ok'
  } catch {
    L ("  Set-ScheduledTask failed (schtasks registration kept): {0}" -f $_.Exception.Message)
  }

  L 'step3: verify (no run is started)'
  $t = Get-ScheduledTask -TaskName 'shorts-radar-daily' -ErrorAction SilentlyContinue
  if ($t) {
    $i = Get-ScheduledTaskInfo -TaskName 'shorts-radar-daily'
    L ("  state={0} lastRun={1} lastResult={2} nextRun={3}" -f $t.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
    L ("  settings: startWhenAvailable={0} multipleInstances={1} timeLimit={2}" -f $t.Settings.StartWhenAvailable, $t.Settings.MultipleInstances, $t.Settings.ExecutionTimeLimit)
    L ("  trigger: {0}" -f (($t.Triggers | ForEach-Object { $_.CimClass.CimClassName + ' ' + $_.StartBoundary }) -join ','))
    L ("  action: {0} {1}" -f $t.Actions[0].Execute, $t.Actions[0].Arguments)
  } else {
    L '  ERROR: task not found after registration'
  }
  schtasks.exe /Query /TN 'shorts-radar-daily' /V /FO LIST 2>&1 | ForEach-Object { L ("  q: $_") }
  L 'done'
} catch {
  L ("ERROR: {0}" -f $_.Exception.Message)
}
