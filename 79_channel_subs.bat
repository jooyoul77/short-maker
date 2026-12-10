@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set OUT=G:\내 드라이브\shorts-queue\rendered\gwangjang
if not exist "%OUT%" mkdir "%OUT%"
for /f "usebackq delims=" %%U in ("channel_gwangjang_urls.txt") do (
  echo [%%U]
  python scripts\extract_sub.py "%%U" --out "%OUT%" --browser chrome
  timeout /t 3 >nul
)
echo 완료: %OUT%
pause
