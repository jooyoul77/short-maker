# Registers Task Scheduler task "shorts-longform-radar" (every day 04:10, hidden). Does NOT start a collection run.
# Runs after the 03:30 shorts radar (shorts-radar-daily) so both lanes share the daily 9,000-unit safety line.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$log  = Join-Path $root 'install_longform_radar_task.log'
function L($m) { ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) | Out-File -Append -Encoding utf8 $log }
"" | Out-File -Encoding utf8 $log
try {
  L 'step1: register task (schtasks, daily 04:10)'
  $vbs = Join-Path $root 'longform_radar_hidden.vbs'
  $tr  = 'wscript.exe //B //Nologo "{0}"' -f $vbs
  schtasks.exe /Create /TN 'shorts-longform-radar' /SC DAILY /ST 04:10 /TR $tr /RL LIMITED /F 2>&1 | ForEach-Object { L ("  schtasks: $_") }

  L 'step2: tune settings (best effort)'
  try {
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
             -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
    Set-ScheduledTask -TaskName 'shorts-longform-radar' -Settings $set | Out-Null
    L '  settings applied: StartWhenAvailable, IgnoreNew, 1h limit, battery ok'
  } catch {
    L ("  Set-ScheduledTask failed (schtasks registration kept): {0}" -f $_.Exception.Message)
  }

  L 'step3: verify (no run is started)'
  $t = Get-ScheduledTask -TaskName 'shorts-longform-radar' -ErrorAction SilentlyContinue
  if ($t) {
    $i = Get-ScheduledTaskInfo -TaskName 'shorts-longform-radar'
    L ("  state={0} lastRun={1} lastResult={2} nextRun={3}" -f $t.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
    L ("  settings: startWhenAvailable={0} multipleInstances={1} timeLimit={2}" -f $t.Settings.StartWhenAvailable, $t.Settings.MultipleInstances, $t.Settings.ExecutionTimeLimit)
    L ("  action: {0} {1}" -f $t.Actions[0].Execute, $t.Actions[0].Arguments)
  } else {
    L '  ERROR: task not found after registration'
  }
  schtasks.exe /Query /TN 'shorts-longform-radar' /V /FO LIST 2>&1 | ForEach-Object { L ("  q: $_") }
  L 'done'
} catch {
  L ("ERROR: {0}" -f $_.Exception.Message)
}
