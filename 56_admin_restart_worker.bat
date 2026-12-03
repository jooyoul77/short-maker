@echo off
rem 관리자 권한으로 실행하세요 (우클릭 -> 관리자 권한으로 실행). 07:35 에 뜬 옛 숨김 워커(Phase 16/17 이전 코드)를 끝내고 새 코드로 다시 켭니다.
cd /d "%~dp0"
chcp 65001 >nul
echo === admin restart worker === > admin_restart_worker.log
net session >nul 2>&1
if errorlevel 1 (
  echo NOT ADMIN - 우클릭 후 관리자 권한으로 실행하세요 >> admin_restart_worker.log
  echo 관리자 권한이 아닙니다. 이 파일을 우클릭 - 관리자 권한으로 실행 하세요.
  pause
  exit /b 1
)
powershell -NoProfile -Command "Get-Process wscript,python -ErrorAction SilentlyContinue | Where-Object { $_.StartTime.ToString('HH:mm') -eq '07:35' } | ForEach-Object { 'taskkill ' + $_.Id + ' ' + $_.ProcessName; taskkill /PID $_.Id /T /F }" >> admin_restart_worker.log 2>&1
ping -n 6 127.0.0.1 >nul
schtasks /run /tn shorts-queue-worker >> admin_restart_worker.log 2>&1
echo done >> admin_restart_worker.log
echo 완료. admin_restart_worker.log 를 확인하세요.
pause
