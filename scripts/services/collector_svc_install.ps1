# collector 1개만 NSSM 서비스(LocalService)로 등록·기동 (관리자 PowerShell 필요)
# 기존 데몬(worker/chat/streamlit/ollama/ComfyUI)은 건드리지 않는다. 기존 작업 'control-tower-mvp' 는 삭제하지 않고 비활성화만 한다.
$ErrorActionPreference = 'Stop'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw '관리자 PowerShell 에서 실행하세요' }
$svc  = 'ShortsCollector'
$root = 'D:\shorts-maker\control_tower_mvp'
$py   = "$root\.venv\Scripts\python.exe"
$log  = 'D:\_scratch\logs\collector'
$nssm = (Get-Command nssm -ErrorAction SilentlyContinue).Source
if (-not $nssm) { $nssm = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\NSSM.NSSM*" -Recurse -Filter nssm.exe | ? FullName -match 'win64' | select -First 1).FullName }
if (-not (Test-Path $py))   { throw "venv python 없음: $py" }
if (-not $nssm)             { throw 'nssm.exe 를 찾지 못함' }
# 서비스는 사용자 프로필(LOCALAPPDATA)에 있는 exe 를 못 읽을 수 있으므로 공용 경로로 복사
New-Item -ItemType Directory -Force 'D:\_scratch\bin','D:\_scratch\tmp\collector',$log | Out-Null
Copy-Item $nssm 'D:\_scratch\bin\nssm.exe' -Force; $nssm = 'D:\_scratch\bin\nssm.exe'
& icacls 'D:\_scratch' /grant 'NT AUTHORITY\LocalService:(OI)(CI)M' | Out-Null
& icacls $root '/grant' 'NT AUTHORITY\LocalService:(OI)(CI)M' | Out-Null   # data\, logs\ 쓰기 필요
& $nssm install $svc $py 'collector.py' '--loop' '60'
& $nssm set $svc AppDirectory $root
& $nssm set $svc ObjectName 'NT AUTHORITY\LocalService'
& $nssm set $svc Start SERVICE_DELAYED_AUTO_START
& $nssm set $svc AppStdout "$log\stdout.log"
& $nssm set $svc AppStderr "$log\stderr.log"
& $nssm set $svc AppRotateFiles 1; & $nssm set $svc AppRotateOnline 1; & $nssm set $svc AppRotateBytes 10485760
& $nssm set $svc AppRestartDelay 15000
& $nssm set $svc AppExit Default Restart
& $nssm set $svc AppExit 3 Exit
& $nssm set $svc AppEnvironmentExtra 'PYTHONUTF8=1' 'TEMP=D:\_scratch\tmp\collector' 'TMP=D:\_scratch\tmp\collector'
& sc.exe failure $svc reset= 86400 actions= restart/15000 | Out-Null
# 기존 시작 항목은 삭제 말고 비활성화(롤백 시 재활성화)
Disable-ScheduledTask -TaskName 'control-tower-mvp' | Out-Null
Start-Service $svc
Start-Sleep 10
sc.exe query $svc
Get-ChildItem $log
