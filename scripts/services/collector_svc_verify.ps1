# 검증(비관리자 가능)
sc.exe query ShortsCollector
Get-CimInstance Win32_Process | ? CommandLine -match 'collector.py' | ? Name -match 'python' | select ProcessId,@{n='User';e={(Invoke-CimMethod -InputObject $_ -MethodName GetOwner).User}},CommandLine | fl
Get-ChildItem D:\_scratch\logs\collector -ErrorAction SilentlyContinue | select Name,Length,LastWriteTime
Get-Content D:\_scratch\logs\collector\stderr.log -Tail 5 -ErrorAction SilentlyContinue
