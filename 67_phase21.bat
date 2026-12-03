@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase21 start %DATE% %TIME% === > phase21.log
for /d %%D in (G:\*) do if exist "%%D\shorts-queue\processing" (echo [processing] >> phase21.log & dir /b "%%D\shorts-queue\processing" >> phase21.log 2>&1)
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader >> phase21.log 2>&1
%PY% tools\selftest_phase20.py >> phase21.log 2>&1
if errorlevel 1 goto fail
%PY% tools\ab_i2v.py --mode compress --values 0,10,15,20 --neg-candidate --kit ramen_bowl --scene s03 --width 576 --height 1024 --frames 97 --seed 12345 >> phase21.log 2>&1
echo ab rc=%ERRORLEVEL% >> phase21.log
goto end
:fail
echo FAIL selftest >> phase21.log
:end
echo done
timeout /t 5 >nul
