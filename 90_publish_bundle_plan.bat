@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title publish_bundle PLAN (no publish)
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
rem usage: 90_publish_bundle_plan.bat --video out\x_final.mp4 --meta out\x_meta.txt --number 28 --card-title "name" --url https://link.coupang.com/a/xxx --price 11520 [--image-file path] [--clip --clip-product "name" --clip-order out\x_order.json]
"%PY%" scripts\publish_bundle.py %*
echo.
echo (plan only - nothing was published or uploaded. use 91_publish_bundle_approve.bat to publish)
pause
