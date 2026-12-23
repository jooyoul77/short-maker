@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist "output\blog_auto\logs" mkdir "output\blog_auto\logs"
echo [%date% %time%] run --due >> "output\blog_auto\logs\scheduler.log"
rem #399: 자동 실행은 초안·미리보기까지만 만든다. 발행은 사람 컨펌 후 `-m blog_auto.run --slot <슬롯> --approve`.
studio\.venv\Scripts\python.exe -m blog_auto.run --due >> "output\blog_auto\logs\scheduler.log" 2>&1
rem 자가복구: 시간이 지났는데 성공 기록이 없는 슬롯을 초안까지 재실행(발행 안 함)
studio\.venv\Scripts\python.exe -m blog_auto.watchdog >> "output\blog_auto\logs\scheduler.log" 2>&1
