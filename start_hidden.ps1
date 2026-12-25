# 워커 콘솔 창 숨김 기동 (로그: logs\worker.log, logs\chat_worker.log). 이미 떠 있으면 싱글턴이 중복 기동을 막는다.
# 사용: powershell -NoProfile -ExecutionPolicy Bypass -File start_hidden.ps1 [worker|chat|all]
param([ValidateSet('worker','chat','all')][string]$Target='all')
$d = $PSScriptRoot
New-Item -ItemType Directory -Force "$d\logs" | Out-Null
if ($Target -in 'worker','all') { Start-Process wscript.exe -ArgumentList "//B //Nologo `"$d\worker_hidden_logged.vbs`"" -WindowStyle Hidden }
if ($Target -in 'chat','all')   { Start-Process wscript.exe -ArgumentList "//B //Nologo `"$d\chat_worker_hidden_logged.vbs`"" -WindowStyle Hidden }
