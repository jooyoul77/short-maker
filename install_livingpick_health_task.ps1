# 작업 스케줄러 "livingpick-health" 등록: 매일 20:00 (21시 전환 추적 1시간 전), 숨김 실행.
# 늦게 도는 실행 금지(StartWhenAvailable 끔) · 20개 상품×60초 지터 고려 60분 제한 · 중복 실행 IgnoreNew.
# 실행 본체: livingpick_health_hidden.vbs → run_livingpick_health.bat → scripts\livingpick_health.py --apply --browser
# 로그: output\livingpick_health_task.log (실행), install_livingpick_health_task.log (등록)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$log  = Join-Path $root 'install_livingpick_health_task.log'
function L($m) { ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) | Out-File -Append -Encoding utf8 $log }
"" | Out-File -Encoding utf8 $log
try {
  $vbs = Join-Path $root 'livingpick_health_hidden.vbs'
  $bat = Join-Path $root 'run_livingpick_health.bat'
  $py  = Join-Path $root 'studio\.venv\Scripts\python.exe'
  L ("root={0}" -f $root)
  L ("vbs exists={0} bat exists={1} venv python exists={2}" -f (Test-Path $vbs), (Test-Path $bat), (Test-Path $py))
  if (-not (Test-Path $py)) { L 'WARN: venv python 없음 -> PATH 의 python 으로 실행된다(run_livingpick_health.bat fallback)' }
  foreach ($f in @($vbs, $bat)) { if (-not (Test-Path $f)) { throw ("missing file: {0}" -f $f) } }

  $who = "$env:USERDOMAIN\$env:USERNAME"
  $act = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "{0}"' -f $vbs) -WorkingDirectory $root
  $trg = New-ScheduledTaskTrigger -Daily -At '20:00'
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
           -ExecutionTimeLimit (New-TimeSpan -Minutes 60) -MultipleInstances IgnoreNew
  $set.StartWhenAvailable = $false
  $set.WakeToRun = $false
  $pri = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName 'livingpick-health' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
  L 'registered: livingpick-health'

  $t = Get-ScheduledTask -TaskName 'livingpick-health'
  $i = Get-ScheduledTaskInfo -TaskName 'livingpick-health'
  L ("state={0} nextRun={1} lastResult={2}" -f $t.State, $i.NextRunTime, $i.LastTaskResult)
  L ("triggers={0}" -f @($t.Triggers).Count)
  L ("startWhenAvailable={0} wakeToRun={1} multiple={2} limit={3}" -f $t.Settings.StartWhenAvailable, $t.Settings.WakeToRun, $t.Settings.MultipleInstances, $t.Settings.ExecutionTimeLimit)
  L ("action={0} {1}" -f $t.Actions[0].Execute, $t.Actions[0].Arguments)
  L 'done OK'
  Write-Host ("registered: livingpick-health (daily 20:00) state={0} nextRun={1}" -f $t.State, $i.NextRunTime)
  Write-Host ("log: {0} / run log: output\livingpick_health_task.log" -f $log)
} catch {
  L ("ERROR: {0}" -f $_.Exception.Message)
  Write-Host ("ERROR: {0} (see {1})" -f $_.Exception.Message, $log)
}
