@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase22 start %DATE% %TIME% === > phase22.log
for /d %%D in (G:\*) do if exist "%%D\shorts-queue\processing" (echo [processing] >> phase22.log & dir /b "%%D\shorts-queue\processing" >> phase22.log 2>&1)
%PY% tools\selftest_phase20.py >> phase22.log 2>&1
if errorlevel 1 goto fail
%PY% tools\gen_action_images.py --out output\_ab\action_imgs >> phase22.log 2>&1
echo gen rc=%ERRORLEVEL% >> phase22.log
%PY% tools\ab_i2v.py --mode image --images-json output\_ab\action_imgs\images.json --kit ramen_bowl --scene s03 --width 576 --height 1024 --frames 97 --seed 12345 >> phase22.log 2>&1
echo ab rc=%ERRORLEVEL% >> phase22.log
goto end
:fail
echo FAIL selftest >> phase22.log
:end
echo done
timeout /t 5 >nul
