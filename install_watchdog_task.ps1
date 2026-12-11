# Registers Task Scheduler task "shorts-queue-watchdog" (every 1 minute, hidden). -Uninstall removes it.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$name = 'shorts-queue-watchdog'
try {
  if ($Uninstall) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Output "removed $name"
    exit 0
  }
  $pyw = Join-Path $root 'studio\.venv\Scripts\pythonw.exe'
  if (-not (Test-Path $pyw)) { throw "not found: $pyw" }
  $who = "$env:USERDOMAIN\$env:USERNAME"
  $act = New-ScheduledTaskAction -Execute $pyw -Argument '-m studio.queue.watchdog --once' -WorkingDirectory $root
  $trg = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
           -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
  $pri = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName $name -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
  Write-Output "registered $name (every 1 min)"
} catch {
  Write-Output ("ERROR: {0}" -f $_.Exception.Message)
  exit 1
}
