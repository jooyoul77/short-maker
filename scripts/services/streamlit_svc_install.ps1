# streamlit(관제 화면) 1개만 NSSM 서비스(LocalService)로 등록 (관리자 PowerShell 필요)
# 실행 중인 프로세스는 건드리지 않는다(종료·재시작 없음). 8501 포트가 이미 사용 중이면 등록만 하고 기동은 건너뛴다.
$ErrorActionPreference = 'Stop'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw '관리자 PowerShell 에서 실행하세요' }
$svc  = 'ShortsStreamlit'
$root = 'D:\shorts-maker\control_tower_mvp'
$py   = "$root\.venv\Scripts\python.exe"
$log  = 'D:\_scratch\logs\streamlit'
$nssm = 'D:\_scratch\bin\nssm.exe'
if (-not (Test-Path $nssm)) {
  $nssm = (Get-Command nssm -ErrorAction SilentlyContinue).Source
  if (-not $nssm) { $nssm = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\NSSM.NSSM*" -Recurse -Filter nssm.exe | ? FullName -match 'win64' | select -First 1).FullName }
}
if (-not (Test-Path $py)) { throw "venv python 없음: $py" }
if (-not $nssm)           { throw 'nssm.exe 를 찾지 못함' }
if (Get-Service $svc -ErrorAction SilentlyContinue) { throw "$svc 이미 존재 - 먼저 streamlit_svc_rollback.ps1 실행" }
New-Item -ItemType Directory -Force 'D:\_scratch\bin','D:\_scratch\tmp\streamlit',$log | Out-Null
if ($nssm -ne 'D:\_scratch\bin\nssm.exe') { Copy-Item $nssm 'D:\_scratch\bin\nssm.exe' -Force; $nssm = 'D:\_scratch\bin\nssm.exe' }
& icacls 'D:\_scratch' /grant 'NT AUTHORITY\LocalService:(OI)(CI)M' | Out-Null
& icacls $root '/grant' 'NT AUTHORITY\LocalService:(OI)(CI)M' | Out-Null
& $nssm install $svc $py '-m' 'streamlit' 'run' 'app.py' '--server.address' '127.0.0.1' '--server.port' '8501' '--server.headless' 'true'
& $nssm set $svc AppDirectory $root
& $nssm set $svc ObjectName 'NT AUTHORITY\LocalService'
& $nssm set $svc Start SERVICE_DELAYED_AUTO_START
& $nssm set $svc AppStdout "$log\stdout.log"
& $nssm set $svc AppStderr "$log\stderr.log"
& $nssm set $svc AppRotateFiles 1; & $nssm set $svc AppRotateOnline 1; & $nssm set $svc AppRotateBytes 10485760
& $nssm set $svc AppRestartDelay 15000
& $nssm set $svc AppExit Default Restart
& $nssm set $svc AppExit 3 Exit
& $nssm set $svc AppEnvironmentExtra 'PYTHONUTF8=1' 'STREAMLIT_BROWSER_GATHER_USAGE_STATS=false' 'HOME=D:\_scratch\tmp\streamlit' 'USERPROFILE=D:\_scratch\tmp\streamlit' 'TEMP=D:\_scratch\tmp\streamlit' 'TMP=D:\_scratch\tmp\streamlit'
& sc.exe failure $svc reset= 86400 actions= restart/15000 | Out-Null
if (Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue) {
  Write-Host '[건너뜀] 8501 포트 사용 중(기존 streamlit 실행 중). 서비스는 등록만 됨. 기존 화면을 닫은 뒤 Start-Service ShortsStreamlit'
} else {
  Start-Service $svc
  Start-Sleep 10
}
sc.exe query $svc
Get-ChildItem $log
