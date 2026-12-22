# 검증(비관리자 가능)
sc.exe query ShortsStreamlit
Get-CimInstance Win32_Process | ? CommandLine -match 'streamlit' | ? Name -match 'python' | select ProcessId,@{n='User';e={(Invoke-CimMethod -InputObject $_ -MethodName GetOwner).User}},CommandLine | fl
Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue | select LocalAddress,LocalPort,OwningProcess
try { (Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing -TimeoutSec 5).Content } catch { "health 실패: $($_.Exception.Message)" }
Get-ChildItem D:\_scratch\logs\streamlit -ErrorAction SilentlyContinue | select Name,Length,LastWriteTime
Get-Content D:\_scratch\logs\streamlit\stderr.log -Tail 5 -ErrorAction SilentlyContinue
