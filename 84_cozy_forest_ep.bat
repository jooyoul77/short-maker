@echo off
rem #353 Cozy Block Lofi - forest path 90min main video + 3 vertical shorts (public upload)
rem Assets already exist (#317 loop, #329 tracks). No generation, no ComfyUI.
cd /d "%~dp0"
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.forest_ep selftest
if errorlevel 1 goto fail
"%~dp0studio\.venv\Scripts\python.exe" -m cozy_lofi.forest_ep all --minutes 90
if errorlevel 1 goto fail
echo DONE - see rendered\cozy_forest_path_upload_report.json
exit /b 0
:fail
echo FAILED rc=%errorlevel%
exit /b 1
