# Stops the shorts-queue worker (python worker + hidden loop + vbs). Does not remove the scheduled task.
Get-CimInstance Win32_Process | Where-Object {
  $_.CommandLine -match 'studio[.]worker|worker_loop[.]bat|shorts_worker_hidden[.]vbs' -and $_.ProcessId -ne $PID
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
