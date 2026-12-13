# 작업 스케줄러 "blog-auto" 등록: 매일 08:00·10:30·15:00·19:30·22:00(노출 점검), 매주 토 11:00. 늦게 도는 실행 금지(StartWhenAvailable 끔).
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$log  = Join-Path $root 'install_blog_auto_task.log'
function L($m) { ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) | Out-File -Append -Encoding utf8 $log }
"" | Out-File -Encoding utf8 $log
try {
  $vbs = Join-Path $root 'blog_auto_hidden.vbs'
  $who = "$env:USERDOMAIN\$env:USERNAME"
  $act = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "{0}"' -f $vbs) -WorkingDirectory $root
  $trg = @(
    (New-ScheduledTaskTrigger -Daily -At '08:00'),
    (New-ScheduledTaskTrigger -Daily -At '10:30'),
    (New-ScheduledTaskTrigger -Daily -At '15:00'),
    (New-ScheduledTaskTrigger -Daily -At '19:30'),
    (New-ScheduledTaskTrigger -Daily -At '22:00'),
    (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Saturday -At '11:00')
  )
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
           -ExecutionTimeLimit (New-TimeSpan -Minutes 45) -MultipleInstances IgnoreNew
  $set.StartWhenAvailable = $false
  $set.WakeToRun = $false
  $pri = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName 'blog-auto' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
  L 'registered: blog-auto'
  $t = Get-ScheduledTask -TaskName 'blog-auto'
  $i = Get-ScheduledTaskInfo -TaskName 'blog-auto'
  L ("state={0} nextRun={1} lastResult={2}" -f $t.State, $i.NextRunTime, $i.LastTaskResult)
  L ("triggers={0}" -f @($t.Triggers).Count)
  L ("startWhenAvailable={0} wakeToRun={1} multiple={2} limit={3}" -f $t.Settings.StartWhenAvailable, $t.Settings.WakeToRun, $t.Settings.MultipleInstances, $t.Settings.ExecutionTimeLimit)
  L 'done OK'
} catch {
  L ("ERROR: {0}" -f $_.Exception.Message)
}
