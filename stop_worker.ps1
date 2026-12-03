# Stops the shorts-queue worker (python worker + hidden loop + vbs). Does not remove the scheduled task.
# 1) CommandLine 으로 찾기  2) output\worker\worker.pid 의 PID 에서 wscript 까지 거슬러 올라가 프로세스 트리 전체를 종료
#    (일부 환경에서는 CIM 이 CommandLine 을 비워 돌려줘서 1) 만으로는 못 찾는다)
Get-CimInstance Win32_Process | Where-Object {
  $_.CommandLine -match 'studio[.]worker|worker_loop[.]bat|shorts_worker_hidden[.]vbs' -and $_.ProcessId -ne $PID
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
$pidf = Join-Path $PSScriptRoot 'output\worker\worker.pid'
if (Test-Path $pidf) {
  $id = 0
  if ([int]::TryParse((Get-Content $pidf -Raw).Trim(), [ref]$id) -and $id -gt 0) {
    $top = $id
    for ($i = 0; $i -lt 8; $i++) {
      $p = Get-CimInstance Win32_Process -Filter "ProcessId=$top"
      if (-not $p) { break }
      $par = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)"
      if (-not $par -or $par.Name -notmatch '^(python|cmd|wscript|conhost)') { break }
      $top = $par.ProcessId
      if ($par.Name -match '^wscript') { break }
    }
    taskkill /PID $top /T /F | Out-Null
  }
  Remove-Item $pidf -Force -ErrorAction SilentlyContinue
}
