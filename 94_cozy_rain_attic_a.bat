@echo off
rem Benchmark A (2026-12-18) - Cozy Block Lofi 'rain on the attic window' 8-hour sleep video + 45/60/90s shorts
rem Scene source: output\rain_attic\cozy_rain_attic_loop_8s.mp4 (I2V)  OR  output\rain_attic\cozy_rain_attic.png (still, slow zoom)
rem Scene prompt/seed: python -m cozy_lofi.make_cozy317_thumb --scene rain_attic --print-scene
rem No YouTube upload. Outputs: cozy_lofi\output\rain_attic\
cd /d "%~dp0"
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.rain_attic_ep selftest
if errorlevel 1 goto fail
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.rain_attic_ep preview
if errorlevel 1 goto fail
echo.
echo Watch cozy_lofi\output\rain_attic\cozy_rain_attic_preview_30s.mp4 first (screen + rain level).
echo Then press any key to render the 8-hour main + meta + thumbnail + shorts ...
pause >nul
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.rain_attic_ep full --minutes 480
if errorlevel 1 goto fail
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.rain_attic_ep meta
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.rain_attic_ep thumb
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.rain_attic_ep shorts --secs 45,60,90
if errorlevel 1 goto fail
echo DONE - see cozy_lofi\output\rain_attic\cozy_rain_attic_report.json
exit /b 0
:fail
echo FAILED rc=%errorlevel%
exit /b 1
