# gh-chat-worker 숨김 실행 관리 (사용자 계정 컨텍스트: gh/git/claude 로그인 정보가 필요해 LocalService 서비스는 쓰지 않는다)
# 사용: .\gh_chat_worker_hidden.ps1 <dryrun|status|switch|start|stop|restart|rollback>
#   dryrun  : 아무것도 바꾸지 않고 점검만 (비관리자 가능)
#   switch  : 1회 전환 = 작업 스케줄러(로그온 시 숨김 시작) 등록 → 기존 보이는 창 워커 종료 → 숨김 워커 기동
#   rollback: 스케줄러 작업 제거 + 숨김 워커 종료 (이후 기존 방식으로 직접 실행)
param([Parameter(Position=0)][ValidateSet('dryrun','status','switch','start','stop','restart','rollback')][string]$Action='status')
$ErrorActionPreference = 'Stop'
$task = 'GhChatWorkerHidden'
$vbs  = 'D:\shorts-maker\scripts\services\gh_chat_worker_hidden.vbs'
$log  = 'D:\_scratch\logs\gh-chat-worker'
$port = 47454
function Get-Workers { Get-CimInstance Win32_Process | ? { $_.Name -match '^python' -and $_.CommandLine -match 'github_chat_worker\.py' -and $_.CommandLine -notmatch '--say|--once' } }
function Show-Status {
  $w = Get-Workers
  if ($w) { $w | select ProcessId,ParentProcessId,CommandLine | fl } else { '워커 프로세스 없음' }
  Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | select LocalAddress,LocalPort,OwningProcess | ft -auto
  Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue | select TaskName,State | ft -auto
  Get-Content "$log\worker.log" -Tail 5 -ErrorAction SilentlyContinue
}
function Stop-Workers { Get-Workers | % { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 2 }
function Start-Hidden { New-Item -ItemType Directory -Force $log | Out-Null; Start-Process wscript.exe -ArgumentList "`"$vbs`"" -WindowStyle Hidden; Start-Sleep 6 }
switch ($Action) {
  'dryrun' {
    '== DRYRUN (변경 없음) =='
    "vbs 존재: $(Test-Path $vbs)"
    "python 존재: $(Test-Path 'D:\shorts-maker\studio\.venv\Scripts\python.exe')"
    "wscript 존재: $(Test-Path "$env:WINDIR\System32\wscript.exe")"
    "로그 폴더: $log (있음: $(Test-Path $log))"
    "스케줄러 작업 '$task' 등록됨: $([bool](Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue))"
    '현재 떠 있는 워커(이 상태로 유지됨):'; Show-Status
  }
  'status'  { Show-Status }
  'start'   { if (Get-Workers) { '이미 실행 중 - 중복 기동 안 함' } else { Start-Hidden }; Show-Status }
  'stop'    { Stop-Workers; Show-Status }
  'restart' { Stop-Workers; Start-Hidden; Show-Status }
  'switch' {
    if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw '관리자 PowerShell 에서 실행하세요' }
    New-Item -ItemType Directory -Force $log | Out-Null
    $act = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\wscript.exe" -Argument "`"$vbs`""
    $trg = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    $pri = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $task -Action $act -Trigger $trg -Settings $set -Principal $pri -Force | Out-Null
    Stop-Workers   # 보이는 창 워커 종료 (싱글턴 포트 해제)
    Start-Hidden
    Show-Status
  }
  'rollback' { Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue; Stop-Workers; Show-Status }
}
