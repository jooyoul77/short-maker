# Registers Task Scheduler task "shorts-telegram-bridge" (at logon + every 5 min, hidden pythonw; MultipleInstances IgnoreNew).
# stdout/stderr -> logs\telegram_bridge.log (telegram_bridge.main handles it). -Uninstall removes it.
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$name = 'shorts-telegram-bridge'
try {
  if ($Uninstall) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Output "removed $name"
    exit 0
  }
  $pyw = Join-Path $root 'studio\.venv\Scripts\pythonw.exe'
  if (-not (Test-Path $pyw)) { throw "not found: $pyw" }
  $who = "$env:USERDOMAIN\$env:USERNAME"
  $act = New-ScheduledTaskAction -Execute $pyw -Argument 'tools\telegram_bridge.py run' -WorkingDirectory $root
  $trg = @(
    (New-ScheduledTaskTrigger -AtLogOn -User $who),
    (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5))
  )
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
           -ExecutionTimeLimit (New-TimeSpan -Days 365) -MultipleInstances IgnoreNew -Hidden
  $pri = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName $name -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
  Write-Output "registered $name (logon + 5min keepalive, hidden)"
} catch {
  Write-Output ("ERROR: {0}" -f $_.Exception.Message)
  exit 1
}
