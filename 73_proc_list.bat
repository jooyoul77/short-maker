@echo off
cd /d "%~dp0"
chcp 65001 >nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'claude|node|java|cmd|conhost|ffmpeg' -or $_.CommandLine -match 'claude' } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,@{n='Cmd';e={ if($_.CommandLine){$_.CommandLine.Substring(0,[Math]::Min(170,$_.CommandLine.Length))} }} | Format-List | Out-File -Encoding utf8 proc_list.log"
echo done
timeout /t 3 >nul
