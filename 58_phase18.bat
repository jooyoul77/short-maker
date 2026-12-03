@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase18 === > phase18.log
%PY% -m pip install -q opencv-python-headless rapidocr-onnxruntime >> phase18.log 2>&1
echo pip rc=%ERRORLEVEL% >> phase18.log
%PY% -m compileall -q studio tools >> phase18.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase18.py >> phase18.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase17.py >> phase18.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase16.py >> phase18.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_cta.py >> phase18.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_polish.py >> phase18.log 2>&1
if errorlevel 1 goto fail
git add studio/pipeline/image_gate.py studio/pipeline/image.py studio/cli.py studio/worker.py studio/requirements.txt tools/selftest_phase18.py 58_phase18.bat >> phase18.log 2>&1
git commit -F msg18.txt >> phase18.log 2>&1
git push origin main >> phase18.log 2>&1
echo push rc=%ERRORLEVEL% >> phase18.log
git log --oneline -2 >> phase18.log 2>&1
goto end
:fail
echo TEST FAILED - not committed >> phase18.log
:end
