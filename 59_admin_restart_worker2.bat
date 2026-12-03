@echo off
rem 관리자 권한으로 실행하세요 (우클릭 -> 관리자 권한으로 실행). 마지막 관리자 재시작입니다.
rem 이후에는 output\worker\restart.flag 파일만 만들면 워커가 스스로 새 코드로 다시 시작합니다.
cd /d "%~dp0"
chcp 65001 >nul
echo === admin restart worker 2 === > admin_restart_worker2.log
net session >nul 2>&1
if errorlevel 1 (
  echo 관리자 권한이 아닙니다. 이 파일을 우클릭 - 관리자 권한으로 실행 하세요.
  echo NOT ADMIN >> admin_restart_worker2.log
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_worker.ps1" >> admin_restart_worker2.log 2>&1
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1; if ($c) { taskkill /PID $c.OwningProcess /T /F } else { 'comfy not running' }" >> admin_restart_worker2.log 2>&1
ping -n 6 127.0.0.1 >nul
schtasks /run /tn shorts-queue-worker >> admin_restart_worker2.log 2>&1
echo done >> admin_restart_worker2.log
echo 완료. admin_restart_worker2.log 를 확인하세요.
pause
