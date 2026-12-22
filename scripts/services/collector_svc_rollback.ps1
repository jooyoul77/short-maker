# 1초 롤백: 서비스 제거 + 기존 작업 재활성화 (관리자 PowerShell)
$svc = 'ShortsCollector'
sc.exe stop $svc | Out-Null
sc.exe delete $svc
Enable-ScheduledTask -TaskName 'control-tower-mvp' | Out-Null
Start-ScheduledTask  -TaskName 'control-tower-mvp'
Get-ScheduledTask -TaskName 'control-tower-mvp' | select TaskName,State
