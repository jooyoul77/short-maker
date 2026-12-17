@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title publish_bundle APPROVE (publishes)
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
if "%~1"=="" goto usage
echo ===== STEP 1/2: plan (no action) =====
"%PY%" scripts\publish_bundle.py %*
if errorlevel 1 goto blocked
echo.
set /p GO=Type YES to publish for real: 
if /I not "%GO%"=="YES" goto cancelled
echo.
echo ===== STEP 2/2: publish =====
"%PY%" scripts\publish_bundle.py %* --approve
echo rc=%ERRORLEVEL%
pause
exit /b
:usage
echo usage: 91_publish_bundle_approve.bat --video out\x_final.mp4 --meta out\x_meta.txt --number 28 --card-title "name" --url https://link.coupang.com/a/xxx --price 11520 [--image-file path] [--clip --clip-product "name" --clip-order out\x_order.json]
pause
exit /b 1
:blocked
echo plan reported a blocker (rc=%ERRORLEVEL%) - nothing was published.
pause
exit /b 1
:cancelled
echo cancelled - nothing was published.
pause
exit /b 1
