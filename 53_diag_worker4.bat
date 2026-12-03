@echo off
cd /d "%~dp0"
chcp 65001 >nul
echo === diag4 === > diag_worker_start.log
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python|wscript|cmd|conhost|WindowsTerminal|pwsh|powershell' } | ForEach-Object { '{0} ppid={1} {2} start={3} :: {4}' -f $_.ProcessId,$_.ParentProcessId,$_.Name,$_.CreationDate,(($_.CommandLine+'') -replace '\s+',' ') }" >> diag_worker_start.log 2>&1
echo --- window titles --- >> diag_worker_start.log
tasklist /v /fi "imagename eq cmd.exe" /fo list >> diag_worker_start.log 2>&1
tasklist /v /fi "imagename eq python.exe" /fo list >> diag_worker_start.log 2>&1
